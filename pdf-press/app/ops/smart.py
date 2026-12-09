"""20. Receipts & invoices → fields, tables → Excel, fillable forms, compression."""
from __future__ import annotations

import json
import re
from collections import Counter

from ..core import Job, ShelfFile, UserError, fmt_pages, human_bytes, parse_pages
from .common import df_view, find_tables, kv, mu_open, pp_reader, rows_to_df, stats, table, write_excel

# ---------------------------------------------------------------- receipts & invoices

NUM = r"(?<![\w.])(?:₹|Rs\.?|INR|\$|€|£)?\s?((?:\d{1,3}(?:,\d{2,3})+|\d+)(?:\.\d{1,2})?)(?![\w%])"
DATE_PATTERNS = [
    r"\b\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}\b",
    r"\b\d{4}-\d{2}-\d{2}\b",
    r"\b\d{1,2}\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\.?,?\s+\d{2,4}\b",
    r"\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\.?\s+\d{1,2},?\s+\d{4}\b",
]
SKIP_ITEM = re.compile(r"total|tax|gst|vat|cgst|sgst|igst|discount|change|cash|balance|amount|due|paid|tender|round|card|upi|invoice|receipt|date|phone|tel|bill|thank|gstin", re.I)


def _amounts(line: str) -> list[float]:
    out = []
    for m in re.finditer(NUM, line):
        s = m.group(1).replace(",", "")
        try:
            out.append(float(s))
        except ValueError:
            pass
    return out


def _labelled(lines: list[str], pattern: str, last: bool = True) -> tuple[float | None, str]:
    hits = [ln for ln in lines if re.search(pattern, ln, re.I)]
    for ln in (reversed(hits) if last else hits):
        nums = [a for a in _amounts(ln) if not (re.search(r"\d+(?:\.\d+)?\s*%", ln) and a <= 100 and len(_amounts(ln)) > 1 and a == _amounts(ln)[0])]
        if nums:
            return nums[-1], ln.strip()
    return None, ""


