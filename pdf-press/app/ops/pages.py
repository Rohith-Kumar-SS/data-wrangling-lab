"""Page surgery: add, remove, split, merge, crop, extract, rotate, organise, combine,
watermark, page numbers, redaction, compare, images to PDF."""
from __future__ import annotations

import io
import re

from ..core import Job, ShelfFile, UserError, fmt_pages, get_file, human_bytes, parse_pages
from .common import mu_open, mu_save, page_img, pp_reader, pp_write, stats, table, zip_files


def _pdf_view(rec: dict) -> dict:
    return {"type": "pdf", "fid": rec["fid"]}


# ---------------------------------------------------------------- 11. add / remove / split / merge

def remove_pages(job: Job, f: ShelfFile, p: dict) -> dict:
    r = pp_reader(job, f)
    n = len(r.pages)
    drop = set(parse_pages(p.get("pages"), n, default_all=False))
    keep = [i for i in range(n) if i not in drop]
    if not keep:
        raise UserError("That would remove every page. Leave at least one.")
    from pypdf import PdfWriter

    with job.t.step("pypdf", f"PdfWriter.append(reader, pages={fmt_pages(keep)!r})", "Copy only the pages you're keeping (bookmarks follow)") as s:
        w = PdfWriter()
        w.append(r, pages=keep)
        s["detail"] = f"kept {len(keep)} of {n}"
    out = pp_write(job, w, f"{f.stem}_removed.pdf", f"{f.stem} minus p{fmt_pages(sorted(drop))}.pdf")
    return {"summary": f"Removed page(s) {fmt_pages(sorted(drop))}; {len(keep)} left.", "views": [stats(("Removed", len(drop)), ("Left", len(keep))), _pdf_view(out)]}


def add_pages(job: Job, f: ShelfFile, p: dict) -> dict:
    import pymupdf

    doc = mu_open(job, f)
    n = doc.page_count
    after = int(p.get("after") if p.get("after") not in (None, "") else n)
    if not 0 <= after <= n:
        raise UserError(f"“After page” must be between 0 (at the start) and {n}.")
    mode = p.get("source", "blank")
    if mode == "blank":
        count = max(1, min(50, int(p.get("count") or 1)))
        ref = doc[max(0, after - 1)].rect if n else pymupdf.paper_rect("a4")
        with job.t.step("pymupdf", f"Document.new_page(pno={after}, width={ref.width:.0f}, height={ref.height:.0f}) × {count}",
                        "Insert blank pages sized like their neighbour") as s:
            for k in range(count):
                doc.new_page(after + k, width=ref.width, height=ref.height)
            s["detail"] = f"{count} blank page(s)"
        what = f"{count} blank page(s)"
    else:
        src_f = get_file(p.get("other"))
        src = mu_open(job, src_f, "Open the PDF to take pages from")
        idx = parse_pages(p.get("other_pages"), src.page_count)
        with job.t.step("pymupdf", f"Document.insert_pdf(src, from_page, to_page, start_at={after})",
                        "Copy pages (with their links) from the other PDF into place") as s:
            at = after
            for i in idx:
                doc.insert_pdf(src, from_page=i, to_page=i, start_at=at)
                at += 1
            s["detail"] = f"{len(idx)} page(s) from {src_f.name}"
        src.close()
        what = f"{len(idx)} page(s) from {src_f.name}"
    total = doc.page_count
    out = mu_save(job, doc, f"{f.stem}_added.pdf", f"{f.stem}_added.pdf")
    return {"summary": f"Inserted {what} after page {after}. Now {total} pages.", "views": [stats(("Pages before", n), ("Pages now", total)), _pdf_view(out)]}


