"""Making new PDFs: invoices (ReportLab or fpdf2) and a document report (fpdf2)."""
from __future__ import annotations

import re
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

from ..core import Job, ShelfFile, UserError, human_bytes
from .common import mu_open, stats, table

WINFONTS = Path(r"C:\Windows\Fonts")
INK = (20, 22, 31)
CYAN = (0, 166, 230)
MAGENTA = (230, 0, 126)
YELLOW = (255, 212, 0)


def _items(p: dict) -> list[dict]:
    items = []
    for it in p.get("items") or []:
        desc = str(it.get("desc") or "").strip()
        if not desc:
            continue
        try:
            qty = float(it.get("qty") or 0)
            price = float(str(it.get("price") or 0).replace(",", ""))
        except ValueError as e:
            raise UserError(f"“{desc}”: quantity and price must be numbers.") from e
        items.append({"desc": desc, "qty": qty, "price": price, "amount": round(qty * price, 2)})
    if not items:
        raise UserError("Add at least one line item with a description.")
    return items


def _money(sym: str, v: float) -> str:
    return f"{sym}{v:,.2f}"


def _qty(q: float) -> str:
    return f"{q:g}"


def invoice(job: Job, f: ShelfFile | None, p: dict) -> dict:
    items = _items(p)
    sym = p.get("currency") or "₹"
    tax_rate = float(p.get("tax") or 0)
    discount = float(p.get("discount") or 0)
    sub = round(sum(i["amount"] for i in items), 2)
    tax = round((sub - discount) * tax_rate / 100, 2)
    total = round(sub - discount + tax, 2)
    inv = {
        "number": p.get("number") or f"INV-{date.today():%Y%m}-001",
        "date": p.get("date") or f"{date.today():%d %b %Y}",
        "due": p.get("due") or f"{date.today() + timedelta(days=15):%d %b %Y}",
        "seller": (p.get("seller") or "Your Company").strip(),
        "seller_addr": (p.get("seller_addr") or "").strip(),
        "buyer": (p.get("buyer") or "Client").strip(),
        "buyer_addr": (p.get("buyer_addr") or "").strip(),
        "notes": (p.get("notes") or "").strip(),
        "sym": sym, "tax_rate": tax_rate, "sub": sub, "discount": discount, "tax": tax, "total": total,
    }
    engine = p.get("engine", "reportlab")
    name = f"{re.sub(r'[^A-Za-z0-9_-]+', '_', inv['number'])}.pdf"
    if engine == "fpdf2":
        _invoice_fpdf(job, inv, items, name)
    else:
        _invoice_reportlab(job, inv, items, name)
    out = job.output(name, name, shelve=True)
    return {"summary": f"Invoice {inv['number']} for {_money(sym, total)} made with {engine}.",
            "views": [stats(("Subtotal", _money(sym, sub)), ("Discount", _money(sym, discount)), (f"Tax {tax_rate:g}%", _money(sym, tax)), ("Total", _money(sym, total)), ("Engine", engine)),
                      {"type": "pdf", "fid": out["fid"]}]}


