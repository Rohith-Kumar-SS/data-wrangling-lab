"""Helpers shared by the tools: opening files with a trace step, page image URLs, tables -> Excel."""
from __future__ import annotations

import re
import zipfile
from pathlib import Path

from ..core import Job, ShelfFile, UserError


def mu_open(job: Job, f: ShelfFile, why: str = "Open the PDF and parse its page tree"):
    import pymupdf

    with job.t.step("pymupdf", f"pymupdf.open('{f.name}')", why) as s:
        doc = pymupdf.open(f.path)
        if doc.needs_pass:
            doc.close()
            raise UserError(f"“{f.name}” is password-protected. Run Unlock PDF on it first.")
        s["detail"] = f"{doc.page_count} page{'s' if doc.page_count != 1 else ''}"
    return doc


def pp_reader(job: Job, f: ShelfFile, why: str = "Load the PDF's object tree"):
    from pypdf import PdfReader

    with job.t.step("pypdf", f"PdfReader('{f.name}')", why) as s:
        r = PdfReader(f.path)
        if r.is_encrypted and not r.decrypt(""):
            raise UserError(f"“{f.name}” is password-protected. Run Unlock PDF on it first.")
        s["detail"] = f"{len(r.pages)} pages"
    return r


def page_img(fid: str, pno: int, w: int = 900) -> str:
    return f"/api/files/{fid}/page/{pno + 1}.png?w={w}"


def mu_save(job: Job, doc, name: str, label: str, why: str = "Save the edited PDF", shelve: bool = True):
    with job.t.step("pymupdf", "Document.save(garbage=3, deflate=True)", why) as s:
        doc.save(job.path(name), garbage=3, deflate=True)
        s["detail"] = f"{doc.page_count} pages"
    doc.close()
    return job.output(name, label, shelve=shelve)


def pp_write(job: Job, writer, name: str, label: str, why: str = "Write the new PDF", shelve: bool = True):
    with job.t.step("pypdf", "PdfWriter.write()", why) as s:
        with job.path(name).open("wb") as fh:
            writer.write(fh)
        s["detail"] = f"{len(writer.pages)} pages"
    return job.output(name, label, shelve=shelve)


def zip_files(job: Job, name: str, members: list[str], label: str | None = None) -> dict:
    with job.t.step("stdlib", f"zipfile.ZipFile('{name}')", "Bundle the files into one download") as s:
        with zipfile.ZipFile(job.path(name), "w", zipfile.ZIP_DEFLATED) as z:
            for m in members:
                z.write(job.path(m), arcname=Path(m).name)
        s["detail"] = f"{len(members)} files"
    return job.output(name, label or name)


def stats(*pairs) -> dict:
    return {"type": "stats", "items": [{"label": a, "value": b} for a, b in pairs]}


def kv(title: str, d: dict) -> dict:
    return {"type": "kv", "title": title, "items": [[k, "" if v is None else v] for k, v in d.items()]}


def table(title: str, columns: list[str], rows: list[list], note: str = "") -> dict:
    return {"type": "table", "title": title, "columns": columns, "rows": rows, "note": note}


def hexcolor(c) -> str | None:
    if c is None:
        return None
    if isinstance(c, int):
        return f"#{c:06x}"
    if isinstance(c, (list, tuple)) and len(c) >= 3:
        return "#" + "".join(f"{max(0, min(255, round(v * 255))):02x}" for v in c[:3])
    if isinstance(c, (list, tuple)) and len(c) == 1:
        g = max(0, min(255, round(c[0] * 255)))
        return f"#{g:02x}{g:02x}{g:02x}"
    return None


# ---------------------------------------------------------------- tables

_CURRENCY = re.compile(r"^\s*(?:[₹$€£]|rs\.?|inr|usd)\s*", re.I)


def rows_to_df(rows: list[list]):
    """Raw cell grid -> tidy DataFrame (header detection, empty rows/cols dropped, numbers parsed)."""
    import pandas as pd

    grid = [["" if c is None else re.sub(r"\s+", " ", str(c)).strip() for c in r] for r in rows if r]
    grid = [r for r in grid if any(r)]
    if not grid:
        return pd.DataFrame()
    width = max(len(r) for r in grid)
    grid = [r + [""] * (width - len(r)) for r in grid]
    head = grid[0]
    if len(grid) > 1 and all(head) and len(set(head)) == len(head):
        df = pd.DataFrame(grid[1:], columns=head)
    else:
        df = pd.DataFrame(grid, columns=[f"Column {i + 1}" for i in range(width)])
    df = df.loc[:, [(df[c].astype(str) != "").any() for c in df.columns]]
    for c in df.columns:
        col = df[c].astype(str)
        filled = col != ""
        if not filled.any():
            continue
        cleaned = col.str.replace(",", "", regex=False).str.replace(_CURRENCY, "", regex=True).str.replace("%", "", regex=False)
        num = pd.to_numeric(cleaned.where(filled), errors="coerce")
        if num[filled].notna().all():
            df[c] = num
    return df.reset_index(drop=True)