def split(job: Job, f: ShelfFile, p: dict) -> dict:
    r = pp_reader(job, f)
    n = len(r.pages)
    mode = p.get("mode", "every")
    groups: list[tuple[str, list[int]]] = []
    if mode == "every":
        k = max(1, int(p.get("every") or 1))
        groups = [(f"pages {a + 1}-{min(a + k, n)}" if k > 1 else f"page {a + 1}", list(range(a, min(a + k, n)))) for a in range(0, n, k)]
    elif mode == "ranges":
        spec = (p.get("ranges") or "").strip()
        if not spec:
            raise UserError("Type the ranges, e.g. 1-3; 4-6; 7-")
        for part in re.split(r"[;|\n]+", spec):
            if part.strip():
                idx = parse_pages(part, n)
                groups.append((f"pages {fmt_pages(idx)}", idx))
    else:  # bookmarks
        import pymupdf

        doc = mu_open(job, f, "Read the top-level bookmarks to cut at")
        top = [(t[1], t[2] - 1) for t in doc.get_toc() if t[0] == 1 and t[2] > 0]
        doc.close()
        job.t.add("pymupdf", "Document.get_toc()", "Use chapter starts as cut points", f"{len(top)} chapters")
        if not top:
            raise UserError("This PDF has no top-level bookmarks to split by.")
        if top[0][1] > 0:
            top.insert(0, ("Front matter", 0))
        for k, (title, start) in enumerate(top):
            end = top[k + 1][1] if k + 1 < len(top) else n
            if end > start:
                groups.append((title, list(range(start, end))))
    from pypdf import PdfWriter

    names = []
    with job.t.step("pypdf", f"PdfWriter().append(reader, pages=[…]) × {len(groups)}", "Write one PDF per part") as s:
        for k, (title, idx) in enumerate(groups, 1):
            w = PdfWriter()
            w.append(r, pages=idx)
            nm = f"parts/{f.stem}_part{k:02d}.pdf"
            with job.path(nm).open("wb") as fh:
                w.write(fh)
            names.append((nm, title, idx))
        s["detail"] = f"{len(groups)} parts"
    for nm, title, idx in names:
        job.output(nm, f"Part {names.index((nm, title, idx)) + 1} — {title}")
    zip_files(job, f"{f.stem}_parts.zip", [nm for nm, _, _ in names], f"All {len(names)} parts (.zip)")
    return {"summary": f"Split {n} pages into {len(names)} PDFs.",
            "views": [stats(("Parts", len(names)), ("Pages", n)), table("Parts", ["Part", "Pages", "Count"], [[f"{k}. {t}", fmt_pages(i), len(i)] for k, (_, t, i) in enumerate(names, 1)])]}


def merge(job: Job, f: ShelfFile | None, p: dict) -> dict:
    fids = [x for x in (p.get("files") or []) if x]
    if len(fids) < 2:
        raise UserError("Pick at least two PDFs to merge.")
    files = [get_file(x) for x in fids]
    from pypdf import PdfWriter

    w = PdfWriter()
    rows = []
    for sf in files:
        r = pp_reader(job, sf, f"Load {sf.name}")
        with job.t.step("pypdf", f"PdfWriter.append(reader, outline_item={sf.stem!r})", "Append every page and add a bookmark at the file's first page") as s:
            start = len(w.pages)
            w.append(r, outline_item=sf.stem if p.get("bookmarks", True) else None)
            s["detail"] = f"pages {start + 1}-{len(w.pages)}"
        rows.append([sf.name, len(r.pages), f"{start + 1}-{len(w.pages)}"])
    out = pp_write(job, w, "merged.pdf", f"Merged ({len(files)} files).pdf")
    return {"summary": f"Merged {len(files)} PDFs into {len(w.pages)} pages.", "views": [table("Order", ["File", "Pages", "Now pages"], rows), _pdf_view(out)]}


# ---------------------------------------------------------------- 12. crop

def _content_box(page):
    import pymupdf

    box = pymupdf.Rect()
    for b in page.get_text("blocks"):
        box |= pymupdf.Rect(b[:4])
    for im in page.get_image_info():
        box |= pymupdf.Rect(im["bbox"])
    for d in page.get_drawings():
        r = d["rect"]
        if r.width < page.rect.width * 0.98 or r.height < page.rect.height * 0.98:  # ignore full-page backgrounds
            box |= r
    return box


