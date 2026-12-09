"""Reading things out of a PDF: text, images, links, tables, metadata, bookmarks, coordinates,
vector drawings, annotations, fonts, search."""
from __future__ import annotations

import io
import re
from collections import Counter, defaultdict

from ..core import Job, ShelfFile, UserError, fmt_pages, human_bytes, parse_pages
from .common import (df_view, find_tables, hexcolor, kv, mu_open, page_img, pp_reader, rows_to_df,
                     stats, table, write_excel, zip_files)

MAX_OVERLAY_BOXES = 2500


def _words(text: str) -> int:
    return len(re.findall(r"\w+", text))


# ---------------------------------------------------------------- 1. text

def _text_with(job: Job, f: ShelfFile, eng: str, idx: list[int], layout: bool) -> tuple[list[str], float]:
    texts: list[str] = []
    if eng == "pymupdf":
        import pymupdf

        with job.t.step("pymupdf", f'Page.get_text("text", sort=True) × {len(idx)}',
                        "Read the text layer in natural reading order") as s:
            doc = pymupdf.open(f.path)
            texts = [doc[i].get_text("text", sort=True) for i in idx]
            doc.close()
    elif eng == "pdfplumber":
        import pdfplumber

        with job.t.step("pdfplumber", f"Page.extract_text(layout={layout}) × {len(idx)}",
                        "Rebuild lines from individual character positions") as s:
            with pdfplumber.open(f.path) as pdf:
                texts = [(pdf.pages[i].extract_text(layout=layout) or "") for i in idx]
    else:
        from pypdf import PdfReader

        mode = "layout" if layout else "plain"
        with job.t.step("pypdf", f'PageObject.extract_text(extraction_mode="{mode}") × {len(idx)}',
                        "Decode the content streams in pure Python") as s:
            r = PdfReader(f.path)
            if r.is_encrypted:
                r.decrypt("")
            texts = [(r.pages[i].extract_text(extraction_mode=mode) or "") for i in idx]
    s["detail"] = f"{sum(len(t) for t in texts):,} characters"
    return texts, s["ms"]


def extract_text(job: Job, f: ShelfFile, p: dict) -> dict:
    doc = mu_open(job, f)
    n = doc.page_count
    doc.close()
    idx = parse_pages(p.get("pages"), n)
    engine = p.get("engine", "pymupdf")
    layout = bool(p.get("layout"))
    whole = p.get("mode", "pages") == "whole"
    engines = ["pymupdf", "pdfplumber", "pypdf"] if engine == "compare" else [engine]
    results = {e: _text_with(job, f, e, idx, layout) for e in engines}
    main_texts = results[engines[0]][0]

    views = []
    total = "".join(main_texts)
    empty = [idx[k] for k, t in enumerate(main_texts) if not t.strip()]
    views.append(stats(("Pages read", len(idx)), ("Words", f"{_words(total):,}"),
                       ("Characters", f"{len(total):,}"), ("Pages with no text", len(empty))))
    if engine == "compare":
        rows = []
        for e in engines:
            texts, ms = results[e]
            t = "".join(texts)
            rows.append([e, f"{len(t):,}", f"{_words(t):,}", sum(1 for x in texts if not x.strip()), f"{ms:.0f}"])
        views.append(table("Three engines, same pages", ["Library", "Characters", "Words", "Empty pages", "Time (ms)"], rows,
                           "Differences come from how each library orders characters and treats spacing."))
    for e in engines:
        texts = results[e][0]
        if whole:
            body = "\n\n".join(f"──── Page {i + 1} ────\n{t.strip()}" for i, t in zip(idx, texts))
            pages = [{"label": "Whole document", "text": body}]
        else:
            pages = [{"label": f"Page {i + 1}", "text": t.strip() or "(no text layer on this page — try OCR)"} for i, t in zip(idx, texts)]
        views.append({"type": "text", "title": f"Text · {e}", "pages": pages})
    if empty and len(empty) == len(idx):
        views.insert(1, {"type": "note", "tone": "warn",
                         "text": "This PDF has no text layer — it's probably scanned. Run OCR to read it."})

    body = "\n\n".join(f"──── Page {i + 1} ────\n{t.strip()}" for i, t in zip(idx, main_texts))
    job.path(f"{f.stem}.txt").write_text(body, encoding="utf-8")
    job.output(f"{f.stem}.txt", "Whole document (.txt)")
    members = []
    for i, t in zip(idx, main_texts):
        nm = f"pages/page_{i + 1:03d}.txt"
        job.path(nm).write_text(t, encoding="utf-8")
        members.append(nm)
    zip_files(job, f"{f.stem}_pages.zip", members, "One .txt per page (.zip)")
    return {"summary": f"Read {_words(total):,} words from {len(idx)} page(s) with {', '.join(engines)}.", "views": views}


# ---------------------------------------------------------------- 2. images