def _invoice_reportlab(job: Job, inv: dict, items: list[dict], name: str) -> None:
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_RIGHT
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    with job.t.step("reportlab", "pdfmetrics.registerFont(TTFont('Arial', arial.ttf))", "Use a font that has the ₹ sign") as s:
        try:
            if "Body" not in pdfmetrics.getRegisteredFontNames():
                pdfmetrics.registerFont(TTFont("Body", str(WINFONTS / "arial.ttf")))
                pdfmetrics.registerFont(TTFont("Body-Bold", str(WINFONTS / "arialbd.ttf")))
            body, bold = "Body", "Body-Bold"
            s["detail"] = "Arial"
        except Exception:
            body, bold = "Helvetica", "Helvetica-Bold"
            inv["sym"] = "Rs. " if inv["sym"] == "₹" else inv["sym"]
            s["detail"] = "Helvetica fallback"
    sym = inv["sym"]
    ink = colors.Color(*(c / 255 for c in INK))
    cyan = colors.Color(*(c / 255 for c in CYAN))
    soft = colors.Color(0.93, 0.97, 0.99)
    st = lambda sz, fnt=body, col=ink, al=0, lead=None: ParagraphStyle("x", fontName=fnt, fontSize=sz, textColor=col, alignment=al, leading=lead or sz * 1.3)

    def frame(c, d):
        c.saveState()
        for k, col in enumerate((CYAN, MAGENTA, YELLOW, INK)):
            c.setFillColorRGB(*(v / 255 for v in col))
            c.rect(k * A4[0] / 4, A4[1] - 6, A4[0] / 4, 6, stroke=0, fill=1)
        c.setFont(body, 7.5)
        c.setFillColor(colors.grey)
        c.drawString(18 * mm, 10 * mm, f"{inv['seller']} · Invoice {inv['number']}")
        c.drawRightString(A4[0] - 18 * mm, 10 * mm, f"Page {d.page}")
        c.restoreState()

    with job.t.step("reportlab", "platypus: SimpleDocTemplate + Table/TableStyle + Paragraph → build()",
                    "Lay out header, addresses, line items and totals as flowables") as s:
        doc = SimpleDocTemplate(str(job.path(name)), pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=20 * mm, bottomMargin=20 * mm,
                                title=f"Invoice {inv['number']}", author=inv["seller"], subject=f"Invoice for {inv['buyer']}", creator="PDF Press · ReportLab")
        story = []
        head = Table([[Paragraph(f"<b>{inv['seller']}</b>", st(18, bold)), Paragraph("INVOICE", st(26, bold, cyan, TA_RIGHT))],
                      [Paragraph(inv["seller_addr"].replace("\n", "<br/>"), st(9, col=colors.grey)),
                       Paragraph(f"No. <b>{inv['number']}</b><br/>Date {inv['date']}<br/>Due {inv['due']}", st(9.5, al=TA_RIGHT, lead=14))]],
                     colWidths=[100 * mm, 74 * mm])
        head.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("BOTTOMPADDING", (0, 0), (-1, 0), 6)]))
        story += [head, Spacer(1, 10 * mm)]
        bill = Table([[Paragraph("BILL TO", st(8, bold, colors.grey))], [Paragraph(f"<b>{inv['buyer']}</b><br/>" + inv["buyer_addr"].replace("\n", "<br/>"), st(10, lead=14))]],
                     colWidths=[174 * mm])
        bill.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), soft), ("LEFTPADDING", (0, 0), (-1, -1), 10), ("TOPPADDING", (0, 0), (-1, 0), 8), ("BOTTOMPADDING", (0, -1), (-1, -1), 10)]))
        story += [bill, Spacer(1, 8 * mm)]
        rows = [["#", "Description", "Qty", "Unit price", "Amount"]]
        for k, it in enumerate(items, 1):
            rows.append([str(k), Paragraph(it["desc"], st(9.5)), _qty(it["qty"]), _money(sym, it["price"]), _money(sym, it["amount"])])
        t = Table(rows, colWidths=[10 * mm, 88 * mm, 18 * mm, 29 * mm, 29 * mm], repeatRows=1)
        t.setStyle(TableStyle([
            ("FONT", (0, 0), (-1, 0), bold, 9), ("FONT", (0, 1), (-1, -1), body, 9.5),
            ("BACKGROUND", (0, 0), (-1, 0), ink), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, soft]),
            ("ALIGN", (2, 0), (-1, -1), "RIGHT"), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ("LINEBELOW", (0, -1), (-1, -1), 0.6, cyan)]))
        story += [t, Spacer(1, 4 * mm)]
        tot = [["Subtotal", _money(sym, inv["sub"])]]
        if inv["discount"]:
            tot.append(["Discount", "−" + _money(sym, inv["discount"])])
        tot.append([f"Tax ({inv['tax_rate']:g}%)", _money(sym, inv["tax"])])
        tot.append(["Total due", _money(sym, inv["total"])])
        tt = Table(tot, colWidths=[40 * mm, 34 * mm], hAlign="RIGHT")
        tt.setStyle(TableStyle([("FONT", (0, 0), (-1, -1), body, 10), ("ALIGN", (1, 0), (1, -1), "RIGHT"),
                                ("FONT", (0, -1), (-1, -1), bold, 12), ("TEXTCOLOR", (0, -1), (-1, -1), cyan),
                                ("LINEABOVE", (0, -1), (-1, -1), 1, ink), ("TOPPADDING", (0, -1), (-1, -1), 8)]))
        story += [tt, Spacer(1, 12 * mm)]
        if inv["notes"]:
            story += [Paragraph("NOTES", st(8, bold, colors.grey)), Spacer(1, 2 * mm), Paragraph(inv["notes"].replace("\n", "<br/>"), st(9.5, lead=14))]
        doc.build(story, onFirstPage=frame, onLaterPages=frame)
        s["detail"] = f"{len(items)} line items"