def find_tables(job: Job, f: ShelfFile, idx: list[int], engine: str = "pdfplumber") -> list[dict]:
    found: list[dict] = []
    if engine in ("pdfplumber", "both"):
        import pdfplumber

        with job.t.step("pdfplumber", "Page.find_tables() → Table.extract()",
                        "Detect tables from ruling lines and character alignment") as s:
            with pdfplumber.open(f.path) as pdf:
                for i in idx:
                    for k, tb in enumerate(pdf.pages[i].find_tables(), 1):
                        rows = tb.extract()
                        if rows and max(len(r) for r in rows) < 2:
                            # only horizontal rules: let text alignment define the columns
                            try:
                                alt = pdf.pages[i].crop(tb.bbox).extract_table({"vertical_strategy": "text", "horizontal_strategy": "text"})
                                alt = [r for r in (alt or []) if any((c or "").strip() for c in r)]
                                if alt and max(len(r) for r in alt) >= 2:
                                    rows = alt
                            except Exception:
                                pass
                        if rows and (len(rows) >= 2 and max(len(r) for r in rows) >= 2):
                            found.append({"page": i + 1, "n": k, "engine": "pdfplumber", "rows": rows,
                                          "bbox": [round(v, 1) for v in tb.bbox]})
            s["detail"] = f"{sum(1 for t in found if t['engine'] == 'pdfplumber')} tables"
    if engine in ("pymupdf", "both"):
        import pymupdf

        with job.t.step("pymupdf", "Page.find_tables() → Table.extract()",
                        "Second opinion: MuPDF's own table finder") as s:
            doc = pymupdf.open(f.path)
            n0 = len(found)
            for i in idx:
                tabs = doc[i].find_tables()
                for k, tb in enumerate(tabs.tables, 1):
                    rows = tb.extract()
                    if rows and (len(rows) >= 2 and max(len(r) for r in rows) >= 2):
                        found.append({"page": i + 1, "n": k, "engine": "pymupdf", "rows": rows,
                                      "bbox": [round(v, 1) for v in tb.bbox]})
            doc.close()
            s["detail"] = f"{len(found) - n0} tables"
    return found


def sheet_name(title: str, used: set) -> str:
    base = re.sub(r"[\[\]:*?/\\]", "-", title)[:28] or "Sheet"
    name, k = base, 2
    while name.lower() in used:
        name = f"{base[:25]}~{k}"
        k += 1
    used.add(name.lower())
    return name


def write_excel(job: Job, name: str, sheets: list[tuple[str, "object", str]], label: str | None = None,
                index_sheet: bool = True) -> dict:
    """sheets = [(title, DataFrame, caption)] -> styled .xlsx (pandas writes, openpyxl styles)."""
    import pandas as pd
    from openpyxl import load_workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    path = job.path(name)
    used: set = set()
    with job.t.step("pandas", "DataFrame.to_excel(ExcelWriter(engine='openpyxl'))",
                    "Write every table to its own worksheet") as s:
        with pd.ExcelWriter(path, engine="openpyxl") as xw:
            if index_sheet and len(sheets) > 1:
                idx_df = pd.DataFrame([{"Sheet": "", "Source": cap, "Rows": len(df), "Columns": len(df.columns)}
                                       for _, df, cap in sheets])
                idx_df.to_excel(xw, sheet_name=sheet_name("Index", used), index=False)
            names = []
            for title, df, cap in sheets:
                sn = sheet_name(title, used)
                names.append(sn)
                (df if len(df.columns) else pd.DataFrame({"(empty)": []})).to_excel(xw, sheet_name=sn, index=False)
        s["detail"] = f"{len(sheets)} sheet{'s' if len(sheets) != 1 else ''}"
    with job.t.step("openpyxl", "load_workbook() → fills, borders, widths, freeze_panes, auto_filter",
                    "Style the workbook so it reads like a report") as s:
        wb = load_workbook(path)
        head_fill = PatternFill("solid", fgColor="0A9BD8")
        zebra = PatternFill("solid", fgColor="EEF7FC")
        thin = Side(style="thin", color="D5DCE8")
        for ws in wb.worksheets:
            if ws.title == "Index" and index_sheet and len(sheets) > 1:
                for r, sn in enumerate(names, start=2):
                    c = ws.cell(row=r, column=1, value=sn)
                    c.hyperlink = f"#'{sn}'!A1"
                    c.font = Font(color="0A6FB0", underline="single")
            if ws.max_row < 1:
                continue
            for c in ws[1]:
                c.font = Font(bold=True, color="FFFFFF")
                c.fill = head_fill
                c.alignment = Alignment(vertical="center", wrap_text=True)
            for r in range(2, ws.max_row + 1):
                for c in ws[r]:
                    c.border = Border(bottom=thin)
                    if r % 2 == 0:
                        c.fill = zebra
            for col in range(1, ws.max_column + 1):
                letter = get_column_letter(col)
                width = max((len(str(c.value)) for c in ws[letter] if c.value is not None), default=8)
                ws.column_dimensions[letter].width = min(max(10, width + 2), 60)
            ws.freeze_panes = "A2"
            if ws.max_row > 1 and ws.max_column >= 1:
                ws.auto_filter.ref = ws.dimensions
        wb.save(path)
        s["detail"] = f"{len(wb.worksheets)} sheets styled"
    return job.output(name, label or name)


def df_view(title: str, df, limit: int = 200) -> dict:
    cols = [str(c) for c in df.columns]
    rows = df.head(limit).astype(object).where(df.head(limit).notna(), "").values.tolist()
    note = f"Showing {limit} of {len(df)} rows" if len(df) > limit else ""
    return table(title, cols, rows, note)