def extract_images(job: Job, f: ShelfFile, p: dict) -> dict:
    import pymupdf
    from PIL import Image

    doc = mu_open(job, f)
    idx = parse_pages(p.get("pages"), doc.page_count)
    min_px = int(p.get("min_size") or 0)
    seen: dict[int, dict] = {}
    skipped = 0
    with job.t.step("pymupdf", "Page.get_images(full=True) → Document.extract_image(xref)",
                    "List each page's image XObjects and pull the original encoded bytes") as s:
        for i in idx:
            page = doc[i]
            for img in page.get_images(full=True):
                xref, smask = img[0], img[1]
                if xref in seen:
                    seen[xref]["pages"].append(i + 1)
                    continue
                info = doc.extract_image(xref)
                if not info:
                    continue
                w, h = info["width"], info["height"]
                if w < min_px or h < min_px:
                    skipped += 1
                    seen[xref] = {"skip": True, "pages": [i + 1]}
                    continue
                data, ext = info["image"], info["ext"]
                if smask:
                    try:
                        pix = pymupdf.Pixmap(doc, xref)
                        if pix.alpha:
                            pix = pymupdf.Pixmap(pix, 0)
                        pix = pymupdf.Pixmap(pix, pymupdf.Pixmap(doc, smask))
                        if pix.colorspace and pix.colorspace.n > 3:
                            pix = pymupdf.Pixmap(pymupdf.csRGB, pix)
                        data, ext = pix.tobytes("png"), "png"
                    except Exception:
                        pass
                name = f"images/p{i + 1:03d}_xref{xref}.{ext}"
                job.path(name).write_bytes(data)
                rects = page.get_image_rects(xref)
                seen[xref] = {"name": name, "pages": [i + 1], "w": w, "h": h, "ext": ext, "bytes": len(data),
                              "cs": info.get("cs-name") or "", "bpc": info.get("bpc"),
                              "rect": [round(v) for v in rects[0]] if rects else None}
        s["detail"] = f"{sum(1 for v in seen.values() if not v.get('skip'))} unique images"
    doc.close()
    items = [v for v in seen.values() if not v.get("skip")]

    with job.t.step("pdfplumber", "Page.images", "Cross-check how many image placements each page has") as s:
        import pdfplumber

        with pdfplumber.open(f.path) as pdf:
            placements = sum(len(pdf.pages[i].images) for i in idx)
        s["detail"] = f"{placements} placements"

    gallery = []
    with job.t.step("pillow", "Image.open() → thumbnail((420, 420)) → save PNG",
                    "Decode every image once and make a preview") as s:
        for it in items:
            try:
                with Image.open(job.path(it["name"])) as im:
                    it["mode"] = im.mode
                    im = im.convert("RGBA" if "A" in im.getbands() else "RGB")
                    im.thumbnail((420, 420))
                    tn = "thumbs/" + it["name"].split("/")[-1].rsplit(".", 1)[0] + ".png"
                    im.save(job.path(tn))
                    it["thumb"] = job.url(tn)
            except Exception:
                it["thumb"] = None
            gallery.append({"src": it.get("thumb"), "href": job.url(it["name"]),
                            "caption": f"Page {', '.join(map(str, it['pages']))} · {it['w']}×{it['h']} · {it['ext'].upper()}"})
        s["detail"] = f"{len(gallery)} previews"

    for it in items:
        job.output(it["name"], it["name"].split("/")[-1], hidden=True)
    if items:
        zip_files(job, f"{f.stem}_images.zip", [it["name"] for it in items], f"All {len(items)} images (.zip)")
    rows = [[", ".join(map(str, it["pages"])), it["name"].split("/")[-1], it["ext"].upper(), f"{it['w']}×{it['h']}",
             it["cs"], it.get("bpc") or "", human_bytes(it["bytes"]), str(it["rect"] or "")] for it in items]
    views = [stats(("Unique images", len(items)), ("Placements on pages", placements),
                   ("Skipped as tiny", skipped), ("Total size", human_bytes(sum(it["bytes"] for it in items))))]
    if gallery:
        views.append({"type": "gallery", "title": "Embedded images", "items": gallery})
        views.append(table("Image details", ["Page", "File", "Format", "Pixels", "Colour space", "Bits", "Size", "Placed at (x0, y0, x1, y1)"], rows))
    else:
        views.append({"type": "note", "tone": "info", "text": "No embedded images on these pages."})
    return {"summary": f"Pulled {len(items)} embedded image(s) from pages {fmt_pages(idx)}.", "views": views}


# ---------------------------------------------------------------- 3. links

URL_RE = re.compile(r"(?:https?://|www\.)[^\s<>\"'()\[\]{}]+[^\s<>\"'()\[\]{}.,;:!?]", re.I)
MAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]*\w")


def extract_links(job: Job, f: ShelfFile, p: dict) -> dict:
    import pymupdf

    doc = mu_open(job, f)
    idx = parse_pages(p.get("pages"), doc.page_count)
    kinds = {pymupdf.LINK_URI: "Web link", pymupdf.LINK_GOTO: "Jump to page", pymupdf.LINK_GOTOR: "Other PDF",
             pymupdf.LINK_LAUNCH: "Launch file", pymupdf.LINK_NAMED: "Named action"}
    rows, overlay, linked = [], [], set()
    with job.t.step("pymupdf", "Page.get_links() + Page.get_textbox(link['from'])",
                    "Read clickable link annotations and the words under each") as s:
        for i in idx:
            page = doc[i]
            boxes = []
            for ln in page.get_links():
                kind = kinds.get(ln.get("kind"), "Other")
                if ln.get("uri"):
                    target = ln["uri"]
                    linked.add(target.rstrip("/").lower())
                elif ln.get("page", -1) is not None and ln.get("page", -1) >= 0:
                    target = f"Page {ln['page'] + 1}"
                else:
                    target = ln.get("file") or ln.get("name") or ""
                anchor = page.get_textbox(ln["from"]).strip().replace("\n", " ")
                rows.append([i + 1, kind, target, anchor[:80], "Clickable link"])
                r = ln["from"]
                boxes.append([r.x0, r.y0, r.x1, r.y1, f"{kind}: {target}", "link"])
            if boxes:
                overlay.append({"page": i + 1, "img": page_img(f.fid, i), "w": page.rect.width, "h": page.rect.height, "boxes": boxes})
        s["detail"] = f"{len(rows)} clickable links"
    with job.t.step("stdlib", "re.finditer(URL / e-mail patterns, page text)",
                    "Catch web addresses and e-mails typed as plain text, which aren't clickable") as s:
        extra = 0
        for i in idx:
            text = doc[i].get_text("text")
            for m in URL_RE.finditer(text):
                u = m.group(0)
                if u.rstrip("/").lower() in linked or ("http://" + u).rstrip("/").lower() in linked or ("https://" + u).rstrip("/").lower() in linked:
                    continue
                rows.append([i + 1, "Web address", u, "", "Plain text only"])
                extra += 1
            for m in MAIL_RE.finditer(text):
                if f"mailto:{m.group(0)}".lower() in linked:
                    continue
                rows.append([i + 1, "E-mail", m.group(0), "", "Plain text only"])
                extra += 1
        s["detail"] = f"{extra} more found in text"
    doc.close()
    with job.t.step("pdfplumber", "Page.hyperlinks", "Cross-check the URI link count independently") as s:
        import pdfplumber

        with pdfplumber.open(f.path) as pdf:
            plumb = sum(len(pdf.pages[i].hyperlinks) for i in idx)
        s["detail"] = f"{plumb} hyperlinks"
    cols = ["Page", "Type", "Target", "Anchor text", "Found as"]
    if rows:
        import pandas as pd

        with job.t.step("pandas", "DataFrame(rows).to_csv('links.csv')", "Save the link list as CSV"):
            pd.DataFrame(rows, columns=cols).to_csv(job.path("links.csv"), index=False, encoding="utf-8-sig")
        job.output("links.csv", "Links (.csv)")
    views = [stats(("Clickable links", sum(1 for r in rows if r[4] == "Clickable link")),
                   ("Plain-text addresses", sum(1 for r in rows if r[4] != "Clickable link")),
                   ("pdfplumber URI count", plumb), ("Pages scanned", len(idx)))]
    if rows:
        views.append(table("Links and addresses", cols, rows))
    if overlay:
        views.append({"type": "overlay", "title": "Where the clickable areas sit", "pages": overlay[:8]})
    if not rows:
        views.append({"type": "note", "tone": "info", "text": "No links or web addresses on these pages."})
    return {"summary": f"Found {len(rows)} link(s) and address(es).", "views": views}


