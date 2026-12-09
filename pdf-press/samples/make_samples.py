"""Build the sample PDFs used by the "Try a sample" chips and the self-test.

    python samples\\make_samples.py
"""
from __future__ import annotations

import math
import random
import shutil
import sys
from pathlib import Path

import pymupdf
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = Path(__file__).resolve().parent
OUT = HERE / "pdfs"
OUT.mkdir(exist_ok=True)
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
FONTS = Path(r"C:\Windows\Fonts")
random.seed(7)


def font(name: str, size: int):
    try:
        return ImageFont.truetype(str(FONTS / name), size)
    except OSError:
        return ImageFont.load_default(size)


# ---------------------------------------------------------------- pictures for the report

def make_heatmap(path: Path):
    W, H = 900, 520
    im = Image.new("RGB", (W, H), "#f4f7fb")
    d = ImageDraw.Draw(im)
    beds, cols = 4, 9
    for r in range(beds):
        for c in range(cols):
            v = 0.35 + 0.5 * math.sin(c / 2.4 + r) ** 2 + random.uniform(-0.08, 0.08)
            v = max(0, min(1, v))
            col = (int(255 * (1 - v) * 0.9), int(140 + 90 * v), int(200 + 50 * v))
            x0, y0 = 60 + c * 90, 60 + r * 105
            d.rounded_rectangle([x0, y0, x0 + 80, y0 + 92], 10, fill=col)
            d.text((x0 + 40, y0 + 46), f"{v * 40 + 10:.0f}%", fill="#14161f", anchor="mm", font=font("arialbd.ttf", 20))
    for r in range(beds):
        d.text((30, 60 + r * 105 + 46), f"B{r + 1}", fill="#6a7086", anchor="mm", font=font("arial.ttf", 18))
    im.save(path)