def parse_receipt(text: str) -> dict:
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in text.splitlines()]
    lines = [ln for ln in lines if ln]
    low = text.lower()
    f: dict = {}
    f["Document type"] = "Invoice" if "invoice" in low else "Receipt" if ("receipt" in low or "cash memo" in low) else "Bill"
    vendor = next((ln for ln in lines[:8] if len(re.findall(r"[A-Za-z]", ln)) >= 3
                   and not re.search(r"invoice|receipt|tax|bill to|date|gstin|phone|tel|@|www|^\W*$", ln, re.I)), "")
    f["Vendor"] = vendor
    number = ""
    for pat in (r"(?:invoice|inv|receipt|bill|order)\s*(?:no\.?|number|num|#)\s*[:#.]?\s*([A-Z0-9][A-Z0-9\-/]{2,})",
                r"(?:invoice|receipt)\s*[:#]\s*([A-Z0-9][A-Z0-9\-/]{2,})",
                r"\bNo\.?\s*[:#]?\s*([A-Z]{1,6}[-/]?\d[\w\-/]{2,})"):
        m = re.search(pat, text, re.I)
        if m and re.search(r"\d", m.group(1)):
            number = m.group(1)
            break
    f["Number"] = number
    dates = []
    for ln in lines:
        for pat in DATE_PATTERNS:
            for dm in re.finditer(pat, ln, re.I):
                dates.append((dm.group(0), ln.lower()))
    due = next((d for d, ln in dates if "due" in ln), "")
    issued = next((d for d, ln in dates if "due" not in ln), "")
    f["Date"], f["Due date"] = issued, due
    g = re.search(r"\b\d{2}[A-Z]{5}\d{4}[A-Z][A-Z\d]Z[A-Z\d]\b", text)
    f["GSTIN / Tax ID"] = g.group(0) if g else ""
    em = re.search(r"[\w.+-]+@[\w-]+\.[\w.-]*\w", text)
    f["E-mail"] = em.group(0) if em else ""
    ph = re.search(r"(?:\+91[\s-]?)?\b[6-9]\d{4}[\s-]?\d{5}\b|\b0\d{2,4}[\s-]\d{6,8}\b|\+\d{1,3}[\s-]\d{3}[\s-]\d{3}[\s-]\d{4}", text)
    f["Phone"] = ph.group(0) if ph else ""
    cur = Counter()
    for sym, name in (("₹", "INR"), ("rs.", "INR"), ("inr", "INR"), ("$", "USD"), ("€", "EUR"), ("£", "GBP")):
        cur[name] += low.count(sym)
    f["Currency"] = cur.most_common(1)[0][0] if cur and cur.most_common(1)[0][1] else ("INR" if f["GSTIN / Tax ID"] else "")
    sub, sub_ln = _labelled(lines, r"sub\s*-?\s*total")
    disc, _ = _labelled(lines, r"discount")
    tax_lines = [ln for ln in lines if re.search(r"\b(cgst|sgst|igst|gst|vat|tax)\b", ln, re.I) and not re.search(r"total|gstin|incl", ln, re.I)]
    taxes = []
    for ln in tax_lines:
        a = _amounts(ln)
        if a:
            taxes.append((ln, a[-1]))
    total = None
    for pat in (r"grand\s*total", r"total\s*(?:amount\s*)?(?:due|payable)", r"amount\s*(?:due|payable)", r"balance\s*due", r"net\s*(?:amount|payable|total)", r"^\s*total\b", r"\btotal\b"):
        total, _ = _labelled(lines, pat)
        if total is not None:
            break
    pay_lines = "\n".join(ln for ln in lines if re.search(r"\bpaid\b|tender|payment mode|mode of payment|paid via", ln, re.I))
    pay = re.search(r"\b(cash|upi|visa|mastercard|rupay|credit card|debit card|card|net\s*banking|cheque|gpay|google pay|paytm|phonepe)\b", pay_lines, re.I)
    f["Paid by"] = (pay.group(1).upper() if pay.group(1).lower() == "upi" else pay.group(1).title()) if pay else ""
    f["Subtotal"] = sub
    f["Discount"] = disc
    f["Tax"] = round(sum(a for _, a in taxes), 2) if taxes else None
    f["Total"] = total
    return {"fields": f, "taxes": taxes}


def _items_from_text(lines: list[str]) -> list[dict]:
    items = []
    pats = [
        re.compile(r"^(?:\d{1,3}[.)]?\s+)?(?P<desc>[A-Za-z][\w\s&'()/.,+-]*?)\s+(?P<qty>\d+(?:\.\d+)?)\s*(?:x|×|@|nos?|pcs)?\s+(?:₹|Rs\.?|\$)?\s?(?P<price>[\d,]+\.\d{2})\s+(?:₹|Rs\.?|\$)?\s?(?P<amount>[\d,]+\.\d{2})$", re.I),
        re.compile(r"^(?P<qty>\d+)\s*(?:x|×)\s*(?P<desc>[A-Za-z].*?)\s+(?:₹|Rs\.?|\$)?\s?(?P<amount>[\d,]+\.\d{2})$", re.I),
        re.compile(r"^(?P<desc>[A-Za-z][\w\s&'()/.,+-]{2,}?)\s+(?:₹|Rs\.?|\$)?\s?(?P<amount>[\d,]+\.\d{2})$", re.I),
    ]
    for ln in lines:
        if SKIP_ITEM.search(ln):
            continue
        for pat in pats:
            m = pat.match(ln.strip())
            if m:
                g = m.groupdict()
                amt = float(g["amount"].replace(",", ""))
                qty = float(g.get("qty") or 1)
                price = float(g["price"].replace(",", "")) if g.get("price") else round(amt / qty, 2)
                items.append({"Description": g["desc"].strip(" .-"), "Qty": qty, "Unit price": price, "Amount": amt})
                break
    return items