def _invoice_fpdf(job: Job, inv: dict, items: list[dict], name: str) -> None:
    from fpdf import FPDF
    from fpdf.fonts import FontFace

    sym = inv["sym"]

    class Inv(FPDF):
        def footer(self):
            self.set_y(-14)
            self.set_font(self.fam, "", 7.5)
            self.set_text_color(130)
            self.cell(0, 6, f"{inv['seller']} · Invoice {inv['number']}", align="L")
            self.cell(0, 6, f"Page {self.page_no()}/{{nb}}", align="R")

    with job.t.step("fpdf2", "FPDF() + add_font('Body', arial.ttf)", "Start an A4 document with a Unicode font") as s:
        pdf = Inv(format="A4")
        try:
            pdf.add_font("Body", "", str(WINFONTS / "arial.ttf"))
            pdf.add_font("Body", "B", str(WINFONTS / "arialbd.ttf"))
            pdf.fam = "Body"
            s["detail"] = "Arial"
        except Exception:
            pdf.fam = "Helvetica"
            sym = "Rs. " if sym == "₹" else sym
            s["detail"] = "Helvetica fallback"
        pdf.set_title(f"Invoice {inv['number']}")
        pdf.set_author(inv["seller"])
        pdf.set_subject(f"Invoice for {inv['buyer']}")
        pdf.set_creator("PDF Press · fpdf2")
        pdf.set_margins(18, 18, 18)
        pdf.add_page()
    fam = pdf.fam
    with job.t.step("fpdf2", "cell() / multi_cell() / table(headings_style=FontFace, cell_fill_mode='ROWS') → output()",
                    "Draw header, addresses, the item table and totals line by line") as s:
        for k, col in enumerate((CYAN, MAGENTA, YELLOW, INK)):
            pdf.set_fill_color(*col)
            pdf.rect(k * 210 / 4, 0, 210 / 4, 2.2, style="F")
        pdf.set_text_color(*INK)
        pdf.set_font(fam, "B", 18)
        pdf.set_xy(18, 18)
        pdf.cell(100, 9, inv["seller"])
        pdf.set_font(fam, "B", 26)
        pdf.set_text_color(*CYAN)
        pdf.cell(0, 9, "INVOICE", align="R", new_x="LMARGIN", new_y="NEXT")
        y = pdf.get_y() + 2
        pdf.set_font(fam, "", 9)
        pdf.set_text_color(120)
        pdf.set_xy(18, y)
        pdf.multi_cell(100, 4.6, inv["seller_addr"] or " ")
        pdf.set_text_color(*INK)
        pdf.set_xy(118, y)
        pdf.multi_cell(74, 5.2, f"No. {inv['number']}\nDate {inv['date']}\nDue {inv['due']}", align="R")
        pdf.set_y(max(pdf.get_y(), y + 18) + 6)
        pdf.set_fill_color(238, 247, 252)
        top = pdf.get_y()
        pdf.rect(18, top, 174, 26, style="F")
        pdf.set_xy(22, top + 3)
        pdf.set_font(fam, "B", 8)
        pdf.set_text_color(120)
        pdf.cell(0, 5, "BILL TO", new_x="LMARGIN", new_y="NEXT")
        pdf.set_x(22)
        pdf.set_text_color(*INK)
        pdf.set_font(fam, "B", 10)
        pdf.cell(0, 5.5, inv["buyer"], new_x="LMARGIN", new_y="NEXT")
        pdf.set_x(22)
        pdf.set_font(fam, "", 9.5)
        pdf.multi_cell(160, 4.8, inv["buyer_addr"] or " ")
        pdf.set_y(top + 32)
        pdf.set_font(fam, "", 9.5)
        head = FontFace(emphasis="BOLD", color=(255, 255, 255), fill_color=INK)
        with pdf.table(col_widths=(10, 88, 18, 29, 29), text_align=("LEFT", "LEFT", "RIGHT", "RIGHT", "RIGHT"),
                       headings_style=head, cell_fill_color=(238, 247, 252), cell_fill_mode="ROWS",
                       borders_layout="HORIZONTAL_LINES", line_height=7) as t:
            r = t.row()
            for h in ("#", "Description", "Qty", "Unit price", "Amount"):
                r.cell(h)
            for k, it in enumerate(items, 1):
                r = t.row()
                for v in (str(k), it["desc"], _qty(it["qty"]), _money(sym, it["price"]), _money(sym, it["amount"])):
                    r.cell(v)
        pdf.ln(4)
        lines = [("Subtotal", _money(sym, inv["sub"]))]
        if inv["discount"]:
            lines.append(("Discount", "-" + _money(sym, inv["discount"])))
        lines.append((f"Tax ({inv['tax_rate']:g}%)", _money(sym, inv["tax"])))
        for lab, val in lines:
            pdf.set_x(118)
            pdf.cell(40, 6.5, lab)
            pdf.cell(34, 6.5, val, align="R", new_x="LMARGIN", new_y="NEXT")
        pdf.set_draw_color(*INK)
        pdf.line(118, pdf.get_y() + 1, 192, pdf.get_y() + 1)
        pdf.ln(3)
        pdf.set_x(118)
        pdf.set_font(fam, "B", 12)
        pdf.set_text_color(*CYAN)
        pdf.cell(40, 8, "Total due")
        pdf.cell(34, 8, _money(sym, inv["total"]), align="R", new_x="LMARGIN", new_y="NEXT")
        if inv["notes"]:
            pdf.ln(10)
            pdf.set_text_color(120)
            pdf.set_font(fam, "B", 8)
            pdf.cell(0, 5, "NOTES", new_x="LMARGIN", new_y="NEXT")
            pdf.set_text_color(*INK)
            pdf.set_font(fam, "", 9.5)
            pdf.multi_cell(0, 5, inv["notes"])
        pdf.output(str(job.path(name)))
        s["detail"] = f"{len(items)} line items"