# ---------------------------------------------------------------- 4. tables

def extract_tables(job: Job, f: ShelfFile, p: dict) -> dict:
    doc = mu_open(job, f)
    n = doc.page_count
    sizes = {i: (doc[i].rect.width, doc[i].rect.height) for i in range(n)}
    doc.close()
    idx = parse_pages(p.get("pages"), n)
    found = find_tables(job, f, idx, p.get("engine", "pdfplumber"))
    views = []
    if not found:
        return {"summary": "No tables found on those pages.",
                "views": [{"type": "note", "tone": "info", "text": "No tables found. If the PDF is scanned, run OCR first; if columns are only aligned by spaces, try the other engine."}]}
    sheets = []
    with job.t.step("pandas", "DataFrame(rows) → header detection, numeric columns", "Tidy each raw cell grid") as s:
        for t in found:
            df = rows_to_df(t["rows"])
            t["df"] = df
            sheets.append((f"P{t['page']} T{t['n']} {t['engine'][:6]}", df, f"Page {t['page']}, table {t['n']} ({t['engine']})"))
        s["detail"] = f"{len(found)} DataFrames"
    views.append(stats(("Tables", len(found)), ("Pages with tables", len({t['page'] for t in found})),
                       ("Total rows", sum(len(t["df"]) for t in found))))
    for t in found[:24]:
        views.append(df_view(f"Page {t['page']} · table {t['n']} · {t['engine']}", t["df"]))
    by_page = defaultdict(list)
    for t in found:
        x0, y0, x1, y1 = t["bbox"]
        by_page[t["page"]].append([x0, y0, x1, y1, f"Table {t['n']} ({t['engine']})", "table" if t["engine"] == "pdfplumber" else "table2"])
    views.append({"type": "overlay", "title": "Detected table areas",
                  "pages": [{"page": pg, "img": page_img(f.fid, pg - 1), "w": sizes[pg - 1][0], "h": sizes[pg - 1][1], "boxes": b}
                            for pg, b in list(by_page.items())[:8]]})
    write_excel(job, f"{f.stem}_tables.xlsx", sheets, "All tables (.xlsx)")
    members = []
    for (title, df, _), t in zip(sheets, found):
        nm = f"csv/page{t['page']}_table{t['n']}_{t['engine']}.csv"
        df.to_csv(job.path(nm), index=False, encoding="utf-8-sig")
        members.append(nm)
    job.t.add("pandas", f"DataFrame.to_csv() × {len(members)}", "One CSV per table")
    zip_files(job, f"{f.stem}_tables_csv.zip", members, "One CSV per table (.zip)")
    return {"summary": f"Found {len(found)} table(s) on {len(by_page)} page(s).", "views": views}


# ---------------------------------------------------------------- 5. metadata

PAPER = {(595, 842): "A4", (612, 792): "Letter", (612, 1008): "Legal", (842, 1191): "A3", (420, 595): "A5",
         (499, 709): "B5", (522, 756): "Executive"}


def paper_name(w: float, h: float) -> str:
    a, b = sorted((w, h))
    for (pw, ph), nm in PAPER.items():
        if abs(a - pw) < 4 and abs(b - ph) < 4:
            return f"{nm} {'landscape' if w > h else 'portrait'}"
    return f"{w / 72 * 25.4:.0f} × {h / 72 * 25.4:.0f} mm"


def pdf_date(s: str | None) -> str:
    if not s:
        return ""
    m = re.match(r"D?:?(\d{4})(\d{2})?(\d{2})?(\d{2})?(\d{2})?(\d{2})?([Zz+\-])?(\d{2})?'?(\d{2})?", s)
    if not m:
        return s
    y, mo, d, hh, mi, ss, tz, th, tm = m.groups()
    out = f"{y}-{mo or '01'}-{d or '01'}"
    if hh:
        out += f" {hh}:{mi or '00'}:{ss or '00'}"
    if tz in ("+", "-") and th:
        out += f" {tz}{th}:{tm or '00'}"
    elif tz in ("Z", "z"):
        out += " UTC"
    return out