def _items_from_tables(tables: list[dict]) -> list[dict]:
    for t in tables:
        df = rows_to_df(t["rows"])
        cols = [str(c).lower() for c in df.columns]
        d = next((c for c, lc in zip(df.columns, cols) if re.search(r"desc|item|particular|product|service", lc)), None)
        a = next((c for c, lc in zip(df.columns, cols) if re.search(r"amount|total|line", lc)), None)
        if d is None or a is None:
            continue
        q = next((c for c, lc in zip(df.columns, cols) if re.search(r"qty|quantity|units|hrs|hours", lc)), None)
        pr = next((c for c, lc in zip(df.columns, cols) if re.search(r"price|rate|unit", lc) and c != a), None)
        out = []
        for _, row in df.iterrows():
            desc = str(row[d]).strip()
            try:
                amt = float(str(row[a]).replace(",", "").replace("₹", "").replace("$", "").strip())
            except ValueError:
                continue
            if not desc or SKIP_ITEM.search(desc):
                continue
            qty = float(row[q]) if q is not None and str(row[q]).replace(".", "", 1).isdigit() else 1.0
            price = float(str(row[pr]).replace(",", "").replace("₹", "").replace("$", "")) if pr is not None and re.fullmatch(r"[\d,.₹$\s]+", str(row[pr])) else round(amt / max(qty, 1e-9), 2)
            out.append({"Description": desc, "Qty": qty, "Unit price": price, "Amount": amt})
        if out:
            return out
    return []