def crop(job: Job, f: ShelfFile, p: dict) -> dict:
    mode = p.get("mode", "margins")
    if mode == "auto":
        import pymupdf

        doc = mu_open(job, f)
        idx = parse_pages(p.get("pages"), doc.page_count, unique=True)
        pad = float(p.get("padding") or 12)
        rows = []
        with job.t.step("pymupdf", "Page.get_text('blocks') ∪ get_image_info() ∪ get_drawings() → Page.set_cropbox()",
                        "Find where the content really is and trim the white space around it") as s:
            for i in idx:
                page = doc[i]
                if page.rotation:
                    page.remove_rotation()
                box = _content_box(page)
                if box.is_empty:
                    continue
                box = (box + (-pad, -pad, pad, pad)) & page.mediabox
                before = page.rect
                page.set_cropbox(box)
                rows.append([i + 1, f"{before.width:.0f} × {before.height:.0f}", f"{box.width:.0f} × {box.height:.0f}", f"{100 - 100 * box.get_area() / before.get_area():.0f}%"])
            s["detail"] = f"{len(rows)} pages trimmed"
        out = mu_save(job, doc, f"{f.stem}_cropped.pdf", f"{f.stem}_cropped.pdf")
        return {"summary": f"Auto-cropped {len(rows)} page(s) to their content.", "views": [table("Visible area", ["Page", "Before (pt)", "After (pt)", "Trimmed"], rows), _pdf_view(out)]}

    r = pp_reader(job, f)
    n = len(r.pages)
    idx = parse_pages(p.get("pages"), n, unique=True)
    t, rt, b, lf = (max(0.0, min(45.0, float(p.get(k) or 0))) / 100 for k in ("top", "right", "bottom", "left"))
    if not any((t, rt, b, lf)):
        raise UserError("Set at least one margin above 0%.")
    from pypdf import PdfWriter
    from pypdf.generic import RectangleObject

    w = PdfWriter(clone_from=r)
    rows = []
    with job.t.step("pypdf", "PageObject.cropbox = RectangleObject(...)",
                    "Shrink the visible window (the page content stays inside the file)") as s:
        for i in idx:
            pg = w.pages[i]
            mb = pg.mediabox
            rot = (pg.rotation or 0) % 360
            # margins are given as the page is seen; map them onto the unrotated box
            vt, vr, vb, vl = t, rt, b, lf
            ot, orr, ob, ol = {0: (vt, vr, vb, vl), 90: (vr, vb, vl, vt), 180: (vb, vl, vt, vr), 270: (vl, vt, vr, vb)}[rot]
            W, H = float(mb.width), float(mb.height)
            x0, y0 = float(mb.left) + W * ol, float(mb.bottom) + H * ob
            x1, y1 = float(mb.right) - W * orr, float(mb.top) - H * ot
            pg.cropbox = RectangleObject([x0, y0, x1, y1])
            pg.trimbox = RectangleObject([x0, y0, x1, y1])
            rows.append([i + 1, f"{W:.0f} × {H:.0f}", f"{x1 - x0:.0f} × {y1 - y0:.0f}"])
        s["detail"] = f"{len(idx)} pages · T{t * 100:.0f}% R{rt * 100:.0f}% B{b * 100:.0f}% L{lf * 100:.0f}%"
    out = pp_write(job, w, f"{f.stem}_cropped.pdf", f"{f.stem}_cropped.pdf")
    return {"summary": f"Cropped {len(idx)} page(s).", "views": [table("Visible area", ["Page", "Before (pt)", "After (pt)"], rows), _pdf_view(out)]}


# ---------------------------------------------------------------- 14 / 15 / 16. extract, rotate, organise, combine

def extract_pages(job: Job, f: ShelfFile, p: dict) -> dict:
    r = pp_reader(job, f)
    idx = parse_pages(p.get("pages"), len(r.pages), default_all=False)
    from pypdf import PdfWriter

    with job.t.step("pypdf", f"PdfWriter.append(reader, pages=[{', '.join(str(i + 1) for i in idx[:12])}{'…' if len(idx) > 12 else ''}])",
                    "Copy just the chosen pages, in the order you typed them") as s:
        w = PdfWriter()
        w.append(r, pages=idx, import_outline=False)
        s["detail"] = f"{len(idx)} pages"
    out = pp_write(job, w, f"{f.stem}_p{fmt_pages(idx).replace(', ', '_')}.pdf", f"{f.stem} p{fmt_pages(idx)}.pdf")
    return {"summary": f"Extracted page(s) {fmt_pages(idx)} into a new PDF.", "views": [stats(("Pages taken", len(idx))), _pdf_view(out)]}