def metadata(job: Job, f: ShelfFile, p: dict) -> dict:
    import pymupdf

    doc = mu_open(job, f)
    with job.t.step("pymupdf", "Document.metadata", "Read the Info dictionary (title, author, subject…)") as s:
        md = doc.metadata or {}
        s["detail"] = f"{sum(1 for v in md.values() if v)} fields set"
    with job.t.step("pymupdf", "Document.permissions, is_form_pdf, get_toc(), Page.annots(), get_page_fonts()",
                    "Gather structural facts about the file") as s:
        perms = doc.permissions
        perm_names = {pymupdf.PDF_PERM_PRINT: "print", pymupdf.PDF_PERM_COPY: "copy", pymupdf.PDF_PERM_MODIFY: "edit",
                      pymupdf.PDF_PERM_ANNOTATE: "annotate", pymupdf.PDF_PERM_FORM: "fill forms",
                      pymupdf.PDF_PERM_ASSEMBLE: "assemble"}
        blocked = [nm for bit, nm in perm_names.items() if not perms & bit]
        sizes = Counter()
        annots = images = 0
        fonts = set()
        for page in doc:
            sizes[paper_name(page.rect.width, page.rect.height)] += 1
            annots += len(list(page.annots()))
            images += len(page.get_images())
            for ft in doc.get_page_fonts(page.number):
                fonts.add(ft[3])
        toc_n = len(doc.get_toc())
        s["detail"] = f"{len(sizes)} page size(s), {len(fonts)} fonts"
    facts = {
        "Pages": doc.page_count,
        "File size": human_bytes(f.path.stat().st_size),
        "Encryption": md.get("encryption") or "None",
        "Blocked actions": ", ".join(blocked) if blocked else "None — everything allowed",
        "Fillable form": "Yes" if doc.is_form_pdf else "No",
        "Bookmarks": toc_n,
        "Annotations": annots,
        "Image placements": images,
        "Fonts": len(fonts),
        "Attachments": doc.embfile_count(),
    }
    doc.close()
    r = pp_reader(job, f, "Read the same Info dictionary and header through pypdf")
    with job.t.step("pypdf", "PdfReader.pdf_header, metadata, page_layout, page_mode, xmp_metadata",
                    "Second reading of the metadata plus viewer preferences") as s:
        info = r.metadata or {}
        facts["PDF version"] = r.pdf_header.replace("%PDF-", "")
        facts["Opens with layout"] = str(r.page_layout or "default")
        facts["Opens with panel"] = str(r.page_mode or "default")
        try:
            facts["XMP metadata"] = "Present" if r.xmp_metadata is not None else "None"
        except Exception:
            facts["XMP metadata"] = "Unreadable"
        s["detail"] = f"{len(info)} Info keys"
    doc_info = {
        "Title": md.get("title") or "—",
        "Author": md.get("author") or "—",
        "Subject": md.get("subject") or "—",
        "Keywords": md.get("keywords") or "—",
        "Creator (app)": md.get("creator") or "—",
        "Producer (library)": md.get("producer") or "—",
        "Created": pdf_date(md.get("creationDate")) or "—",
        "Modified": pdf_date(md.get("modDate")) or "—",
    }
    raw = [[str(k), str(v)] for k, v in info.items()]
    views = [kv("Document information", doc_info), kv("File facts", facts),
             table("Page sizes", ["Size", "Pages"], [[k, v] for k, v in sizes.most_common()]),
             table("Raw Info dictionary (pypdf)", ["Key", "Value"], raw)]
    import json

    job.path("metadata.json").write_text(json.dumps({"info": doc_info, "facts": facts, "raw": dict(raw)}, indent=2, default=str), encoding="utf-8")
    job.output("metadata.json", "Metadata (.json)")
    return {"summary": f"“{doc_info['Title']}” by {doc_info['Author']} — {facts['Pages']} pages, PDF {facts['PDF version']}.", "views": views}


def edit_metadata(job: Job, f: ShelfFile, p: dict) -> dict:
    r = pp_reader(job, f)
    from pypdf import PdfWriter

    fields = {"/Title": p.get("title"), "/Author": p.get("author"), "/Subject": p.get("subject"),
              "/Keywords": p.get("keywords"), "/Creator": p.get("creator")}
    fields = {k: v.strip() for k, v in fields.items() if v and v.strip()}
    if not fields:
        raise UserError("Fill in at least one field to change.")
    with job.t.step("pypdf", "PdfWriter(clone_from=reader).add_metadata({...})", "Copy the PDF and write the new Info entries") as s:
        w = PdfWriter(clone_from=r)
        w.add_metadata(fields)
        s["detail"] = ", ".join(k.strip("/") for k in fields)
    from .common import pp_write

    out = pp_write(job, w, f"{f.stem}_meta.pdf", f"{f.stem}_meta.pdf")
    import pymupdf

    with job.t.step("pymupdf", "pymupdf.open(new).metadata", "Read the new file back to confirm") as s:
        d = pymupdf.open(job.path(f"{f.stem}_meta.pdf"))
        md = d.metadata
        d.close()
        s["detail"] = "confirmed" if all(md.get(k.strip("/").lower(), "") == v for k, v in fields.items()) else "check values"
    return {"summary": f"Updated {len(fields)} field(s).",
            "views": [kv("Metadata now", {k.title(): v for k, v in md.items() if k in ("title", "author", "subject", "keywords", "creator", "producer")}),
                      {"type": "pdf", "fid": out["fid"]}]}


# ---------------------------------------------------------------- 6. bookmarks / TOC