def receipt(job: Job, f: ShelfFile, p: dict) -> dict:
    import pandas as pd

    doc = mu_open(job, f)
    idx = parse_pages(p.get("pages"), doc.page_count, unique=True)
    with job.t.step("pymupdf", 'Page.get_text("text", sort=True) + get_text("dict") spans', "Try the text layer first; note the biggest heading near the top") as s:
        text = "\n".join(doc[i].get_text("text", sort=True) for i in idx)
        heading = ""
        page0 = doc[idx[0]]
        spans = [sp for b in page0.get_text("dict")["blocks"] for ln in b.get("lines", []) for sp in ln["spans"]
                 if sp["text"].strip() and sp["bbox"][1] < page0.rect.height * 0.3
                 and not re.search(r"invoice|receipt|bill|tax|^\W+$", sp["text"], re.I)]
        if spans:
            heading = max(spans, key=lambda sp: sp["size"])["text"].strip()
        s["detail"] = f"{len(text.strip())} characters"
    doc.close()
    source = "text layer"
    if len(text.strip()) < 40:
        from .ocr import ocr_text

        text = ocr_text(job, f, idx)
        source = "OCR (Tesseract)"
    with job.t.step("stdlib", "re: number, dates, GSTIN, e-mail, phone, subtotal, tax, total, payment",
                    "Pick out the fields by their labels and money patterns") as s:
        parsed = parse_receipt(text)
        fields = parsed["fields"]
        if source == "text layer" and heading:
            fields["Vendor"] = heading
        s["detail"] = f"{sum(1 for v in fields.values() if v not in (None, ''))} of {len(fields)} fields"
    items = []
    if source == "text layer":
        tables = find_tables(job, f, idx, "both")
        items = _items_from_tables(tables)
        if items:
            job.t.add("pandas", "rows_to_df(table) → map Description / Qty / Price / Amount columns", "Read line items from the invoice table", f"{len(items)} items")
    if not items:
        with job.t.step("stdlib", "re.match(item-line patterns) per line", "Read line items from text lines like “2 x Coffee 120.00”") as s:
            items = _items_from_text(text.splitlines())
            s["detail"] = f"{len(items)} items"
    items_sum = round(sum(i["Amount"] for i in items), 2)
    check_against = fields["Subtotal"] if fields["Subtotal"] is not None else fields["Total"]
    if items and check_against is not None:
        ok = abs(items_sum - check_against) < 0.02 * max(1, check_against)
        check = f"Items add up to {items_sum:,.2f} — {'matches' if ok else 'differs from'} the {'subtotal' if fields['Subtotal'] is not None else 'total'} {check_against:,.2f}"
    else:
        check = "Not enough numbers to cross-check"
    if fields["Subtotal"] is not None and fields["Total"] is not None:
        expect = fields["Subtotal"] - (fields["Discount"] or 0) + (fields["Tax"] or 0)
        check += f"; subtotal − discount + tax = {expect:,.2f} vs total {fields['Total']:,.2f} {'✓' if abs(expect - fields['Total']) < 1.0 else '✗'}"
    shown = {k: ("" if v is None else (f"{v:,.2f}" if isinstance(v, float) else v)) for k, v in fields.items()}
    shown["Read from"] = source
    items_df = pd.DataFrame(items or [{"Description": "", "Qty": None, "Unit price": None, "Amount": None}])
    summary_df = pd.DataFrame([[k, v] for k, v in shown.items()], columns=["Field", "Value"])
    taxes_df = pd.DataFrame([[ln, a] for ln, a in parsed["taxes"]], columns=["Tax line", "Amount"])
    text_df = pd.DataFrame({"Line": [ln for ln in text.splitlines() if ln.strip()]})
    write_excel(job, f"{f.stem}_extracted.xlsx", [("Summary", summary_df, "Fields"), ("Line items", items_df, "Items"), ("Taxes", taxes_df, "Taxes"), ("Raw text", text_df, "Text")],
                "Fields + line items (.xlsx)", index_sheet=False)
    job.path(f"{f.stem}_extracted.json").write_text(json.dumps({"fields": fields, "items": items, "check": check, "source": source}, indent=2, ensure_ascii=False), encoding="utf-8")
    job.output(f"{f.stem}_extracted.json", "Fields + line items (.json)")
    return {"summary": f"{fields['Document type']} from {fields['Vendor'] or 'unknown vendor'}: total {shown['Total'] or '?'} {fields['Currency']}, {len(items)} line item(s).",
            "views": [kv("Extracted fields", shown), {"type": "note", "tone": "ok" if "matches" in check else "info", "text": check},
                      df_view("Line items", items_df) if items else {"type": "note", "tone": "info", "text": "No line items recognised."},
                      {"type": "text", "title": "Text the fields came from", "pages": [{"label": source, "text": text[:8000]}]}]}


# ---------------------------------------------------------------- tables → Excel

def tables_excel(job: Job, f: ShelfFile, p: dict) -> dict:
    import pandas as pd

    doc = mu_open(job, f)
    n = doc.page_count
    doc.close()
    idx = parse_pages(p.get("pages"), n)
    found = find_tables(job, f, idx, p.get("engine", "pdfplumber"))
    if not found:
        raise UserError("No tables found on those pages. Scanned PDF? Run OCR first, or try the other engine.")
    with job.t.step("pandas", "DataFrame(rows) → header row, numeric columns" + (" → concat()" if p.get("layout") == "one" else ""),
                    "Tidy each table" + (" and stack them on one sheet" if p.get("layout") == "one" else "")) as s:
        for t in found:
            t["df"] = rows_to_df(t["rows"])
        if p.get("layout") == "one":
            frames = []
            for t in found:
                d = t["df"].copy()
                d.insert(0, "Source", f"Page {t['page']} · table {t['n']}")
                frames.append(d)
            sheets = [("All tables", pd.concat(frames, ignore_index=True), "All tables stacked")]
        else:
            sheets = [(f"Page {t['page']} table {t['n']}", t["df"], f"Page {t['page']}, table {t['n']} ({t['engine']})") for t in found]
        s["detail"] = f"{len(found)} tables → {len(sheets)} sheet(s)"
    out = write_excel(job, f"{f.stem}_tables.xlsx", sheets, f"{f.stem}_tables.xlsx")
    views = [stats(("Tables", len(found)), ("Sheets", len(sheets) + (1 if len(sheets) > 1 else 0)), ("Rows", sum(len(t["df"]) for t in found)), ("Size", human_bytes(out["bytes"])))]
    views += [df_view(title, df, 80) for title, df, _ in sheets[:8]]
    return {"summary": f"{len(found)} table(s) → {f.stem}_tables.xlsx.", "views": views}