def make_photo(path: Path):
    W, H = 1000, 640
    im = Image.new("RGB", (W, H))
    px = im.load()
    for y in range(H):
        for x in range(0, W):
            t = y / H
            px[x, y] = (int(150 + 80 * (1 - t)), int(200 + 40 * (1 - t)), int(255 - 30 * t)) if y < H * 0.45 else (int(70 + 40 * t), int(120 + 50 * (1 - t)), int(50 + 20 * t))
    d = ImageDraw.Draw(im)
    d.ellipse([780, 60, 900, 180], fill="#ffd400")
    for k in range(7):
        x = 60 + k * 135
        d.rounded_rectangle([x, 380, x + 110, 600], 14, fill="#6b4a2b")
        for j in range(5):
            cx, cy = x + 20 + (j % 3) * 35, 400 + (j // 3) * 60 + random.randint(0, 20)
            d.ellipse([cx - 16, cy - 16, cx + 16, cy + 16], fill=random.choice(["#2f9e44", "#37b24d", "#e03131", "#f08c00"]))
    im = im.filter(ImageFilter.GaussianBlur(0.8))
    im.save(path, quality=86)


# ---------------------------------------------------------------- the 7-page field report

def make_report(path: Path):
    from reportlab.graphics.charts.barcharts import VerticalBarChart
    from reportlab.graphics.charts.linecharts import HorizontalLineChart
    from reportlab.graphics.shapes import Circle, Drawing, Line, Rect, String
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import (BaseDocTemplate, Frame, Image as RLImage, PageBreak, PageTemplate, Paragraph, Spacer, Table,
                                    TableStyle)

    pdfmetrics.registerFont(TTFont("Georgia", str(FONTS / "georgia.ttf")))
    pdfmetrics.registerFont(TTFont("Georgia-Bold", str(FONTS / "georgiab.ttf")))
    tmp = OUT / "_report_tmp.pdf"
    heat, photo = OUT / "_heat.png", OUT / "_photo.jpg"
    make_heatmap(heat)
    make_photo(photo)
    ink = colors.HexColor("#14161f")
    cyan = colors.HexColor("#00a6e6")
    body = ParagraphStyle("Body", fontName="Georgia", fontSize=10.5, leading=15.5, textColor=ink, spaceAfter=7)
    h1 = ParagraphStyle("H1", fontName="Helvetica-Bold", fontSize=19, leading=24, textColor=ink, spaceBefore=4, spaceAfter=10)
    h2 = ParagraphStyle("H2", fontName="Helvetica-Bold", fontSize=13.5, leading=18, textColor=colors.HexColor("#0a6fb0"), spaceBefore=10, spaceAfter=6)
    small = ParagraphStyle("Small", parent=body, fontSize=8.5, leading=11, textColor=colors.HexColor("#6a7086"))

    class Doc(BaseDocTemplate):
        def __init__(self, fn, **kw):
            super().__init__(fn, **kw)
            self.addPageTemplates([PageTemplate(id="p", frames=[Frame(self.leftMargin, self.bottomMargin, self.width, self.height, id="f")], onPage=self.decor)])
            self._n = 0

        def decor(self, c, d):
            c.saveState()
            c.setFillColor(cyan)
            c.rect(0, A4[1] - 5, A4[0], 5, stroke=0, fill=1)
            c.setFont("Helvetica", 8)
            c.setFillColor(colors.HexColor("#6a7086"))
            c.drawString(20 * mm, 12 * mm, "Riverside Community Garden · Season Report 2026")
            c.drawRightString(A4[0] - 20 * mm, 12 * mm, str(d.page))
            c.restoreState()

        def afterFlowable(self, fl):
            if isinstance(fl, Paragraph) and fl.style.name in ("H1", "H2"):
                self._n += 1
                key = f"bm{self._n}"
                self.canv.bookmarkPage(key)
                self.canv.addOutlineEntry(fl.getPlainText(), key, level=0 if fl.style.name == "H1" else 1, closed=False)

    def tbl(rows, widths, zebra=True):
        t = Table(rows, colWidths=widths, repeatRows=1)
        st = [("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 9), ("FONT", (0, 1), (-1, -1), "Helvetica", 9),
              ("BACKGROUND", (0, 0), (-1, 0), ink), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
              ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#c9d1e0")), ("ALIGN", (1, 1), (-1, -1), "RIGHT"),
              ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]
        if zebra:
            st.append(("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#eef7fc")]))
        t.setStyle(TableStyle(st))
        return t

    def emblem():
        d = Drawing(170 * mm, 52 * mm)
        for k, col in enumerate(["#00a6e6", "#e6007e", "#ffd400"]):
            d.add(Circle(40 + k * 28, 75, 34, fillColor=colors.HexColor(col), strokeColor=None, fillOpacity=0.55))
        d.add(Line(150, 30, 470, 30, strokeColor=ink, strokeWidth=1.2))
        for k in range(9):
            d.add(Rect(160 + k * 34, 30, 22, 18 + 9 * abs(math.sin(k * 0.8)) * 6, fillColor=colors.HexColor("#2f9e44"), strokeColor=None))
        d.add(String(160, 128, "Season at a glance", fontName="Helvetica-Bold", fontSize=11, fillColor=ink))
        return d

    def bars():
        d = Drawing(170 * mm, 70 * mm)
        ch = VerticalBarChart()
        ch.x, ch.y, ch.width, ch.height = 40, 30, 400, 150
        ch.data = [[12, 18, 26, 31, 24, 19, 14, 9], [30, 42, 55, 61, 48, 40, 33, 22]]
        ch.categoryAxis.categoryNames = ["Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov"]
        ch.bars[0].fillColor = colors.HexColor("#00a6e6")
        ch.bars[1].fillColor = colors.HexColor("#e6007e")
        ch.valueAxis.valueMin = 0
        ch.barSpacing = 2
        d.add(ch)
        d.add(String(40, 190, "Rain (mm, cyan) vs irrigation (×100 L, magenta)", fontName="Helvetica", fontSize=9, fillColor=ink))
        return d

    def line():
        d = Drawing(170 * mm, 62 * mm)
        lc = HorizontalLineChart()
        lc.x, lc.y, lc.width, lc.height = 40, 25, 400, 130
        lc.data = [[18, 22, 31, 44, 52, 47, 39, 28], [10, 15, 21, 30, 41, 46, 38, 30]]
        lc.categoryAxis.categoryNames = ["Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov"]
        lc.lines[0].strokeColor = colors.HexColor("#2f9e44")
        lc.lines[1].strokeColor = colors.HexColor("#f08c00")
        lc.lines[0].strokeWidth = lc.lines[1].strokeWidth = 2
        lc.valueAxis.valueMin = 0
        d.add(lc)
        d.add(String(40, 165, "Harvest per month, kg (green = 2026, amber = 2025)", fontName="Helvetica", fontSize=9, fillColor=ink))
        return d

    s = []
    s += [Spacer(1, 30 * mm), Paragraph("Riverside Community Garden", ParagraphStyle("t", fontName="Helvetica-Bold", fontSize=30, leading=36, textColor=ink)),
          Paragraph("Season Report 2026 — soil, water and harvest", ParagraphStyle("st", fontName="Georgia", fontSize=15, leading=20, textColor=colors.HexColor("#0a6fb0"))),
          Spacer(1, 10 * mm), emblem(), Spacer(1, 8 * mm),
          Paragraph("Prepared by Meera Iyer with the garden volunteers. This report covers April to November 2026: how much water the beds used, "
                    "what the soil moisture sensors recorded, what we harvested and what it cost.", body),
          Paragraph('Live data and photos: <a href="https://example.org/riverside-garden" color="#0a6fb0"><u>example.org/riverside-garden</u></a>. '
                    'Raw sensor files are mirrored at www.example.org/garden-data for anyone who wants them.', body),
          Paragraph('Questions? Write to <a href="mailto:meera.iyer@example.org" color="#0a6fb0">meera.iyer@example.org</a> or call +91 98765 43210.', body),
          PageBreak()]
    s += [Paragraph("1. Summary", h1),
          Paragraph("The 2026 season was the garden's best so far. Drip lines and four soil moisture sensors cut irrigation by about a fifth while the "
                    "harvest grew to 281 kg. Soil moisture stayed between 22% and 41% in every bed, inside the range the vegetables like.", body),
          Paragraph("Highlights", h2),
          Paragraph("• Water: 3,310 litres of irrigation, down 21% on 2025 (Table 1).<br/>• Harvest: 281 kg across eight crops, up 14% (Table 2 on "
                    '<a href="#harvest" color="#0a6fb0">page 5</a>).<br/>• Cost: Rs. 24,350 spent, within the Rs. 26,000 budget (Table 3).', body),
          Paragraph("What changed", h2),
          Paragraph("Volunteers now water by the sensor reading instead of by the clock. When soil moisture in a bed drops under 24% the bed gets "
                    "a twenty-minute drip cycle; above 35% it is skipped. This one rule saved most of the water.", body),
          Paragraph("Each bed keeps a paper log as well, which the scanned pages in the appendix come from. " * 3, body), PageBreak()]
    s += [Paragraph("2. Water use", h1),
          Paragraph("Rain did most of the work in the monsoon months. Irrigation peaked in July when the sensors showed the driest soil.", body),
          Paragraph("Table 1 · Monthly water", h2),
          tbl([["Month", "Rainfall (mm)", "Irrigation (L)", "Soil moisture (%)", "Dry days"],
               ["April", 12, 300, 24.5, 21], ["May", 18, 420, 26.1, 19], ["June", 26, 550, 31.8, 14], ["July", 31, 610, 33.2, 11],
               ["August", 24, 480, 35.9, 9], ["September", 19, 400, 38.4, 12], ["October", 14, 330, 29.6, 17], ["November", 9, 220, 22.7, 23]],
              [32 * mm, 30 * mm, 32 * mm, 36 * mm, 24 * mm]),
          Spacer(1, 6 * mm), bars(), PageBreak()]
    s += [Paragraph("3. Sensor readings", h1),
          Paragraph("Each bed has a sensor at 10 cm depth. The heatmap shows the season average for each of the nine plots along the four beds.", body),
          RLImage(str(heat), width=150 * mm, height=150 * mm * 520 / 900),
          Paragraph("Figure 1 · Average soil moisture per plot", small),
          Paragraph("Calibration", h2),
          Paragraph("Sensors were checked against a hand meter every month. The largest drift was 1.8 percentage points, in bed three in October.", body),
          PageBreak()]
    s += [Paragraph('<a name="harvest"/>4. Harvest', h1),
          Paragraph("Tomatoes and beans led the harvest. Spinach did poorly in the August heat and will move to the shaded bed next year.", body),
          Paragraph("Table 2 · Harvest by crop", h2),
          tbl([["Crop", "Bed", "Planted", "Harvested (kg)", "Notes"],
               ["Tomatoes", "B1", "12 Apr", 74.5, "Best yield"], ["Beans", "B2", "20 Apr", 52.0, "Two pickings"], ["Okra", "B2", "02 May", 38.2, ""],
               ["Brinjal", "B3", "05 May", 33.6, ""], ["Chillies", "B3", "10 May", 12.8, "Dried half"], ["Spinach", "B4", "18 Apr", 9.4, "Heat damage"],
               ["Gourd", "B4", "01 Jun", 41.0, ""], ["Herbs", "B1", "15 Apr", 19.5, "Mint, basil"]],
              [30 * mm, 16 * mm, 24 * mm, 32 * mm, 50 * mm]),
          Spacer(1, 6 * mm), line(), PageBreak()]
    s += [Paragraph("5. Budget", h1),
          Paragraph("Spending stayed under budget. Sensors were the largest single cost and should last several seasons.", body),
          Paragraph("Table 3 · Spending", h2),
          tbl([["Item", "Budget (Rs.)", "Spent (Rs.)", "Difference (Rs.)"],
               ["Seeds and saplings", "4,000", "3,650", "350"], ["Soil moisture sensors", "8,000", "7,400", "600"], ["Drip lines and fittings", "6,500", "6,120", "380"],
               ["Compost and mulch", "3,500", "3,280", "220"], ["Tools and repairs", "2,500", "2,450", "50"], ["Workshop snacks", "1,500", "1,450", "50"],
               ["Total", "26,000", "24,350", "1,650"]], [60 * mm, 32 * mm, 32 * mm, 34 * mm]),
          Spacer(1, 6 * mm), RLImage(str(photo), width=120 * mm, height=120 * mm * 640 / 1000), Paragraph("Figure 2 · The beds in September", small), PageBreak()]
    s += [Paragraph("6. Next season", h1),
          Paragraph("Plans for 2027", h2),
          Paragraph("Move spinach to the shaded bed, add a fifth sensor for the herb plot, and try mulching all beds before June. "
                    "We will also publish the sensor data every week instead of every month.", body),
          Paragraph("Contacts", h2),
          Paragraph('Coordinator: Meera Iyer — <a href="mailto:meera.iyer@example.org" color="#0a6fb0">meera.iyer@example.org</a>, +91 98765 43210<br/>'
                    'Sensors: Arjun Nair — arjun.nair@example.org<br/>Volunteer sign-up: <a href="https://example.org/riverside-garden/volunteer" color="#0a6fb0">example.org/riverside-garden/volunteer</a>', body)]
    doc = Doc(str(tmp), pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=20 * mm, bottomMargin=22 * mm,
              title="Riverside Community Garden — Season Report 2026", author="Meera Iyer",
              subject="Soil moisture, water use, harvest and budget, April–November 2026",
              keywords="garden, soil moisture, irrigation, harvest, budget", creator="ReportLab (PDF Press samples)")
    doc.build(s)

    d = pymupdf.open(tmp)
    p = d[1]
    q = p.search_for("soil moisture", quads=True)[:2]
    a = p.add_highlight_annot(q)
    a.set_info(title="Arjun Nair", content="Key metric — keep it in the one-page summary")
    a.update()
    p = d[2]
    t = p.add_text_annot((520, 140), "Check the July irrigation figure against the meter log", icon="Comment")
    t.set_info(title="Meera Iyer")
    t.update()
    p = d[3]
    info = p.get_image_info()
    if info:
        r = pymupdf.Rect(info[0]["bbox"]) + (-4, -4, 4, 4)
        sq = p.add_rect_annot(r)
        sq.set_colors(stroke=(0.9, 0, 0.5))
        sq.set_border(width=1.5)
        sq.set_info(title="Arjun Nair", content="Swap in the December heatmap before printing")
        sq.update()
    p = d[4]
    q = p.search_for("Tomatoes and beans", quads=True)
    if q:
        u = p.add_underline_annot(q)
        u.set_info(title="Meera Iyer", content="Mention the new trellis")
        u.update()
    p = d[5]
    ft = p.add_freetext_annot(pymupdf.Rect(380, 90, 560, 120), "Approved — 9 Dec 2026", fontsize=12, text_color=(0, 0.45, 0.1), fill_color=(0.93, 1, 0.93))
    ft.set_info(title="Treasurer")
    ft.update()
    p = d[6]
    q = p.search_for("every month", quads=True)
    if q:
        so = p.add_strikeout_annot(q)
        so.set_info(title="Meera Iyer", content="Weekly from January")
        so.update()
    d.save(path, garbage=3, deflate=True)
    d.close()
    for x in (tmp, heat, photo):
        x.unlink(missing_ok=True)