STOP = set("""a an the and or of to in on for with by at from as is are was were be been it its this that these those
not no but if then than so such into over under about after before between each per via we you they he she i our your their
his her them us can will would should could may might also more most other some any all one two three page pages""".split())


def report(job: Job, f: ShelfFile, p: dict) -> dict:
    doc = mu_open(job, f)
    with job.t.step("pymupdf", "metadata, get_text('words'), get_images(), get_links(), annots(), get_toc()",
                    "Measure the document: words per page, images, links, notes, outline") as s:
        md = doc.metadata or {}
        per_page, words = [], Counter()
        imgs = links = notes = 0
        for page in doc:
            ws = page.get_text("words")
            per_page.append(len(ws))
            for w in ws:
                t = re.sub(r"[^\w-]", "", w[4].lower())
                if len(t) > 2 and t not in STOP and not t.isdigit():
                    words[t] += 1
            imgs += len(page.get_images())
            links += len(page.get_links())
            notes += len(list(page.annots()))
        outline = doc.get_toc()
        fonts = {ft[3] for pg in range(doc.page_count) for ft in doc.get_page_fonts(pg)}
        n = doc.page_count
        s["detail"] = f"{sum(per_page):,} words"
    doc.close()
    title = (p.get("title") or "").strip() or md.get("title") or f.stem
    who = (p.get("author") or "").strip() or "PDF Press"
    from fpdf import FPDF

    class Rep(FPDF):
        def header(self):
            for k, col in enumerate((CYAN, MAGENTA, YELLOW, INK)):
                self.set_fill_color(*col)
                self.rect(k * 210 / 4, 0, 210 / 4, 1.8, style="F")

        def footer(self):
            self.set_y(-13)
            self.set_font(self.fam, "", 7.5)
            self.set_text_color(130)
            self.cell(0, 6, f"Document report · {f.name}", align="L")
            self.cell(0, 6, f"{self.page_no()}/{{nb}}", align="R")

    with job.t.step("fpdf2", "FPDF() + add_font + set_title/author", "Start the report") as s:
        pdf = Rep(format="A4")
        try:
            pdf.add_font("Body", "", str(WINFONTS / "arial.ttf"))
            pdf.add_font("Body", "B", str(WINFONTS / "arialbd.ttf"))
            pdf.fam = "Body"
        except Exception:
            pdf.fam = "Helvetica"
        pdf.set_title(f"Report: {title}")
        pdf.set_author(who)
        pdf.set_creator("PDF Press · fpdf2")
        pdf.set_margins(18, 16, 18)
        pdf.set_auto_page_break(True, 18)
        pdf.add_page()
        s["detail"] = pdf.fam
    fam = pdf.fam
    from fpdf.fonts import FontFace

    head = FontFace(emphasis="BOLD", color=(255, 255, 255), fill_color=INK)

    def h2(txt):
        pdf.ln(5)
        pdf.set_font(fam, "B", 13)
        pdf.set_text_color(*INK)
        pdf.cell(0, 8, txt, new_x="LMARGIN", new_y="NEXT")
        pdf.set_draw_color(*CYAN)
        pdf.set_line_width(0.6)
        pdf.line(18, pdf.get_y(), 40, pdf.get_y())
        pdf.ln(3)
        pdf.set_font(fam, "", 9.5)

    with job.t.step("fpdf2", "cell/multi_cell + table() + rect() bar chart → output()",
                    "Write facts, a words-per-page bar chart, top words and the outline") as s:
        pdf.set_font(fam, "B", 9)
        pdf.set_text_color(*MAGENTA)
        pdf.cell(0, 6, "DOCUMENT REPORT", new_x="LMARGIN", new_y="NEXT")
        pdf.set_text_color(*INK)
        pdf.set_font(fam, "B", 22)
        pdf.multi_cell(0, 10, title)
        pdf.set_font(fam, "", 9.5)
        pdf.set_text_color(110)
        pdf.cell(0, 6, f"{f.name} · prepared by {who} · {date.today():%d %b %Y}", new_x="LMARGIN", new_y="NEXT")
        pdf.set_text_color(*INK)
        h2("At a glance")
        facts = [("Pages", f"{n}"), ("Words", f"{sum(per_page):,}"), ("Average words per page", f"{sum(per_page) / max(1, n):,.0f}"),
                 ("Images", f"{imgs}"), ("Links", f"{links}"), ("Annotations", f"{notes}"), ("Bookmarks", f"{len(outline)}"),
                 ("Fonts", f"{len(fonts)}"), ("File size", human_bytes(f.path.stat().st_size)),
                 ("Author", md.get("author") or "—"), ("Producer", md.get("producer") or "—")]
        with pdf.table(col_widths=(60, 114), headings_style=head, cell_fill_color=(238, 247, 252), cell_fill_mode="ROWS",
                       borders_layout="NONE", line_height=6.5, first_row_as_headings=False) as t:
            for a, b in facts:
                r = t.row()
                r.cell(a)
                r.cell(b)
        h2("Words per page")
        shown = per_page[:40]
        top = max(shown) if shown and max(shown) else 1
        x0, y0, cw, ch = 22, pdf.get_y() + 2, 166, 46
        bw = cw / max(1, len(shown))
        pdf.set_draw_color(210)
        pdf.set_line_width(0.2)
        pdf.line(x0, y0 + ch, x0 + cw, y0 + ch)
        for k, v in enumerate(shown):
            h = ch * v / top
            pdf.set_fill_color(*(CYAN if k % 2 == 0 else (0, 132, 186)))
            pdf.rect(x0 + k * bw + bw * 0.12, y0 + ch - h, bw * 0.76, h, style="F")
            if len(shown) <= 20:
                pdf.set_font(fam, "", 6.5)
                pdf.set_xy(x0 + k * bw, y0 + ch + 0.5)
                pdf.cell(bw, 4, str(k + 1), align="C")
        pdf.set_xy(18, y0 + ch + 6)
        pdf.set_font(fam, "", 8)
        pdf.set_text_color(110)
        pdf.cell(0, 5, f"Tallest bar: {top:,} words." + (f" First 40 of {n} pages shown." if n > 40 else ""), new_x="LMARGIN", new_y="NEXT")
        pdf.set_text_color(*INK)
        h2("Most frequent words")
        with pdf.table(col_widths=(14, 80, 30), headings_style=head, cell_fill_color=(238, 247, 252), cell_fill_mode="ROWS",
                       borders_layout="NONE", line_height=6, width=124, align="LEFT") as t:
            r = t.row()
            for hh in ("#", "Word", "Count"):
                r.cell(hh)
            for k, (w, c) in enumerate(words.most_common(15), 1):
                r = t.row()
                r.cell(str(k))
                r.cell(w)
                r.cell(f"{c:,}")
        if outline:
            h2("Outline")
            for lvl, ttl, pg in outline[:60]:
                pdf.set_x(18 + (lvl - 1) * 6)
                pdf.cell(150 - (lvl - 1) * 6, 5.6, ttl[:90])
                pdf.cell(0, 5.6, str(pg), align="R", new_x="LMARGIN", new_y="NEXT")
        pdf.output(str(job.path(f"{f.stem}_report.pdf")))
        s["detail"] = f"{pdf.page_no()} page(s)"
    out = job.output(f"{f.stem}_report.pdf", f"Report on {f.stem}.pdf", shelve=True)
    return {"summary": f"Wrote a {pdf.page_no()}-page report on {f.name}.",
            "views": [stats(("Pages analysed", n), ("Words", f"{sum(per_page):,}"), ("Top word", words.most_common(1)[0][0] if words else "—")),
                      table("Most frequent words", ["Word", "Count"], [[w, c] for w, c in words.most_common(15)]), {"type": "pdf", "fid": out["fid"]}]}
