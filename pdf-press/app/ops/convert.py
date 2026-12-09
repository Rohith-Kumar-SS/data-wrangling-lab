"""17. PDF → TXT, DOCX, XLSX, CSV, HTML, Markdown, PNG/JPG/WEBP/TIFF, SVG."""
from __future__ import annotations

import html
import json

from ..core import Job, ShelfFile, UserError, fmt_pages, human_bytes, parse_pages
from .common import df_view, find_tables, mu_open, rows_to_df, stats, write_excel, zip_files

IMAGE_FORMATS = {"png", "jpg", "webp", "tiff"}


def convert(job: Job, f: ShelfFile, p: dict) -> dict:
    fmt = (p.get("format") or "txt").lower()
    doc = mu_open(job, f)
    idx = parse_pages(p.get("pages"), doc.page_count, unique=True)
    fn = {"txt": _txt, "docx": _docx, "xlsx": _xlsx, "csv": _csv, "html": _html, "md": _md, "svg": _svg}.get(fmt)
    if fmt in IMAGE_FORMATS:
        return _images(job, f, doc, idx, fmt, int(p.get("dpi") or 150))
    if not fn:
        raise UserError(f"Unknown format “{fmt}”.")
    return fn(job, f, doc, idx)


def _txt(job, f, doc, idx):
    with job.t.step("pymupdf", 'Page.get_text("text", sort=True)', "Pull plain text in reading order") as s:
        parts = [f"──── Page {i + 1} ────\n{doc[i].get_text('text', sort=True).strip()}" for i in idx]
        body = "\n\n".join(parts)
        s["detail"] = f"{len(body):,} characters"
    doc.close()
    job.path(f"{f.stem}.txt").write_text(body, encoding="utf-8")
    out = job.output(f"{f.stem}.txt", f"{f.stem}.txt")
    return {"summary": f"Plain text, {len(body):,} characters.", "views": [stats(("Size", human_bytes(out["bytes"])), ("Pages", len(idx))),
                                                                            {"type": "text", "title": "Preview", "pages": [{"label": "TXT", "text": body[:20000]}]}]}


def _docx(job, f, doc, idx):
    doc.close()
    from pdf2docx import Converter

    out_name = f"{f.stem}.docx"
    with job.t.step("pdf2docx", f"Converter(pdf).convert(docx, pages=[{fmt_pages(idx)}])",
                    "Rebuild paragraphs, tables, images and columns as a Word document") as s:
        cv = Converter(str(f.path))
        try:
            cv.convert(str(job.path(out_name)), pages=idx)
        finally:
            cv.close()
        s["detail"] = human_bytes(job.path(out_name).stat().st_size)
    with job.t.step("python-docx", "docx.Document(out).paragraphs / tables / inline_shapes", "Open the Word file back up and count what's inside") as s:
        import docx

        d = docx.Document(str(job.path(out_name)))
        paras = [x.text for x in d.paragraphs if x.text.strip()]
        s["detail"] = f"{len(paras)} paragraphs, {len(d.tables)} tables, {len(d.inline_shapes)} images"
    job.output(out_name, out_name)
    return {"summary": f"Word document with {len(paras)} paragraphs and {len(d.tables)} tables.",
            "views": [stats(("Paragraphs", len(paras)), ("Tables", len(d.tables)), ("Images", len(d.inline_shapes)), ("Size", human_bytes(job.path(out_name).stat().st_size))),
                      {"type": "text", "title": "First paragraphs in the .docx", "pages": [{"label": "DOCX", "text": "\n\n".join(paras[:40])}]}]}


def _lines_df(job, doc, idx):
    import pandas as pd

    rows = []
    with job.t.step("pymupdf", 'Page.get_text("dict") → lines with bbox', "Every text line with its position, for a sheet") as s:
        for i in idx:
            for b in doc[i].get_text("dict")["blocks"]:
                for ln in b.get("lines", []):
                    t = "".join(sp["text"] for sp in ln["spans"]).strip()
                    if t:
                        x0, y0, x1, y1 = ln["bbox"]
                        rows.append({"page": i + 1, "text": t, "x0": round(x0, 1), "top": round(y0, 1), "size": round(ln["spans"][0]["size"], 1)})
        s["detail"] = f"{len(rows)} lines"
    return pd.DataFrame(rows)