def rotate(job: Job, f: ShelfFile, p: dict) -> dict:
    r = pp_reader(job, f)
    idx = parse_pages(p.get("pages"), len(r.pages), unique=True)
    angle = int(p.get("angle") or 90)
    if angle % 90:
        raise UserError("Rotation must be a multiple of 90°.")
    from pypdf import PdfWriter

    w = PdfWriter(clone_from=r)
    with job.t.step("pypdf", f"PageObject.rotate({angle})", "Turn the chosen pages (sets /Rotate, content untouched)") as s:
        for i in idx:
            w.pages[i].rotate(angle)
        s["detail"] = f"pages {fmt_pages(idx)}"
    out = pp_write(job, w, f"{f.stem}_rotated.pdf", f"{f.stem}_rotated.pdf")
    return {"summary": f"Rotated page(s) {fmt_pages(idx)} by {angle}°.", "views": [_pdf_view(out)]}


def organize(job: Job, f: ShelfFile, p: dict) -> dict:
    r = pp_reader(job, f)
    n = len(r.pages)
    plan = p.get("plan") or []
    if not plan:
        raise UserError("Every page was removed — keep at least one.")
    from pypdf import PdfWriter

    w = PdfWriter()
    rotated = 0
    with job.t.step("pypdf", "PdfWriter.add_page(reader.pages[i]).rotate(r)", "Rebuild the document in your new order with per-page turns") as s:
        for item in plan:
            i, rot = int(item["p"]) - 1, int(item.get("r") or 0) % 360
            if not 0 <= i < n:
                raise UserError(f"Page {i + 1} doesn't exist.")
            pg = w.add_page(r.pages[i])
            if rot:
                pg.rotate(rot)
                rotated += 1
        s["detail"] = f"{len(plan)} pages, {rotated} turned, {n - len({int(x['p']) for x in plan})} dropped"
    out = pp_write(job, w, f"{f.stem}_organised.pdf", f"{f.stem}_organised.pdf")
    order = ", ".join(str(x["p"]) for x in plan[:30])
    return {"summary": f"Saved {len(plan)} pages in the new order ({rotated} rotated).",
            "views": [stats(("Pages", len(plan)), ("Rotated", rotated), ("Dropped", n - len({int(x['p']) for x in plan})), ("New order", order + ("…" if len(plan) > 30 else ""))), _pdf_view(out)]}


def combine(job: Job, f: ShelfFile | None, p: dict) -> dict:
    picks = [x for x in (p.get("picks") or []) if x.get("fid")]
    if not picks:
        raise UserError("Add at least one file and its pages.")
    from pypdf import PdfWriter

    w = PdfWriter()
    rows = []
    for pk in picks:
        sf = get_file(pk["fid"])
        r = pp_reader(job, sf, f"Load {sf.name}")
        idx = parse_pages(pk.get("pages"), len(r.pages))
        with job.t.step("pypdf", f"PdfWriter.append(reader, pages=[…{len(idx)}], import_outline=False)", f"Take pages {fmt_pages(idx)} of {sf.name}") as s:
            start = len(w.pages)
            w.append(r, pages=idx, import_outline=False)
            s["detail"] = f"→ pages {start + 1}-{len(w.pages)}"
        rows.append([sf.name, fmt_pages(idx), f"{start + 1}-{len(w.pages)}"])
    out = pp_write(job, w, "combined.pdf", f"Combined ({len(picks)} picks).pdf")
    return {"summary": f"Combined {len(w.pages)} pages from {len({x['fid'] for x in picks})} file(s).", "views": [table("What went in", ["File", "Pages taken", "Now pages"], rows), _pdf_view(out)]}