def toc(job: Job, f: ShelfFile, p: dict) -> dict:
    doc = mu_open(job, f)
    with job.t.step("pymupdf", "Document.get_toc(simple=False)", "Read the outline tree: level, title, target page") as s:
        items = doc.get_toc(simple=False)
        s["detail"] = f"{len(items)} entries"
    n = doc.page_count
    doc.close()
    r = pp_reader(job, f, "Walk the same /Outlines tree with pypdf")
    out: list[tuple[int, str, int]] = []

    def walk(nodes, level=1):
        for it in nodes:
            if isinstance(it, list):
                walk(it, level + 1)
            else:
                try:
                    pg = r.get_destination_page_number(it) + 1
                except Exception:
                    pg = 0
                out.append((level, str(it.title), pg))

    with job.t.step("pypdf", "PdfReader.outline → get_destination_page_number()", "Cross-check titles and pages") as s:
        walk(r.outline)
        s["detail"] = f"{len(out)} entries"
    tree = [{"level": it[0], "title": it[1], "page": it[2], "img": page_img(f.fid, it[2] - 1, 300) if 0 < it[2] <= n else None} for it in items]
    if not tree:
        return {"summary": "This PDF has no bookmarks.",
                "views": [{"type": "note", "tone": "info", "text": "No bookmarks here. Use “Auto-bookmarks” to build them from the headings."}]}
    import json

    job.path("bookmarks.json").write_text(json.dumps([{"level": t["level"], "title": t["title"], "page": t["page"]} for t in tree], indent=2), encoding="utf-8")
    job.output("bookmarks.json", "Bookmarks (.json)")
    agree = len(out) == len(items) and all(a[1] == b[1] and a[2] == b[2] for a, b in zip(out, items))
    return {"summary": f"{len(tree)} bookmarks, {max(t['level'] for t in tree)} level(s) deep.",
            "views": [stats(("Bookmarks", len(tree)), ("Deepest level", max(t["level"] for t in tree)),
                            ("pypdf agrees", "Yes" if agree else f"{len(out)} vs {len(items)}")),
                      {"type": "tree", "title": "Table of contents", "items": tree}]}


def auto_bookmarks(job: Job, f: ShelfFile, p: dict) -> dict:
    doc = mu_open(job, f)
    spans = []
    with job.t.step("pymupdf", 'Page.get_text("dict") → blocks → lines → spans', "Measure every line's font size and weight") as s:
        for page in doc:
            for b in page.get_text("dict")["blocks"]:
                for ln in b.get("lines", []):
                    text = "".join(sp["text"] for sp in ln["spans"]).strip()
                    if not text or not ln["spans"]:
                        continue
                    sp = max(ln["spans"], key=lambda x: len(x["text"]))
                    spans.append((page.number, round(sp["size"], 1), bool(sp["flags"] & 16) or "bold" in sp["font"].lower(), text, ln["bbox"][1]))
        s["detail"] = f"{len(spans)} lines measured"
    if not spans:
        raise UserError("No text layer to find headings in. Run OCR first.")
    weight = Counter()
    for _, size, _, text, _ in spans:
        weight[size] += len(text)
    body = weight.most_common(1)[0][0]
    head_sizes = sorted({sz for _, sz, bold, text, _ in spans if sz >= body * 1.18 and len(text) < 90}, reverse=True)[:3]
    levels = {sz: k + 1 for k, sz in enumerate(head_sizes)}
    toc_items = []
    for pno, sz, bold, text, y in spans:
        if sz in levels and len(text) >= 3 and not re.fullmatch(r"[\d\W]+", text):
            lvl = levels[sz]
            if toc_items and toc_items[-1][2] == pno + 1 and toc_items[-1][0] == lvl and toc_items[-1][1] == text:
                continue
            toc_items.append([lvl, text[:120], pno + 1])
    if toc_items and toc_items[0][0] != 1:
        shift = toc_items[0][0] - 1
        toc_items = [[max(1, a - shift), b, c] for a, b, c in toc_items]
    fixed = []
    for it in toc_items:  # a level may only go one deeper than the previous entry
        prev = fixed[-1][0] if fixed else 0
        fixed.append([min(it[0], prev + 1), it[1], it[2]])
    if not fixed:
        raise UserError(f"Couldn't tell headings apart from body text (body size {body} pt).")
    with job.t.step("pymupdf", "Document.set_toc(items)", "Write the new outline into the PDF") as s:
        doc.set_toc(fixed)
        s["detail"] = f"{len(fixed)} bookmarks from sizes {', '.join(map(str, head_sizes))} pt"
    from .common import mu_save

    out = mu_save(job, doc, f"{f.stem}_bookmarked.pdf", f"{f.stem}_bookmarked.pdf")
    return {"summary": f"Built {len(fixed)} bookmarks from headings (body text is {body} pt).",
            "views": [stats(("Bookmarks", len(fixed)), ("Body size", f"{body} pt"), ("Heading sizes", ", ".join(f"{h} pt" for h in head_sizes))),
                      {"type": "tree", "title": "New outline", "items": [{"level": a, "title": b, "page": c, "img": None} for a, b, c in fixed]},
                      {"type": "pdf", "fid": out["fid"]}]}


# ---------------------------------------------------------------- 7. coordinates