# ---------------------------------------------------------------- forms

def list_fields(path) -> list[dict]:
    import pymupdf

    out = []
    doc = pymupdf.open(path)
    try:
        seen = set()
        for page in doc:
            for w in page.widgets():
                name = w.field_name
                if not name:
                    continue
                kind = w.field_type_string
                if kind in ("Button", "Signature"):
                    continue
                if name in seen:
                    if kind == "RadioButton":
                        for o in out:
                            if o["name"] == name and w.on_state() not in o["options"]:
                                o["options"].append(w.on_state())
                    continue
                seen.add(name)
                opts = list(w.choice_values or []) if kind in ("ComboBox", "ListBox") else ([w.on_state()] if kind == "RadioButton" else [])
                val = w.field_value
                if kind == "CheckBox":
                    val = bool(val) and val not in ("Off", False)
                out.append({"name": name, "type": kind, "value": val if val is not None else "", "options": [str(o) if not isinstance(o, (list, tuple)) else str(o[-1]) for o in opts],
                            "label": (w.field_label or name), "page": page.number + 1})
    finally:
        doc.close()
    return out


def fill_form(job: Job, f: ShelfFile, p: dict) -> dict:
    values = p.get("values") or {}
    r = pp_reader(job, f, "Read the AcroForm field tree")
    with job.t.step("pypdf", "PdfReader.get_fields()", "List every form field and its current value") as s:
        fields = r.get_fields() or {}
        s["detail"] = f"{len(fields)} fields"
    if not fields:
        raise UserError("This PDF has no fillable form fields.")
    doc = mu_open(job, f)
    changed = []
    with job.t.step("pymupdf", "Page.widgets() → Widget.field_value = … → Widget.update()",
                    "Type each value into its field and redraw the field's appearance") as s:
        for page in doc:
            for w in page.widgets():
                name = w.field_name
                if name not in values:
                    continue
                v = values[name]
                kind = w.field_type_string
                if kind == "CheckBox":
                    w.field_value = w.on_state() if v in (True, "true", "on", "Yes", "yes", 1, "1") else "Off"
                elif kind == "RadioButton":
                    if str(v) != str(w.on_state()):
                        continue
                    w.field_value = w.on_state()
                else:
                    w.field_value = "" if v is None else str(v)
                w.update()
                changed.append([page.number + 1, name, kind, str(v)])
        s["detail"] = f"{len(changed)} fields filled"
    flatten = bool(p.get("flatten"))
    if flatten:
        with job.t.step("pymupdf", "Document.bake(annots=True, widgets=True)", "Flatten: turn the fields into ordinary page content") as s:
            doc.bake(annots=True, widgets=True)
            s["detail"] = "fields are now plain text"
    from .common import mu_save

    out = mu_save(job, doc, f"{f.stem}_filled.pdf", f"{f.stem}_filled.pdf")
    from pypdf import PdfReader

    with job.t.step("pypdf", "PdfReader(filled).get_fields()" if not flatten else "PdfReader(filled).pages[i].extract_text()",
                    "Read the saved file back to confirm the values stuck") as s:
        rr = PdfReader(job.path(f"{f.stem}_filled.pdf"))
        if flatten:
            txt = "\n".join(pg.extract_text() or "" for pg in rr.pages)
            confirmed = sum(1 for c in changed if c[2] in ("Text", "ComboBox", "ListBox") and c[3] and c[3] in txt)
            s["detail"] = f"{confirmed} text values found in page text"
            rows = [[c[1], c[3], "On the page" if c[3] in txt else ("ticked" if c[2] in ("CheckBox", "RadioButton") else "—")] for c in changed]
        else:
            now = rr.get_fields() or {}
            rows = [[c[1], c[3], str((now.get(c[1]) or {}).get("/V", ""))] for c in changed]
            s["detail"] = f"{len(now)} fields read back"
    return {"summary": f"Filled {len(changed)} field(s)" + (" and flattened the form." if flatten else "."),
            "views": [table("Fields filled", ["Field", "You entered", "Saved value"], rows), {"type": "pdf", "fid": out["fid"]}]}