# ---------------------------------------------------------------- 13. watermark

def _hex_rgb(h: str) -> tuple[float, float, float]:
    h = (h or "#e6007e").lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return tuple(int(h[k:k + 2], 16) / 255 for k in (0, 2, 4))


def watermark(job: Job, f: ShelfFile, p: dict) -> dict:
    kind = p.get("kind", "text")
    opacity = max(0.03, min(1.0, float(p.get("opacity") or 18) / 100))
    under = p.get("layer") == "under"
    layout = p.get("layout", "center")
    if kind == "text":
        text = (p.get("text") or "").strip() or "CONFIDENTIAL"
        size = float(p.get("size") or 60)
        angle = float(p.get("angle") if p.get("angle") not in (None, "") else 45)
        rgb = _hex_rgb(p.get("color"))
        r = pp_reader(job, f)
        idx = parse_pages(p.get("pages"), len(r.pages), unique=True)
        from pypdf import PdfReader, PdfWriter, Transformation
        from reportlab.lib.colors import Color
        from reportlab.pdfgen import canvas

        stamps: dict[tuple[float, float], object] = {}
        w = PdfWriter(clone_from=r)
        with job.t.step("pypdf", "PageObject.transfer_rotation_to_content()", "Make rotated pages upright so the stamp lines up with what you see"):
            for i in idx:
                if w.pages[i].rotation:
                    w.pages[i].transfer_rotation_to_content()
        with job.t.step("reportlab", f"canvas.Canvas → setFillAlpha({opacity:.2f}) → rotate({angle:.0f}) → drawCentredString({text!r})",
                        "Draw the watermark once per page size as its own transparent PDF page") as s:
            for i in idx:
                mb = w.pages[i].mediabox
                key = (round(float(mb.width), 1), round(float(mb.height), 1))
                if key in stamps:
                    continue
                buf = io.BytesIO()
                c = canvas.Canvas(buf, pagesize=key)
                c.setFillColor(Color(*rgb, alpha=opacity))
                c.setFont("Helvetica-Bold", size)
                W, H = key
                spots = [(W / 2, H / 2)]
                if layout == "tile":
                    step_x, step_y = max(size * len(text) * 0.55, 160), max(size * 2.6, 120)
                    spots = [(x, y) for y in frange(-H * 0.2, H * 1.2, step_y) for x in frange(-W * 0.2, W * 1.2, step_x)]
                elif layout == "footer":
                    spots, angle_ = [(W / 2, size * 0.9)], 0
                for x, y in spots:
                    c.saveState()
                    c.translate(x, y)
                    c.rotate(0 if layout == "footer" else angle)
                    c.drawCentredString(0, -size * 0.35, text)
                    c.restoreState()
                c.showPage()
                c.save()
                stamps[key] = PdfReader(io.BytesIO(buf.getvalue())).pages[0]
            s["detail"] = f"{len(stamps)} stamp page(s)"
        with job.t.step("pypdf", f"PageObject.merge_transformed_page(stamp, over={not under})",
                        "Lay the stamp " + ("under" if under else "over") + " each page's content") as s:
            for i in idx:
                pg = w.pages[i]
                mb = pg.mediabox
                stamp = stamps[(round(float(mb.width), 1), round(float(mb.height), 1))]
                pg.merge_transformed_page(stamp, Transformation().translate(float(mb.left), float(mb.bottom)), over=not under)
            s["detail"] = f"{len(idx)} pages"
        out = pp_write(job, w, f"{f.stem}_watermarked.pdf", f"{f.stem}_watermarked.pdf")
        return {"summary": f"Stamped “{text}” on {len(idx)} page(s).", "views": [_pdf_view(out)]}

    # image watermark: Pillow sets the opacity, PyMuPDF places it
    img_f = get_file(p.get("image"), kind="image")
    from PIL import Image

    with job.t.step("pillow", f"Image.open('{img_f.name}').convert('RGBA') → alpha × {opacity:.2f}", "Fade the logo to the chosen opacity") as s:
        im = Image.open(img_f.path).convert("RGBA")
        a = im.getchannel("A").point(lambda v: int(v * opacity))
        im.putalpha(a)
        buf = io.BytesIO()
        im.save(buf, "PNG")
        png = buf.getvalue()
        s["detail"] = f"{im.width}×{im.height}px"
    import pymupdf

    doc = mu_open(job, f)
    idx = parse_pages(p.get("pages"), doc.page_count, unique=True)
    scale = max(5.0, min(100.0, float(p.get("scale") or 40))) / 100
    with job.t.step("pymupdf", f"Page.insert_image(rect, stream=png, overlay={not under})", "Place the faded image on each page") as s:
        for i in idx:
            page = doc[i]
            if page.rotation:
                page.remove_rotation()
            W, H = page.rect.width, page.rect.height
            iw = W * scale
            ih = iw * im.height / im.width
            spots = []
            if layout == "tile":
                for y in frange(20, H, ih + 40):
                    for x in frange(20, W, iw + 40):
                        spots.append(pymupdf.Rect(x, y, x + iw, y + ih))
            elif layout == "footer":
                spots = [pymupdf.Rect(W - iw - 24, H - ih - 24, W - 24, H - 24)]
            else:
                spots = [pymupdf.Rect((W - iw) / 2, (H - ih) / 2, (W + iw) / 2, (H + ih) / 2)]
            for rect in spots:
                page.insert_image(rect, stream=png, overlay=not under, keep_proportion=True)
        s["detail"] = f"{len(idx)} pages"
    out = mu_save(job, doc, f"{f.stem}_watermarked.pdf", f"{f.stem}_watermarked.pdf")
    return {"summary": f"Placed {img_f.name} on {len(idx)} page(s).", "views": [_pdf_view(out)]}