def _xlsx(job, f, doc, idx):
    lines = _lines_df(job, doc, idx)
    doc.close()
    found = find_tables(job, f, idx, "pdfplumber")
    sheets = []
    for t in found:
        t["df"] = rows_to_df(t["rows"])
        sheets.append((f"Page {t['page']} table {t['n']}", t["df"], f"Page {t['page']}, table {t['n']}"))
    job.t.add("pandas", f"rows_to_df() × {len(found)}", "Turn each table into a DataFrame with typed columns")
    sheets.append(("Text lines", lines, "Every text line with its position"))
    out = write_excel(job, f"{f.stem}.xlsx", sheets, f"{f.stem}.xlsx")
    views = [stats(("Tables → sheets", len(found)), ("Text lines", len(lines)), ("Size", human_bytes(out["bytes"])))]
    views += [df_view(f"Page {t['page']} · table {t['n']}", t["df"], 60) for t in found[:6]]
    return {"summary": f"Excel workbook: {len(found)} table sheet(s) + a text sheet.", "views": views}


def _csv(job, f, doc, idx):
    lines = _lines_df(job, doc, idx)
    doc.close()
    found = find_tables(job, f, idx, "pdfplumber")
    members = []
    with job.t.step("pandas", "DataFrame.to_csv(encoding='utf-8-sig')", "One CSV per table, plus the text lines") as s:
        for t in found:
            t["df"] = rows_to_df(t["rows"])
            nm = f"csv/page{t['page']}_table{t['n']}.csv"
            t["df"].to_csv(job.path(nm), index=False, encoding="utf-8-sig")
            members.append(nm)
        nm = "csv/text_lines.csv"
        lines.to_csv(job.path(nm), index=False, encoding="utf-8-sig")
        members.append(nm)
        s["detail"] = f"{len(members)} files"
    for m in members:
        job.output(m, m.split("/")[-1])
    zip_files(job, f"{f.stem}_csv.zip", members, "All CSVs (.zip)")
    views = [stats(("Table CSVs", len(found)), ("Text-line rows", len(lines)))]
    views += [df_view(f"page{t['page']}_table{t['n']}.csv", t["df"], 40) for t in found[:4]]
    return {"summary": f"{len(members)} CSV file(s).", "views": views}