# ---------------------------------------------------------------- compression

LEVELS = {"lossless": None, "balanced": (150, 110, 80), "strong": (96, 72, 60)}


def compress(job: Job, f: ShelfFile, p: dict) -> dict:
    import pymupdf
    from pypdf import PdfReader, PdfWriter

    level = p.get("level", "balanced")
    before = f.path.stat().st_size
    doc = mu_open(job, f)
    if LEVELS.get(level):
        thr, target, q = LEVELS[level]
        with job.t.step("pymupdf", f"Document.rewrite_images(dpi_threshold={thr}, dpi_target={target}, quality={q})",
                        "Downsample oversized images and re-encode them as JPEG") as s:
            doc.rewrite_images(dpi_threshold=thr, dpi_target=target, quality=q)
            s["detail"] = f"images above {thr} dpi → {target} dpi"
    if level == "strong":
        with job.t.step("pymupdf", "Document.subset_fonts()", "Keep only the glyphs each font actually uses") as s:
            try:
                doc.subset_fonts()
                s["detail"] = "done"
            except Exception as e:
                s["detail"] = f"skipped ({e.__class__.__name__})"
    tmp = job.path("_stage1.pdf")
    with job.t.step("pymupdf", "Document.save(garbage=4, deflate=True, clean=True, use_objstms=1)",
                    "Drop unused objects, merge duplicates, compress every stream") as s:
        doc.save(tmp, garbage=4, deflate=True, deflate_images=True, deflate_fonts=True, clean=True, use_objstms=1)
        doc.close()
        s["detail"] = human_bytes(tmp.stat().st_size)
    with job.t.step("pypdf", "PdfWriter(clone_from).compress_identical_objects(remove_identicals=True, remove_orphans=True)",
                    "Second pass: merge identical objects pypdf can still find") as s:
        w = PdfWriter(clone_from=PdfReader(tmp))
        for pg in w.pages:
            pg.compress_content_streams(level=9)
        w.compress_identical_objects(remove_identicals=True, remove_orphans=True)
        stage2 = job.path("_stage2.pdf")
        with stage2.open("wb") as fh:
            w.write(fh)
        s["detail"] = human_bytes(stage2.stat().st_size)
    best = min([tmp, stage2], key=lambda x: x.stat().st_size)
    name = f"{f.stem}_compressed.pdf"
    after = best.stat().st_size
    if after >= before:
        job.path(name).write_bytes(f.path.read_bytes())
        after = before
        verdict = "Already compact — kept the original bytes."
    else:
        best.replace(job.path(name))
        verdict = f"Saved {human_bytes(before - after)} ({100 - 100 * after / before:.0f}% smaller)."
    for t in (tmp, stage2):
        if t.exists():
            t.unlink()
    job.t.add("stdlib", "compare sizes", "Keep whichever pass produced the smaller file", verdict)
    out = job.output(name, name, shelve=True)
    return {"summary": verdict,
            "views": [{"type": "meter", "before": before, "after": after, "before_label": human_bytes(before), "after_label": human_bytes(after)},
                      stats(("Before", human_bytes(before)), ("After", human_bytes(after)), ("Level", level)), {"type": "pdf", "fid": out["fid"]}]}