def frange(a: float, b: float, step: float):
    x = a
    while x < b:
        yield x
        x += step


# ---------------------------------------------------------------- extras

def page_numbers(job: Job, f: ShelfFile, p: dict) -> dict:
    import pymupdf

    doc = mu_open(job, f)
    idx = parse_pages(p.get("pages"), doc.page_count, unique=True)
    fmt = p.get("format") or "Page {n} of {total}"
    pos = p.get("position", "bottom-center")
    start = int(p.get("start") or 1)
    size = float(p.get("size") or 10)
    header = (p.get("header") or "").strip()
    rgb = _hex_rgb(p.get("color") or "#14161f")
    total = len(idx) + start - 1
    with job.t.step("pymupdf", "Page.insert_text(point, text, fontname='helv') per page", "Write the number (and header) as real text") as s:
        for k, i in enumerate(idx):
            page = doc[i]
            if page.rotation:
                page.remove_rotation()
            W, H = page.rect.width, page.rect.height
            label = fmt.replace("{n}", str(start + k)).replace("{total}", str(total))
            tw = pymupdf.get_text_length(label, fontname="helv", fontsize=size)
            vert, horiz = pos.split("-")
            y = H - 24 if vert == "bottom" else 24 + size
            x = {"left": 36, "center": (W - tw) / 2, "right": W - 36 - tw}[horiz]
            page.insert_text((x, y), label, fontname="helv", fontsize=size, color=rgb)
            if header:
                hw = pymupdf.get_text_length(header, fontname="helv", fontsize=size)
                hy = 24 + size if vert == "bottom" else H - 24
                page.insert_text(((W - hw) / 2, hy), header, fontname="helv", fontsize=size, color=rgb)
        s["detail"] = f"{len(idx)} pages numbered {start}-{total}"
    out = mu_save(job, doc, f"{f.stem}_numbered.pdf", f"{f.stem}_numbered.pdf")
    return {"summary": f"Numbered {len(idx)} page(s) at the {pos.replace('-', ' ')}.", "views": [_pdf_view(out)]}


PRESETS = {
    "emails": r"[\w.+-]+@[\w-]+\.[\w.-]*\w",
    "phones": r"(?:\+?\d{1,3}[\s-]?)?(?:\(?\d{2,5}\)?[\s-]?)?\d{3,5}[\s-]?\d{4,5}",
    "money": r"(?:₹|Rs\.?|INR|\$|€|£)\s?\d[\d,]*(?:\.\d{2})?",
}