# ---------------------------------------------------------------- image-only PDFs

def image_pdf(img: Image.Image, path: Path, dpi: int, page=None):
    buf = OUT / "_page.jpg"
    img.convert("RGB").save(buf, quality=88, dpi=(dpi, dpi))
    d = pymupdf.open()
    w, h = (img.width * 72 / dpi, img.height * 72 / dpi) if page is None else page
    pg = d.new_page(width=w, height=h)
    pg.insert_image(pg.rect, filename=str(buf))
    d.set_metadata({"title": path.stem.replace("_", " ").title(), "producer": "PDF Press samples (scan simulation)"})
    d.save(path, deflate=True)
    d.close()
    buf.unlink(missing_ok=True)


def scanned_letter(path: Path):
    dpi = 200
    W, H = int(8.27 * dpi), int(11.69 * dpi)
    im = Image.new("L", (W, H), 246)
    d = ImageDraw.Draw(im)
    f_head = font("timesbd.ttf", 46)
    f = font("times.ttf", 34)
    y = 210
    d.text((160, y), "Riverside Community Garden", font=f_head, fill=25)
    y += 62
    d.text((160, y), "14 Canal Road, Coimbatore 641002", font=f, fill=60)
    y += 120
    lines = ["8 December 2026", "", "Dear Volunteers,", "",
             "Thank you for a wonderful season. Together we harvested 281 kg of",
             "vegetables and used a fifth less water than last year, thanks to the",
             "new soil moisture sensors and the drip lines you installed in April.",
             "", "Our closing meeting is on Saturday 20 December at 10 am in the",
             "community hall. We will share the season report, plan the beds for",
             "2027 and thank everyone who gave their weekends to the garden.", "",
             "Please bring your bed logbooks so we can scan them for the archive.", "",
             "With gratitude,", "", "Meera Iyer", "Garden Coordinator"]
    for ln in lines:
        d.text((160, y), ln, font=f, fill=30)
        y += 50
    im = im.rotate(-1.6, resample=Image.BICUBIC, expand=False, fillcolor=246)
    noise = Image.effect_noise((W, H), 18)
    im = Image.blend(im, noise.point(lambda v: 200 + v // 5), 0.12)
    im = im.filter(ImageFilter.GaussianBlur(0.6))
    image_pdf(im, path, dpi, page=(595.3, 841.9))


def handwritten_note(path: Path):
    dpi = 200
    W, H = int(8.27 * dpi), int(6.2 * dpi)
    im = Image.new("RGB", (W, H), (252, 251, 245))
    d = ImageDraw.Draw(im)
    gap = 118
    for k in range(1, H // gap + 1):
        d.line([(0, 90 + k * gap), (W, 90 + k * gap)], fill=(170, 200, 235), width=2)
    d.line([(150, 0), (150, H)], fill=(235, 150, 150), width=2)
    pen = font("Inkfree.ttf", 64)
    notes = ["Meeting notes 9 December", "Buy compost for bed four", "Water the tomatoes early",
             "Call Meera about the sensors", "Harvest total was 281 kg", "Plant more beans next season"]
    for k, text in enumerate(notes):
        base = 90 + (k + 1) * gap - 22
        x = 190
        for word in text.split():
            dy = random.randint(-4, 4)
            d.text((x, base + dy), word, font=pen, fill=(28, 38, 110), anchor="ls")
            x += d.textlength(word + " ", font=pen) + random.randint(-2, 6)
    im = im.rotate(0.7, resample=Image.BICUBIC, fillcolor=(252, 251, 245))
    im = im.filter(ImageFilter.GaussianBlur(0.5))
    image_pdf(im, path, dpi)


def scanned_receipt(path: Path):
    dpi = 150
    W = 520
    lines = ["CHAI POINT CAFE", "12 Race Course Road, Coimbatore", "GSTIN 33AAACC1234B1Z2", "Tel 0422 2345678", "",
             "Receipt No: R-58213", "Date: 08/12/2026   18:42", "-" * 30,
             "2 x Masala Chai        60.00", "1 x Veg Puff           35.00", "1 x Paneer Sandwich   110.00", "3 x Filter Coffee      90.00",
             "-" * 30, "Subtotal              295.00", "CGST 2.5%               7.38", "SGST 2.5%               7.38",
             "Total                 309.76", "", "Paid by UPI", "", "Thank you! Visit again"]
    f = font("consola.ttf", 24)
    fb = font("consolab.ttf", 28)
    H = 90 + len(lines) * 38 + 60
    im = Image.new("L", (W, H), 250)
    d = ImageDraw.Draw(im)
    y = 60
    for k, ln in enumerate(lines):
        ff = fb if k == 0 or ln.startswith("Total") else f
        w = d.textlength(ln, font=ff)
        x = (W - w) / 2 if k in (0, 1, 2, 3, len(lines) - 1) else 40
        d.text((x, y), ln, font=ff, fill=20)
        y += 38
    im = im.rotate(1.2, resample=Image.BICUBIC, expand=True, fillcolor=235)
    im = Image.blend(im, Image.effect_noise(im.size, 20).point(lambda v: 200 + v // 5), 0.10).filter(ImageFilter.GaussianBlur(0.5))
    image_pdf(im, path, dpi)


# ---------------------------------------------------------------- invoice + form

def invoice(path: Path):
    from app.core import Trace
    from app.ops.generate import _invoice_reportlab

    class J:
        t = Trace()

        @staticmethod
        def path(name):
            return OUT / name

    items = [{"desc": "Organic compost (50 kg bag)", "qty": 6, "price": 640.0}, {"desc": "Drip line 16 mm (100 m roll)", "qty": 2, "price": 2150.0},
             {"desc": "Soil moisture sensor", "qty": 1, "price": 1850.0}, {"desc": "Garden gloves (pair)", "qty": 10, "price": 95.0}]
    for it in items:
        it["amount"] = round(it["qty"] * it["price"], 2)
    sub = sum(i["amount"] for i in items)
    tax = round(sub * 0.18, 2)
    inv = {"number": "GL-2026-0917", "date": "28 Nov 2026", "due": "13 Dec 2026", "seller": "Greenleaf Supplies",
           "seller_addr": "88 Mettupalayam Road, Coimbatore 641043\nGSTIN 33ABCDE1234F1Z5\naccounts@greenleaf.example · 0422 2456789",
           "buyer": "Riverside Community Garden", "buyer_addr": "14 Canal Road\nCoimbatore 641002",
           "notes": "Payment by bank transfer or UPI. Goods once sold are returnable within 7 days with this invoice.",
           "sym": "₹", "tax_rate": 18, "sub": sub, "discount": 0, "tax": tax, "total": round(sub + tax, 2)}
    _invoice_reportlab(J, inv, items, path.name)


def form(path: Path):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    c = canvas.Canvas(str(path), pagesize=A4)
    c.setTitle("Volunteer application form")
    c.setAuthor("Riverside Community Garden")
    c.setSubject("Fillable AcroForm sample")
    W, H = A4
    c.setFillColor(colors.HexColor("#e6007e"))
    c.rect(0, H - 6, W, 6, stroke=0, fill=1)
    c.setFillColor(colors.HexColor("#14161f"))
    c.setFont("Helvetica-Bold", 22)
    c.drawString(60, H - 80, "Volunteer application")
    c.setFont("Helvetica", 10.5)
    c.setFillColor(colors.HexColor("#6a7086"))
    c.drawString(60, H - 100, "Riverside Community Garden · Season 2027")
    form_ = c.acroForm
    y = H - 160
    style = dict(borderColor=colors.HexColor("#9aa3b8"), fillColor=colors.HexColor("#f4f8fc"), textColor=colors.black, forceBorder=True, borderWidth=0.8)
    for name, label, tip in [("full_name", "Full name", "Your full name"), ("email", "E-mail", "Where we can reach you"),
                             ("roll_no", "Roll number / ID", "Student or staff ID"), ("phone", "Phone", "Mobile number")]:
        c.setFillColor(colors.HexColor("#14161f"))
        c.setFont("Helvetica-Bold", 10)
        c.drawString(60, y + 26, label)
        form_.textfield(name=name, tooltip=tip, x=60, y=y, width=320, height=22, fontSize=11, **style)
        y -= 62
    c.setFont("Helvetica-Bold", 10)
    c.drawString(60, y + 26, "Department")
    form_.choice(name="department", tooltip="Department", value="Mathematics", x=60, y=y, width=220, height=22, fontSize=11,
                 options=["Mathematics", "Data Science", "Physics", "Chemistry", "Computer Science"], fieldFlags="combo", **style)
    y -= 70
    for name, label in [("agree", "I can volunteer at least two weekends a month"), ("newsletter", "Send me the monthly garden newsletter")]:
        form_.checkbox(name=name, tooltip=label, x=60, y=y, size=16, buttonStyle="check", borderColor=colors.HexColor("#9aa3b8"),
                       fillColor=colors.white, textColor=colors.HexColor("#00a6e6"), forceBorder=True)
        c.setFont("Helvetica", 10.5)
        c.drawString(86, y + 4, label)
        y -= 34
    c.setFont("Helvetica-Bold", 10)
    c.drawString(60, y - 6, "Anything else we should know?")
    form_.textfield(name="notes", tooltip="Notes", x=60, y=y - 90, width=460, height=70, fontSize=10, fieldFlags="multiline", **style)
    c.showPage()
    c.save()


def main():
    make_report(OUT / "field_report.pdf")
    scanned_letter(OUT / "scanned_letter.pdf")
    handwritten_note(OUT / "handwritten_note.pdf")
    scanned_receipt(OUT / "scanned_receipt.pdf")
    invoice(OUT / "invoice_sample.pdf")
    form(OUT / "application_form.pdf")
    logo = ROOT / "static" / "img" / "kernels.png"
    if logo.exists():
        shutil.copyfile(logo, OUT / "watermark_logo.png")
    for p in sorted(OUT.iterdir()):
        print(f"{p.name:28s} {p.stat().st_size / 1024:8.1f} KB")


if __name__ == "__main__":
    main()