def coords(job: Job, f: ShelfFile, p: dict) -> dict:
    doc = mu_open(job, f)
    idx = parse_pages(p.get("pages") or "1", doc.page_count, unique=True)
    gran = p.get("level", "words")
    engine = p.get("engine", "pymupdf")
    rows, overlay = [], []
    if engine == "pymupdf":
        call = {"words": 'Page.get_text("words", sort=True)', "lines": 'Page.get_text("dict") → lines',
                "blocks": 'Page.get_text("dict") → blocks', "chars": 'Page.get_text("rawdict") → chars'}[gran]
        with job.t.step("pymupdf", call, f"Get every {gran[:-1]} with its bounding box (points, top-left origin)") as s:
            for i in idx:
                page = doc[i]
                boxes = []
                if gran == "words":
                    for w in page.get_text("words", sort=True):
                        rows.append([i + 1, w[4], *[round(v, 2) for v in w[:4]], "", "", f"b{w[5]} l{w[6]} w{w[7]}"])
                elif gran == "chars":
                    for b in page.get_text("rawdict")["blocks"]:
                        for ln in b.get("lines", []):
                            for sp in ln["spans"]:
                                for ch in sp["chars"]:
                                    rows.append([i + 1, ch["c"], *[round(v, 2) for v in ch["bbox"]], sp["font"], round(sp["size"], 1), hexcolor(sp["color"])])
                else:
                    for b in page.get_text("dict")["blocks"]:
                        if b.get("type") == 1:
                            rows.append([i + 1, "[image]", *[round(v, 2) for v in b["bbox"]], "", "", f"{b.get('width')}×{b.get('height')} px"])
                            continue
                        if gran == "blocks":
                            spans = [sp for ln in b.get("lines", []) for sp in ln["spans"]]
                            text = " ".join("".join(sp["text"] for sp in ln["spans"]) for ln in b.get("lines", []))
                            sp0 = spans[0] if spans else {"font": "", "size": 0, "color": 0}
                            rows.append([i + 1, text.strip(), *[round(v, 2) for v in b["bbox"]], sp0["font"], round(sp0["size"], 1), hexcolor(sp0["color"])])
                        else:
                            for ln in b.get("lines", []):
                                if not ln["spans"]:
                                    continue
                                text = "".join(sp["text"] for sp in ln["spans"])
                                sp0 = max(ln["spans"], key=lambda x: len(x["text"]))
                                rows.append([i + 1, text.strip(), *[round(v, 2) for v in ln["bbox"]], sp0["font"], round(sp0["size"], 1), hexcolor(sp0["color"])])
                for r_ in rows:
                    if r_[0] == i + 1 and len(boxes) < MAX_OVERLAY_BOXES:
                        boxes.append([r_[2], r_[3], r_[4], r_[5], str(r_[1])[:60], gran])
                overlay.append({"page": i + 1, "img": page_img(f.fid, i), "w": page.rect.width, "h": page.rect.height, "boxes": boxes})
            s["detail"] = f"{len(rows):,} {gran}"
    else:
        import pdfplumber

        call = {"words": "Page.extract_words(extra_attrs=['fontname','size'])", "lines": "Page.extract_text_lines()",
                "blocks": "Page.extract_text_lines()", "chars": "Page.chars"}[gran]
        with job.t.step("pdfplumber", call, f"Get every {gran[:-1]} with x0, top, x1, bottom (points, top-left origin)") as s:
            with pdfplumber.open(f.path) as pdf:
                for i in idx:
                    pg = pdf.pages[i]
                    boxes = []
                    if gran == "words":
                        items = pg.extract_words(extra_attrs=["fontname", "size"])
                        for w in items:
                            rows.append([i + 1, w["text"], round(w["x0"], 2), round(w["top"], 2), round(w["x1"], 2), round(w["bottom"], 2), w.get("fontname", ""), round(w.get("size", 0), 1), ""])
                    elif gran == "chars":
                        for c in pg.chars:
                            rows.append([i + 1, c["text"], round(c["x0"], 2), round(c["top"], 2), round(c["x1"], 2), round(c["bottom"], 2), c.get("fontname", ""), round(c.get("size", 0), 1), str(c.get("non_stroking_color", ""))])
                    else:
                        for ln in pg.extract_text_lines():
                            ch = ln.get("chars") or [{}]
                            rows.append([i + 1, ln["text"], round(ln["x0"], 2), round(ln["top"], 2), round(ln["x1"], 2), round(ln["bottom"], 2), ch[0].get("fontname", ""), round(ch[0].get("size", 0), 1), ""])
                    for r_ in rows:
                        if r_[0] == i + 1 and len(boxes) < MAX_OVERLAY_BOXES:
                            boxes.append([r_[2], r_[3], r_[4], r_[5], str(r_[1])[:60], gran])
                    overlay.append({"page": i + 1, "img": page_img(f.fid, i), "w": float(pg.width), "h": float(pg.height), "boxes": boxes})
            s["detail"] = f"{len(rows):,} {gran}"
    doc.close()
    cols = ["Page", "Text", "x0", "y0", "x1", "y1", "Font", "Size", "Colour / extra"]
    import pandas as pd

    with job.t.step("pandas", "DataFrame.to_csv('coordinates.csv')", "Save every box for spreadsheets or plotting"):
        pd.DataFrame(rows, columns=cols).to_csv(job.path("coordinates.csv"), index=False, encoding="utf-8-sig")
    job.output("coordinates.csv", f"All {len(rows):,} boxes (.csv)")
    return {"summary": f"{len(rows):,} {gran} with bounding boxes on page(s) {fmt_pages(idx)} ({engine}).",
            "views": [stats((gran.title(), f"{len(rows):,}"), ("Pages", fmt_pages(idx)), ("Units", "PDF points (1/72 in)"), ("Origin", "top-left")),
                      {"type": "overlay", "title": "Hover a box to see its text", "pages": overlay[:4]},
                      table(f"First {min(400, len(rows))} {gran}", cols, rows[:400], f"{len(rows):,} in the CSV" if len(rows) > 400 else "")]}


# ---------------------------------------------------------------- 8. vector graphics