def redact(job: Job, f: ShelfFile, p: dict) -> dict:
    terms = [t.strip() for t in re.split(r"[\n,]+", p.get("terms") or "") if t.strip()]
    presets = [k for k in PRESETS if p.get(k)]
    if not terms and not presets:
        raise UserError("Type words to black out, or tick a pattern such as e-mails.")
    doc = mu_open(job, f)
    found = []
    with job.t.step("stdlib", "re.finditer(pattern, page text)", "Expand the ticked patterns into the exact strings on each page") as s:
        per_page = {}
        for page in doc:
            text = page.get_text("text")
            hits = set(terms)
            for k in presets:
                hits |= {m.group(0).strip() for m in re.finditer(PRESETS[k], text) if len(m.group(0).strip()) >= 5}
            per_page[page.number] = hits
        s["detail"] = f"{sum(len(v) for v in per_page.values())} candidate strings"
    with job.t.step("pymupdf", "Page.search_for() → add_redact_annot(fill=black) → apply_redactions()",
                    "Mark each match, then permanently remove the text and paint the box") as s:
        n = 0
        for page in doc:
            any_hit = False
            for term in per_page[page.number]:
                for r in page.search_for(term):
                    page.add_redact_annot(r, fill=(0, 0, 0))
                    found.append([page.number + 1, term])
                    any_hit = True
                    n += 1
            if any_hit:
                page.apply_redactions(images=0)
        s["detail"] = f"{n} areas blacked out"
    with job.t.step("pymupdf", 'Page.get_text("text") after redaction', "Prove the words are really gone, not just covered") as s:
        leftover = [t for page in doc for t in per_page[page.number] if t.lower() in page.get_text("text").lower()]
        s["detail"] = "0 left" if not leftover else f"{len(leftover)} still present"
    out = mu_save(job, doc, f"{f.stem}_redacted.pdf", f"{f.stem}_redacted.pdf")
    return {"summary": f"Blacked out {len(found)} area(s); text removed from the file, not just hidden.",
            "views": [stats(("Areas redacted", len(found)), ("Still extractable", len(leftover))), table("Redacted", ["Page", "Text"], found[:300]), _pdf_view(out)]}