def _html(job, f, doc, idx):
    with job.t.step("pymupdf", 'Page.get_text("html")', "Each page as positioned HTML with fonts and images inlined") as s:
        pages = [doc[i].get_text("html") for i in idx]
        s["detail"] = f"{sum(len(x) for x in pages) // 1024} KB of markup"
    doc.close()
    title = html.escape(f.stem)
    body = "\n".join(f'<section class="pg" aria-label="Page {i + 1}"><span class="no">Page {i + 1}</span>{pg}</section>' for i, pg in zip(idx, pages))
    page = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title><style>body{{background:#eef1f7;margin:0;padding:32px 12px;font-family:system-ui}}
.pg{{position:relative;margin:0 auto 28px;width:fit-content;box-shadow:0 6px 24px rgba(20,22,31,.12);background:#fff}}
.pg>div{{margin:0 auto}}.no{{position:absolute;top:-20px;left:0;font:600 11px system-ui;color:#6a7086;letter-spacing:.06em;text-transform:uppercase}}</style></head>
<body>{body}</body></html>"""
    job.path(f"{f.stem}.html").write_text(page, encoding="utf-8")
    out = job.output(f"{f.stem}.html", f"{f.stem}.html")
    return {"summary": f"HTML version of {len(idx)} page(s), {human_bytes(out['bytes'])}.",
            "views": [stats(("Pages", len(idx)), ("Size", human_bytes(out["bytes"]))), {"type": "frame", "title": "Live preview", "src": out["url"]}]}


def _md(job, f, doc, idx):
    doc.close()
    import pymupdf4llm

    with job.t.step("pymupdf4llm", f"to_markdown(pdf, pages=[{fmt_pages(idx)}])", "Keep headings, lists, bold and tables as Markdown") as s:
        md = pymupdf4llm.to_markdown(str(f.path), pages=idx, show_progress=False)
        s["detail"] = f"{len(md):,} characters"
    job.path(f"{f.stem}.md").write_text(md, encoding="utf-8")
    job.output(f"{f.stem}.md", f"{f.stem}.md")
    return {"summary": f"Markdown, {len(md):,} characters.", "views": [{"type": "text", "title": "Markdown", "pages": [{"label": "MD", "text": md[:30000]}]}]}


def _svg(job, f, doc, idx):
    names = []
    with job.t.step("pymupdf", "Page.get_svg_image(text_as_path=False)", "Each page as a scalable vector file") as s:
        for i in idx:
            nm = f"svg/page_{i + 1:03d}.svg"
            job.path(nm).write_text(doc[i].get_svg_image(text_as_path=False), encoding="utf-8")
            names.append(nm)
        s["detail"] = f"{len(names)} files"
    doc.close()
    for nm in names:
        job.output(nm, nm.split("/")[-1], hidden=len(names) > 1)
    if len(names) > 1:
        zip_files(job, f"{f.stem}_svg.zip", names, f"{len(names)} SVGs (.zip)")
    return {"summary": f"{len(names)} SVG page(s).", "views": [{"type": "gallery", "title": "SVG pages", "items": [{"src": job.url(n), "href": job.url(n), "caption": n.split('/')[-1]} for n in names[:12]]}]}


def _images(job, f, doc, idx, fmt, dpi):
    from PIL import Image

    dpi = max(36, min(600, dpi))
    frames, names = [], []
    with job.t.step("pymupdf", f"Page.get_pixmap(dpi={dpi})", "Rasterise each page") as s:
        for i in idx:
            pix = doc[i].get_pixmap(dpi=dpi, alpha=False)
            frames.append((i, Image.frombytes("RGB", (pix.width, pix.height), pix.samples)))
        s["detail"] = f"{frames[0][1].width}×{frames[0][1].height}px per page" if frames else ""
    doc.close()
    ext = {"jpg": "jpg", "png": "png", "webp": "webp", "tiff": "tiff"}[fmt]
    with job.t.step("pillow", {"png": "Image.save(PNG, optimize=True)", "jpg": "Image.save(JPEG, quality=90)",
                               "webp": "Image.save(WEBP, quality=88)", "tiff": "Image.save(TIFF, save_all=True, compression='tiff_lzw')"}[fmt],
                    "Encode the pixels in the chosen format") as s:
        if fmt == "tiff":
            nm = f"{f.stem}.tiff"
            frames[0][1].save(job.path(nm), "TIFF", save_all=True, append_images=[im for _, im in frames[1:]], compression="tiff_lzw", dpi=(dpi, dpi))
            names.append(nm)
            previews = []
            for i, im in frames[:12]:
                pv = f"preview/page_{i + 1:03d}.png"
                th = im.copy()
                th.thumbnail((700, 700))
                th.save(job.path(pv))
                previews.append((i, pv))
        else:
            previews = []
            for i, im in frames:
                nm = f"pages/page_{i + 1:03d}.{ext}"
                kw = {"png": {"optimize": True}, "jpg": {"quality": 90}, "webp": {"quality": 88}}[fmt]
                im.save(job.path(nm), {"jpg": "JPEG", "png": "PNG", "webp": "WEBP"}[fmt], dpi=(dpi, dpi), **kw)
                names.append(nm)
                previews.append((i, nm))
        s["detail"] = human_bytes(sum(job.path(n).stat().st_size for n in names))
    if fmt == "tiff":
        job.output(names[0], f"{f.stem}.tiff (multi-page)")
    else:
        for nm in names:
            job.output(nm, nm.split("/")[-1], hidden=len(names) > 1)
        if len(names) > 1:
            zip_files(job, f"{f.stem}_{ext}.zip", names, f"{len(names)} {ext.upper()} files (.zip)")
    gallery = [{"src": job.url(pv), "href": job.url(pv), "caption": f"Page {i + 1}"} for i, pv in previews[:12]]
    return {"summary": f"{len(idx)} page(s) as {ext.upper()} at {dpi} dpi.",
            "views": [stats(("Images", len(idx)), ("DPI", dpi), ("Total size", human_bytes(sum(job.path(n).stat().st_size for n in names)))),
                      {"type": "gallery", "title": "Pages", "items": gallery}]}