def vectors(job: Job, f: ShelfFile, p: dict) -> dict:
    doc = mu_open(job, f)
    idx = parse_pages(p.get("pages"), doc.page_count, unique=True)
    per_page, overlay, rows = [], [], []
    palette = Counter()
    ops = Counter()
    with job.t.step("pymupdf", "Page.get_drawings()", "Read every path: its segments, stroke, fill and width") as s:
        total = 0
        for i in idx:
            page = doc[i]
            paths = page.get_drawings()
            total += len(paths)
            c = Counter()
            boxes = []
            for k, d in enumerate(paths):
                kinds = Counter(it[0] for it in d["items"])
                c.update(kinds)
                ops.update(kinds)
                stroke, fill = hexcolor(d.get("color")), hexcolor(d.get("fill"))
                if stroke:
                    palette[stroke] += 1
                if fill:
                    palette[fill] += 1
                r = d["rect"]
                kind = {"f": "fill", "s": "stroke", "fs": "fill+stroke"}.get(d.get("type"), d.get("type") or "?")
                if len(rows) < 400:
                    rows.append([i + 1, k + 1, kind, ", ".join(f"{v} {n}" for n, v in kinds.items()),
                                 f"{r.x0:.1f}, {r.y0:.1f}, {r.x1:.1f}, {r.y1:.1f}", stroke or "", fill or "", round(d.get("width") or 0, 2)])
                if len(boxes) < MAX_OVERLAY_BOXES:
                    boxes.append([r.x0, r.y0, r.x1, r.y1, f"{kind} · {stroke or fill or ''}", "vector"])
            per_page.append([i + 1, len(paths), c.get("l", 0), c.get("c", 0), c.get("re", 0), c.get("qu", 0)])
            if paths:
                overlay.append({"page": i + 1, "img": page_img(f.fid, i), "w": page.rect.width, "h": page.rect.height, "boxes": boxes})
        s["detail"] = f"{total:,} paths"
    with job.t.step("pdfplumber", "Page.lines, Page.rects, Page.curves", "Count lines, rectangles and curves independently") as s:
        import pdfplumber

        with pdfplumber.open(f.path) as pdf:
            pl = [sum(len(getattr(pdf.pages[i], a)) for i in idx) for a in ("lines", "rects", "curves")]
        s["detail"] = f"{pl[0]} lines, {pl[1]} rects, {pl[2]} curves"
    svg_page = next((pp[0] - 1 for pp in per_page if pp[1]), idx[0])
    with job.t.step("pymupdf", f"Page.get_svg_image(text_as_path=False) on page {svg_page + 1}", "Export the page's drawing as editable SVG") as s:
        svg = doc[svg_page].get_svg_image(text_as_path=False)
        job.path(f"page{svg_page + 1}.svg").write_text(svg, encoding="utf-8")
        s["detail"] = human_bytes(len(svg))
    doc.close()
    job.output(f"page{svg_page + 1}.svg", f"Page {svg_page + 1} as SVG")
    import pandas as pd

    pd.DataFrame(rows, columns=["Page", "Path", "Paint", "Segments", "Bounding box", "Stroke", "Fill", "Width"]).to_csv(job.path("drawings.csv"), index=False)
    job.t.add("pandas", "DataFrame.to_csv('drawings.csv')", "Save the path list")
    job.output("drawings.csv", "Paths (.csv)")
    total_paths = sum(pp[1] for pp in per_page)
    views = [stats(("Paths", f"{total_paths:,}"), ("Line segments", ops.get("l", 0)), ("Bézier curves", ops.get("c", 0)),
                   ("Rectangles", ops.get("re", 0)), ("pdfplumber (lines/rects/curves)", f"{pl[0]} / {pl[1]} / {pl[2]}")),
             {"type": "swatches", "title": "Colours used in drawings", "items": [{"hex": h, "count": n} for h, n in palette.most_common(16)]},
             table("Per page", ["Page", "Paths", "Lines", "Curves", "Rects", "Quads"], per_page)]
    if overlay:
        views.append({"type": "overlay", "title": "Drawing bounding boxes", "pages": overlay[:4]})
    views.append({"type": "gallery", "title": f"Page {svg_page + 1} exported as SVG", "items": [{"src": job.url(f'page{svg_page + 1}.svg'), "href": job.url(f'page{svg_page + 1}.svg'), "caption": "Vector SVG — zoom without blur", "wide": True}]})
    views.append(table("Paths (first 400)", ["Page", "Path", "Paint", "Segments", "Bounding box", "Stroke", "Fill", "Width"], rows))
    return {"summary": f"{total_paths:,} vector paths on {len(idx)} page(s).", "views": views}


# ---------------------------------------------------------------- 9. annotations

def annotations(job: Job, f: ShelfFile, p: dict) -> dict:
    doc = mu_open(job, f)
    idx = parse_pages(p.get("pages"), doc.page_count, unique=True)
    rows, overlay = [], []
    kinds = Counter()
    with job.t.step("pymupdf", "Page.annots() → Annot.type, info, rect, colors, vertices",
                    "Read comments, highlights, notes and shapes with their authors and dates") as s:
        for i in idx:
            page = doc[i]
            boxes = []
            for a in page.annots():
                kind = a.type[1]
                kinds[kind] += 1
                info = a.info or {}
                marked = ""
                if kind in ("Highlight", "Underline", "StrikeOut", "Squiggly") and a.vertices:
                    import pymupdf

                    v = a.vertices
                    parts = []
                    for q in range(0, len(v) - 3, 4):
                        rect = pymupdf.Quad(v[q:q + 4]).rect
                        parts.append(page.get_text("text", clip=rect).strip())
                    marked = " ".join(x for x in parts if x).replace("\n", " ")
                r = a.rect
                col = hexcolor((a.colors or {}).get("stroke")) or hexcolor((a.colors or {}).get("fill")) or ""
                rows.append([i + 1, kind, info.get("title", ""), info.get("content", "").replace("\r", " ").strip(), marked,
                             col, pdf_date(info.get("modDate") or info.get("creationDate")), f"{r.x0:.0f}, {r.y0:.0f}, {r.x1:.0f}, {r.y1:.0f}"])
                boxes.append([r.x0, r.y0, r.x1, r.y1, f"{kind}: {(info.get('content') or marked)[:50]}", "annot"])
            if boxes:
                overlay.append({"page": i + 1, "img": page_img(f.fid, i), "w": page.rect.width, "h": page.rect.height, "boxes": boxes})
        s["detail"] = f"{len(rows)} annotations"
    doc.close()
    r = pp_reader(job, f, "Look at the raw /Annots arrays too")
    with job.t.step("pypdf", "PageObject['/Annots'] → /Subtype", "Count every annotation subtype, links and form widgets included") as s:
        raw = Counter()
        for i in idx:
            for ref in r.pages[i].get("/Annots") or []:
                try:
                    raw[str(ref.get_object().get("/Subtype", "?")).lstrip("/")] += 1
                except Exception:
                    raw["?"] += 1
        s["detail"] = ", ".join(f"{v} {k}" for k, v in raw.most_common()) or "none"
    cols = ["Page", "Type", "Author", "Comment", "Marked text", "Colour", "Date", "Rect"]
    if rows:
        import pandas as pd

        pd.DataFrame(rows, columns=cols).to_csv(job.path("annotations.csv"), index=False, encoding="utf-8-sig")
        job.t.add("pandas", "DataFrame.to_csv('annotations.csv')", "Save the comment list")
        job.output("annotations.csv", "Annotations (.csv)")
    views = [stats(("Annotations", len(rows)), *[(k, v) for k, v in kinds.most_common(4)]),
             table("pypdf's raw count (includes links and form widgets)", ["Subtype", "Count"], [[k, v] for k, v in raw.most_common()])]
    if rows:
        views.insert(1, table("Comments, highlights and marks", cols, rows))
        views.insert(2, {"type": "overlay", "title": "Where they sit", "pages": overlay[:6]})
    else:
        views.insert(1, {"type": "note", "tone": "info", "text": "No comments or highlights on these pages."})
    return {"summary": f"{len(rows)} annotation(s): " + (", ".join(f"{v} {k}" for k, v in kinds.most_common()) or "none") + ".", "views": views}