def compare(job: Job, f: ShelfFile, p: dict) -> dict:
    import difflib

    other = get_file(p.get("other"))
    a = mu_open(job, f, f"Open {f.name}")
    b = mu_open(job, other, f"Open {other.name}")
    n = max(a.page_count, b.page_count)
    rows, changed = [], []
    diff_lines = []
    with job.t.step("pymupdf", 'Page.get_text("text") on both files', "Read both versions page by page") as s:
        ta = [a[i].get_text("text") if i < a.page_count else "" for i in range(n)]
        tb = [b[i].get_text("text") if i < b.page_count else "" for i in range(n)]
        s["detail"] = f"{n} page pairs"
    with job.t.step("stdlib", "difflib.SequenceMatcher / unified_diff per page", "Score each page pair and list changed lines") as s:
        for i in range(n):
            ratio = difflib.SequenceMatcher(None, ta[i], tb[i], autojunk=False).ratio()
            if ta[i] != tb[i]:
                changed.append(i)
                for ln in difflib.unified_diff(ta[i].splitlines(), tb[i].splitlines(), lineterm="", n=1):
                    if ln.startswith(("---", "+++")):
                        continue
                    diff_lines.append({"page": i + 1, "kind": "add" if ln.startswith("+") else "del" if ln.startswith("-") else "hunk" if ln.startswith("@@") else "same", "text": ln[1:] if ln[:1] in "+- " else ln})
            rows.append([i + 1, f"{ratio * 100:.1f}%", "Same" if ta[i] == tb[i] else "Changed"])
        s["detail"] = f"{len(changed)} page(s) differ in text"
    gallery = []
    import cv2
    import numpy as np

    with job.t.step("opencv", "cv2.absdiff → threshold → dilate → findContours → rectangle",
                    "Spot visual changes pixel-by-pixel and box them in magenta") as s:
        boxes_total = 0
        for i in range(min(n, 30)):
            if i >= a.page_count or i >= b.page_count or len(gallery) >= 6:
                continue
            pa = a[i].get_pixmap(dpi=80)
            pb = b[i].get_pixmap(dpi=80)
            ia = np.frombuffer(pa.samples, np.uint8).reshape(pa.h, pa.w, pa.n)[:, :, :3]
            ib = np.frombuffer(pb.samples, np.uint8).reshape(pb.h, pb.w, pb.n)[:, :, :3]
            if ia.shape != ib.shape:
                ib = cv2.resize(ib, (ia.shape[1], ia.shape[0]))
            diff = cv2.cvtColor(cv2.absdiff(ia, ib), cv2.COLOR_RGB2GRAY)
            _, th = cv2.threshold(diff, 30, 255, cv2.THRESH_BINARY)
            th = cv2.dilate(th, np.ones((7, 7), np.uint8), iterations=2)
            cnts, _ = cv2.findContours(th, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            cnts = [c for c in cnts if cv2.contourArea(c) > 30]
            if not cnts:
                continue
            vis = cv2.cvtColor(ib.copy(), cv2.COLOR_RGB2BGR)
            for c in cnts:
                x, y, w_, h_ = cv2.boundingRect(c)
                cv2.rectangle(vis, (x - 2, y - 2), (x + w_ + 2, y + h_ + 2), (126, 0, 230), 2)
            boxes_total += len(cnts)
            nm = f"diff/page{i + 1}.png"
            cv2.imwrite(str(job.path(nm)), vis)
            gallery.append({"src": job.url(nm), "href": job.url(nm), "caption": f"Page {i + 1} · {len(cnts)} changed area(s)"})
        s["detail"] = f"{boxes_total} changed areas on {len(gallery)} page(s)"
    a.close()
    b.close()
    views = [stats(("Pages compared", n), ("Text differs on", len(changed)), ("Visually differs on", len(gallery)))]
    if gallery:
        views.append({"type": "gallery", "title": f"Changes marked on {other.name}", "items": gallery})
    if diff_lines:
        views.append({"type": "diff", "title": "Changed lines", "lines": diff_lines[:600]})
    views.append(table("Similarity per page", ["Page", "Text similarity", "Status"], rows))
    return {"summary": "The two files are identical in text." if not changed else f"{len(changed)} page(s) changed in text, {len(gallery)} visually.", "views": views}


def images_to_pdf(job: Job, f: ShelfFile | None, p: dict) -> dict:
    fids = [x for x in (p.get("images") or []) if x]
    if not fids:
        raise UserError("Pick at least one image from the shelf.")
    files = [get_file(x, kind="image") for x in fids]
    from PIL import Image, ImageOps

    fit = p.get("page", "a4")
    pages = []
    with job.t.step("pillow", "Image.open → exif_transpose → convert('RGB') → save(PDF, save_all=True)",
                    "Turn each picture into a page" + (" centred on A4" if fit == "a4" else " the size of the picture")) as s:
        for sf in files:
            im = ImageOps.exif_transpose(Image.open(sf.path)).convert("RGB")
            if fit == "a4":
                W, H = 1240, 1754  # A4 at 150 dpi
                if im.width > im.height:
                    W, H = H, W
                canvas_ = Image.new("RGB", (W, H), "white")
                im.thumbnail((W - 120, H - 120))
                canvas_.paste(im, ((W - im.width) // 2, (H - im.height) // 2))
                im = canvas_
            pages.append(im)
        out_p = job.path("images.pdf")
        pages[0].save(out_p, "PDF", save_all=True, append_images=pages[1:], resolution=150)
        s["detail"] = f"{len(pages)} pages"
    out = job.output("images.pdf", f"Images ({len(pages)}).pdf", shelve=True)
    return {"summary": f"Made a {len(pages)}-page PDF from your images.", "views": [_pdf_view(out)]}