# ---------------------------------------------------------------- extras: fonts, search

def fonts(job: Job, f: ShelfFile, p: dict) -> dict:
    doc = mu_open(job, f)
    agg: dict[str, dict] = {}
    with job.t.step("pymupdf", "Document.get_page_fonts(pno, full=True)", "List each font resource per page") as s:
        for page in doc:
            for xref, ext, ftype, base, name, enc, *_ in doc.get_page_fonts(page.number, full=True):
                key = base or name
                a = agg.setdefault(key, {"type": ftype, "embedded": ext not in ("n/a", ""), "ext": ext, "enc": enc, "pages": set(),
                                         "subset": bool(re.match(r"^[A-Z]{6}\+", base or ""))})
                a["pages"].add(page.number + 1)
        s["detail"] = f"{len(agg)} fonts"
    doc.close()
    with job.t.step("pdfplumber", "Page.chars → fontname, size", "Measure how much text each font and size sets") as s:
        import pdfplumber

        usage, sizes = Counter(), Counter()
        with pdfplumber.open(f.path) as pdf:
            for pg in pdf.pages[:60]:
                for c in pg.chars:
                    usage[c["fontname"]] += 1
                    sizes[round(c["size"], 1)] += 1
        s["detail"] = f"{sum(usage.values()):,} characters"
    rows = []
    for k, a in sorted(agg.items(), key=lambda kv_: -len(kv_[1]["pages"])):
        chars = sum(v for fn, v in usage.items() if fn == k or fn.endswith("+" + k.split("+")[-1]) or k.endswith(fn))
        rows.append([re.sub(r"^[A-Z]{6}\+", "", k), a["type"], "Yes" if a["embedded"] else "No", "Yes" if a["subset"] else "No", a["enc"], fmt_pages([x - 1 for x in a["pages"]]), f"{chars:,}"])
    return {"summary": f"{len(agg)} font(s); {sum(1 for a in agg.values() if not a['embedded'])} not embedded.",
            "views": [stats(("Fonts", len(agg)), ("Embedded", sum(1 for a in agg.values() if a["embedded"])), ("Most-used size", f"{sizes.most_common(1)[0][0]} pt" if sizes else "—")),
                      table("Fonts", ["Font", "Type", "Embedded", "Subset", "Encoding", "Pages", "Characters set"], rows),
                      table("Text sizes", ["Size (pt)", "Characters"], [[k, f"{v:,}"] for k, v in sizes.most_common(12)])]}


def search_highlight(job: Job, f: ShelfFile, p: dict) -> dict:
    q = (p.get("query") or "").strip()
    if not q:
        raise UserError("Type the words to look for.")
    color = p.get("color") or "#ffd400"
    rgb = tuple(int(color.lstrip("#")[k:k + 2], 16) / 255 for k in (0, 2, 4))
    doc = mu_open(job, f)
    rows, overlay, hits = [], [], 0
    with job.t.step("pymupdf", f"Page.search_for({q!r}, quads=True) → add_highlight_annot()", "Find every match and lay a highlight over it") as s:
        for page in doc:
            quads = page.search_for(q, quads=True)
            if not quads:
                continue
            hits += len(quads)
            annot = page.add_highlight_annot(quads)
            annot.set_colors(stroke=rgb)
            annot.set_info(content=f"Search: {q}", title="PDF Press")
            annot.update()
            text = page.get_text("text")
            for m in re.finditer(re.escape(q), text, re.I):
                ctx = text[max(0, m.start() - 40): m.end() + 40].replace("\n", " ")
                rows.append([page.number + 1, f"…{ctx}…"])
            overlay.append({"page": page.number + 1, "img": page_img(f.fid, page.number), "w": page.rect.width, "h": page.rect.height,
                            "boxes": [[qd.rect.x0, qd.rect.y0, qd.rect.x1, qd.rect.y1, q, "hit"] for qd in quads]})
        s["detail"] = f"{hits} matches"
    if not hits:
        doc.close()
        return {"summary": f"“{q}” doesn't appear in this PDF.", "views": [{"type": "note", "tone": "info", "text": f"No matches for “{q}”. Search ignores case; scanned pages need OCR first."}]}
    from .common import mu_save

    out = mu_save(job, doc, f"{f.stem}_highlighted.pdf", f"{f.stem}_highlighted.pdf")
    return {"summary": f"Highlighted {hits} match(es) of “{q}” on {len(overlay)} page(s).",
            "views": [stats(("Matches", hits), ("Pages", len(overlay))), table("In context", ["Page", "Context"], rows[:200]),
                      {"type": "overlay", "title": "Matches", "pages": overlay[:6]}, {"type": "pdf", "fid": out["fid"]}]}
