"""Everything the UI and the Press log need to know: the 20 tasks, the libraries and every tool."""
from __future__ import annotations

from importlib import metadata

from .ops import convert, extract, generate, ocr, pages, secure, smart

REQUIREMENTS = {
    1: "Extract text, page-wise and from the whole document",
    2: "Extract images embedded in the PDF",
    3: "Extract hyperlinks and URLs",
    4: "Extract tables and tabular data",
    5: "Extract metadata: title, author, subject",
    6: "Extract bookmarks and the table of contents",
    7: "Extract text coordinates, bounding boxes and positions",
    8: "Extract vector graphics and drawing information",
    9: "Extract annotations, comments and highlights",
    10: "Generate PDF reports and invoices",
    11: "Add, remove, split and merge pages",
    12: "Crop pages and adjust the visible area",
    13: "Add text or image watermarks",
    14: "Extract selected pages",
    15: "Rotate individual pages",
    16: "Combine selected pages from several PDFs",
    17: "Convert to TXT, DOCX, Excel, CSV, HTML and images",
    18: "Apply security settings and restrict copying",
    19: "OCR printed and handwritten text from scans",
    20: "Read receipts/invoices, tables → Excel, fill forms, compress",
}

LIBRARIES = [
    # key, display name, pip name, required by the brief, what it does here
    ("pymupdf", "PyMuPDF", "pymupdf", True, "The workhorse. Renders every page preview; reads text with positions, images, links, drawings, annotations, fonts and tables; inserts pages, stamps text and images, redacts, fills form widgets and compresses."),
    ("pypdf", "pypdf", "pypdf", True, "Pure-Python page surgery: merge, split, extract, rotate, crop boxes, metadata, outlines, form fields, AES-256 encryption with permission flags."),
    ("pdfplumber", "pdfplumber", "pdfplumber", True, "Character-precise layout reading. The main table finder, the alternative text and coordinate engine, and an independent cross-check for links, images and drawings."),
    ("reportlab", "ReportLab", "reportlab", True, "Draws new PDFs from code: the invoice (platypus tables and paragraphs), the transparent text-watermark stamp and the sample documents and fillable form."),
    ("fpdf2", "fpdf2", "fpdf2", True, "A lighter PDF writer: the document report with its bar chart, and the second invoice engine."),
    ("pandas", "pandas", "pandas", True, "Turns raw cell grids into tidy DataFrames (header detection, numeric columns) and writes every CSV and Excel sheet."),
    ("openpyxl", "openpyxl", "openpyxl", True, "Styles the Excel output: coloured headers, zebra rows, column widths, frozen header row, filters and an index sheet with links."),
    ("pytesseract", "pytesseract", "pytesseract", True, "Drives the Tesseract engine: printed-text OCR with word boxes and confidence, searchable-PDF text layers, and reading scanned receipts."),
    ("opencv", "OpenCV", "opencv-python", True, "Cleans scans before OCR (greyscale, deskew, denoise, threshold), splits handwriting into lines, draws OCR boxes and finds visual changes when comparing PDFs."),
    ("pdf2docx", "pdf2docx", "pdf2docx", True, "Rebuilds the page layout — paragraphs, tables, images — as an editable Word document."),
    ("pillow", "Pillow", "pillow", True, "Image plumbing: gallery thumbnails, PNG/JPEG/WEBP/TIFF encoding, watermark opacity and images-to-PDF."),
    ("transformers", "Transformers · TrOCR", "transformers", False, "Runs Microsoft's TrOCR handwriting model (on the GPU through torch) to read each handwritten line."),
    ("pymupdf4llm", "pymupdf4llm", "pymupdf4llm", False, "Markdown export that keeps headings, lists, bold text and tables."),
    ("python-docx", "python-docx", "python-docx", False, "Opens the converted Word file back up to count paragraphs, tables and images."),
    ("stdlib", "Python standard library", None, False, "re for receipt fields and plain-text URLs, difflib for comparing PDFs, zipfile for bundles."),
]
LIB_KEYS = {k for k, *_ in LIBRARIES}

P_PAGES = {"key": "pages", "type": "pages", "label": "Pages", "default": "all", "help": "e.g. 1-3, 5, 8-, odd, even, last"}


def seg(key, label, options, default=None, **kw):
    return {"key": key, "type": "segmented", "label": label, "options": options, "default": default if default is not None else options[0][0], **kw}


TOOLS = [
    # ---------------------------------------------------------------- Extract (cyan plate)
    dict(id="extract_text", name="Extract text", plate="extract", reqs=[1], libs=["pymupdf", "pdfplumber", "pypdf"], fn=extract.extract_text,
         blurb="Page by page or the whole document, with three engines to compare.",
         params=[seg("engine", "Engine", [["pymupdf", "PyMuPDF"], ["pdfplumber", "pdfplumber"], ["pypdf", "pypdf"], ["compare", "Compare all 3"]]),
                 seg("mode", "Show", [["pages", "Page by page"], ["whole", "Whole document"]]), P_PAGES,
                 {"key": "layout", "type": "toggle", "label": "Keep layout spacing", "default": False, "show_if": {"engine": ["pdfplumber", "pypdf", "compare"]}}]),
    dict(id="extract_images", name="Extract images", plate="extract", reqs=[2], libs=["pymupdf", "pillow", "pdfplumber"], fn=extract.extract_images,
         blurb="Pull every embedded picture out in its original format.",
         params=[P_PAGES, {"key": "min_size", "type": "number", "label": "Skip images smaller than (px)", "default": 16, "min": 0, "max": 2000}]),
    dict(id="extract_links", name="Extract links", plate="extract", reqs=[3], libs=["pymupdf", "stdlib", "pdfplumber", "pandas"], fn=extract.extract_links,
         blurb="Clickable links, jumps between pages, and addresses typed as plain text.", params=[P_PAGES]),
    dict(id="extract_tables", name="Extract tables", plate="extract", reqs=[4], libs=["pdfplumber", "pymupdf", "pandas", "openpyxl"], fn=extract.extract_tables,
         blurb="Find tables, preview them, download as Excel or CSV.",
         params=[seg("engine", "Engine", [["pdfplumber", "pdfplumber"], ["pymupdf", "PyMuPDF"], ["both", "Both"]]), P_PAGES]),
    dict(id="metadata", name="Metadata", plate="extract", reqs=[5], libs=["pymupdf", "pypdf"], fn=extract.metadata,
         blurb="Title, author, subject, dates, producer, version, permissions.", params=[]),
    dict(id="edit_metadata", name="Edit metadata", plate="extract", reqs=[5], extra=True, libs=["pypdf", "pymupdf"], fn=extract.edit_metadata,
         blurb="Rewrite title, author, subject and keywords.", prefill="docinfo",
         params=[{"key": "title", "type": "text", "label": "Title"}, {"key": "author", "type": "text", "label": "Author"},
                 {"key": "subject", "type": "text", "label": "Subject"}, {"key": "keywords", "type": "text", "label": "Keywords"},
                 {"key": "creator", "type": "text", "label": "Creator app"}]),
    dict(id="toc", name="Bookmarks & contents", plate="extract", reqs=[6], libs=["pymupdf", "pypdf"], fn=extract.toc,
         blurb="The outline tree with levels and target pages.", params=[]),
    dict(id="auto_bookmarks", name="Auto-bookmarks", plate="extract", reqs=[6], extra=True, libs=["pymupdf"], fn=extract.auto_bookmarks,
         blurb="Build a clickable outline from the headings' font sizes.", params=[]),
    dict(id="coords", name="Text positions", plate="extract", reqs=[7], libs=["pymupdf", "pdfplumber", "pandas"], fn=extract.coords,
         blurb="Bounding boxes for words, lines, blocks or single characters.",
         params=[seg("level", "Detail", [["words", "Words"], ["lines", "Lines"], ["blocks", "Blocks"], ["chars", "Characters"]]),
                 seg("engine", "Engine", [["pymupdf", "PyMuPDF"], ["pdfplumber", "pdfplumber"]]),
                 {**P_PAGES, "default": "1"}]),
    dict(id="vectors", name="Vector graphics", plate="extract", reqs=[8], libs=["pymupdf", "pdfplumber", "pandas"], fn=extract.vectors,
         blurb="Lines, curves, rectangles and colours of every drawing; export as SVG.", params=[P_PAGES]),
    dict(id="annotations", name="Annotations", plate="extract", reqs=[9], libs=["pymupdf", "pypdf", "pandas"], fn=extract.annotations,
         blurb="Comments, highlights (with the text under them), notes and shapes.", params=[P_PAGES]),
    dict(id="fonts", name="Fonts", plate="extract", reqs=[], extra=True, libs=["pymupdf", "pdfplumber"], fn=extract.fonts,
         blurb="Which fonts are used, embedded or subset, and how much text each sets.", params=[]),
    dict(id="search_highlight", name="Find & highlight", plate="extract", reqs=[], extra=True, libs=["pymupdf"], fn=extract.search_highlight,
         blurb="Search the text and mark every match with a highlight.",
         params=[{"key": "query", "type": "text", "label": "Find", "placeholder": "word or phrase", "required": True},
                 {"key": "color", "type": "color", "label": "Highlight colour", "default": "#ffd400"}]),
    # ---------------------------------------------------------------- Pages (magenta plate)
    dict(id="organize", name="Organise pages", plate="pages", reqs=[11, 15], libs=["pypdf"], fn=pages.organize,
         blurb="Drag to reorder, turn single pages, drop the ones you don't need.",
         params=[{"key": "plan", "type": "organizer", "label": "Pages"}]),
    dict(id="add_pages", name="Add pages", plate="pages", reqs=[11], libs=["pymupdf"], fn=pages.add_pages,
         blurb="Insert blank pages or pages from another PDF anywhere.",
         params=[seg("source", "Insert", [["blank", "Blank pages"], ["other", "Pages from another PDF"]]),
                 {"key": "after", "type": "number", "label": "After page (0 = at the start)", "default": 1, "min": 0},
                 {"key": "count", "type": "number", "label": "How many", "default": 1, "min": 1, "max": 50, "show_if": {"source": "blank"}},
                 {"key": "other", "type": "file", "label": "Take pages from", "show_if": {"source": "other"}},
                 {"key": "other_pages", "type": "text", "label": "Which pages of it", "default": "all", "show_if": {"source": "other"}}]),
    dict(id="remove_pages", name="Remove pages", plate="pages", reqs=[11], libs=["pypdf"], fn=pages.remove_pages,
         blurb="Delete the pages you pick.", params=[{**P_PAGES, "default": "", "label": "Pages to remove", "required": True}]),
    dict(id="split", name="Split", plate="pages", reqs=[11], libs=["pypdf", "pymupdf"], fn=pages.split,
         blurb="Every N pages, at ranges you type, or at each chapter bookmark.",
         params=[seg("mode", "Split", [["every", "Every N pages"], ["ranges", "By ranges"], ["bookmarks", "At chapters"]]),
                 {"key": "every", "type": "number", "label": "Pages per part", "default": 1, "min": 1, "show_if": {"mode": "every"}},
                 {"key": "ranges", "type": "text", "label": "Ranges, separated by ;", "placeholder": "1-3; 4-6; 7-", "show_if": {"mode": "ranges"}}]),
    dict(id="merge", name="Merge", plate="pages", reqs=[11], libs=["pypdf"], fn=pages.merge, input="none",
         blurb="Join whole PDFs in the order you set, with a bookmark per file.",
         params=[{"key": "files", "type": "files", "label": "Files, in order"}, {"key": "bookmarks", "type": "toggle", "label": "Bookmark each file", "default": True}]),
    dict(id="extract_pages", name="Extract pages", plate="pages", reqs=[14], libs=["pypdf"], fn=pages.extract_pages,
         blurb="Copy the pages you pick into a new PDF, in the order you type.",
         params=[{**P_PAGES, "default": "", "label": "Pages to keep", "required": True}]),
    dict(id="rotate", name="Rotate pages", plate="pages", reqs=[15], libs=["pypdf"], fn=pages.rotate,
         blurb="Turn individual pages by 90°, 180° or 270°.",
         params=[seg("angle", "Turn", [["90", "90° right"], ["180", "180°"], ["270", "90° left"]]), {**P_PAGES, "default": "1"}]),
    dict(id="combine", name="Combine selected pages", plate="pages", reqs=[16], libs=["pypdf"], fn=pages.combine, input="none",
         blurb="Build one PDF from chosen pages of several files.",
         params=[{"key": "picks", "type": "picks", "label": "Pick pages"}]),
    dict(id="crop", name="Crop", plate="pages", reqs=[12], libs=["pypdf", "pymupdf"], fn=pages.crop,
         blurb="Trim margins by percent, or auto-crop to the content.",
         params=[seg("mode", "Crop", [["margins", "By margins"], ["auto", "Auto: trim white space"]]),
                 {"key": "margins", "type": "margins", "label": "Margins (%)", "show_if": {"mode": "margins"}},
                 {"key": "padding", "type": "number", "label": "Padding around content (pt)", "default": 12, "min": 0, "max": 100, "show_if": {"mode": "auto"}},
                 P_PAGES]),
    dict(id="watermark", name="Watermark", plate="pages", reqs=[13], libs=["reportlab", "pypdf", "pymupdf", "pillow"], fn=pages.watermark,
         blurb="Transparent text or a logo, centred, tiled or in the footer.",
         params=[seg("kind", "Watermark", [["text", "Text"], ["image", "Image"]]),
                 {"key": "text", "type": "text", "label": "Text", "default": "CONFIDENTIAL", "show_if": {"kind": "text"}},
                 {"key": "image", "type": "image", "label": "Image (PNG with transparency works best)", "show_if": {"kind": "image"}},
                 {"key": "size", "type": "range", "label": "Font size", "default": 60, "min": 12, "max": 160, "unit": "pt", "show_if": {"kind": "text"}},
                 {"key": "angle", "type": "range", "label": "Angle", "default": 45, "min": -90, "max": 90, "unit": "°", "show_if": {"kind": "text"}},
                 {"key": "color", "type": "color", "label": "Colour", "default": "#e6007e", "show_if": {"kind": "text"}},
                 {"key": "scale", "type": "range", "label": "Width of page", "default": 40, "min": 5, "max": 100, "unit": "%", "show_if": {"kind": "image"}},
                 {"key": "opacity", "type": "range", "label": "Opacity", "default": 18, "min": 3, "max": 100, "unit": "%"},
                 seg("layout", "Placement", [["center", "Centre"], ["tile", "Tiled"], ["footer", "Footer"]]),
                 seg("layer", "Layer", [["over", "Over content"], ["under", "Under content"]]), P_PAGES]),
    dict(id="page_numbers", name="Page numbers", plate="pages", reqs=[], extra=True, libs=["pymupdf"], fn=pages.page_numbers,
         blurb="Stamp “Page n of N” and an optional header line.",
         params=[{"key": "format", "type": "text", "label": "Format", "default": "Page {n} of {total}"},
                 {"key": "position", "type": "select", "label": "Position", "default": "bottom-center",
                  "options": [["bottom-center", "Bottom centre"], ["bottom-right", "Bottom right"], ["bottom-left", "Bottom left"], ["top-center", "Top centre"], ["top-right", "Top right"]]},
                 {"key": "start", "type": "number", "label": "Start at", "default": 1, "min": 0},
                 {"key": "size", "type": "number", "label": "Size (pt)", "default": 10, "min": 6, "max": 36},
                 {"key": "header", "type": "text", "label": "Header text (optional)"},
                 {"key": "color", "type": "color", "label": "Colour", "default": "#14161f"}, P_PAGES]),
    dict(id="redact", name="Redact", plate="pages", reqs=[], extra=True, libs=["pymupdf", "stdlib"], fn=pages.redact,
         blurb="Black out words or patterns — the text is removed, not just covered.",
         params=[{"key": "terms", "type": "textarea", "label": "Words to remove (one per line)"},
                 {"key": "emails", "type": "toggle", "label": "Every e-mail address", "default": False},
                 {"key": "phones", "type": "toggle", "label": "Every phone number", "default": False},
                 {"key": "money", "type": "toggle", "label": "Every amount of money", "default": False}]),
    # ---------------------------------------------------------------- Create & convert (yellow plate)
    dict(id="invoice", name="Make an invoice", plate="create", reqs=[10], libs=["reportlab", "fpdf2"], fn=generate.invoice, input="none",
         blurb="Fill in the details; ReportLab or fpdf2 draws the PDF.",
         params=[seg("engine", "Draw with", [["reportlab", "ReportLab"], ["fpdf2", "fpdf2"]]),
                 {"key": "seller", "type": "text", "label": "From", "default": "Kernels Studio"},
                 {"key": "seller_addr", "type": "textarea", "label": "Your address", "default": "2nd Floor, Innovation Block\nCoimbatore 641112\nhello@kernels.example"},
                 {"key": "buyer", "type": "text", "label": "Bill to", "default": "Riverside Community Garden"},
                 {"key": "buyer_addr", "type": "textarea", "label": "Their address", "default": "14 Canal Road\nCoimbatore 641002"},
                 {"key": "number", "type": "text", "label": "Invoice number", "default": "INV-2026-0142"},
                 {"key": "date", "type": "text", "label": "Date", "default": "09 Dec 2026"},
                 {"key": "due", "type": "text", "label": "Due", "default": "24 Dec 2026"},
                 {"key": "currency", "type": "select", "label": "Currency", "default": "₹", "options": [["₹", "₹ Rupee"], ["$", "$ Dollar"], ["€", "€ Euro"], ["£", "£ Pound"]]},
                 {"key": "tax", "type": "number", "label": "Tax %", "default": 18, "min": 0, "max": 100, "step": 0.5},
                 {"key": "discount", "type": "number", "label": "Discount (amount)", "default": 0, "min": 0},
                 {"key": "items", "type": "items", "label": "Line items", "default": [
                     {"desc": "Soil-moisture sensor kit", "qty": 4, "price": 1850},
                     {"desc": "Drip irrigation setup (labour, hours)", "qty": 6, "price": 450},
                     {"desc": "Season dashboard subscription", "qty": 1, "price": 2400}]},
                 {"key": "notes", "type": "textarea", "label": "Notes", "default": "Pay by UPI or bank transfer within 15 days. Thank you!"}]),
    dict(id="report", name="Document report", plate="create", reqs=[10], libs=["fpdf2", "pymupdf"], fn=generate.report,
         blurb="An fpdf2 report about this PDF: facts, words per page, top words, outline.",
         params=[{"key": "title", "type": "text", "label": "Report title (optional)"}, {"key": "author", "type": "text", "label": "Prepared by", "default": "PDF Press"}]),
    dict(id="convert", name="Convert", plate="create", reqs=[17], libs=["pymupdf", "pdf2docx", "python-docx", "pdfplumber", "pandas", "openpyxl", "pillow", "pymupdf4llm"], fn=convert.convert,
         blurb="TXT, Word, Excel, CSV, HTML, Markdown, PNG, JPG, WEBP, TIFF or SVG.",
         params=[{"key": "format", "type": "formats", "label": "Convert to", "default": "docx",
                  "options": [["txt", "TXT", "pymupdf"], ["docx", "DOCX", "pdf2docx"], ["xlsx", "Excel", "pandas + openpyxl"], ["csv", "CSV", "pandas"],
                              ["html", "HTML", "pymupdf"], ["md", "Markdown", "pymupdf4llm"], ["png", "PNG", "pillow"], ["jpg", "JPG", "pillow"],
                              ["webp", "WEBP", "pillow"], ["tiff", "TIFF", "pillow"], ["svg", "SVG", "pymupdf"]]},
                 {"key": "dpi", "type": "range", "label": "Resolution", "default": 150, "min": 50, "max": 400, "unit": " dpi", "show_if": {"format": ["png", "jpg", "webp", "tiff"]}},
                 P_PAGES]),
    dict(id="images_to_pdf", name="Images to PDF", plate="create", reqs=[], extra=True, libs=["pillow"], fn=pages.images_to_pdf, input="none",
         blurb="Turn photos or scans on the shelf into one PDF.",
         params=[{"key": "images", "type": "images", "label": "Images, in order"},
                 seg("page", "Page size", [["a4", "A4, centred"], ["fit", "Same as image"]])]),
    # ---------------------------------------------------------------- Secure & smart (key plate)
    dict(id="protect", name="Protect & restrict", plate="smart", reqs=[18], libs=["pypdf", "pymupdf"], fn=secure.protect,
         blurb="Encrypt, set passwords, block copying, editing or printing.",
         params=[{"key": "user_password", "type": "password", "label": "Password to open (optional)"},
                 {"key": "owner_password", "type": "password", "label": "Owner password (blank = generate one)"},
                 {"key": "algorithm", "type": "select", "label": "Encryption", "default": "AES-256", "options": [["AES-256", "AES-256 (strongest)"], ["AES-128", "AES-128"], ["RC4-128", "RC4-128 (old viewers)"]]},
                 {"key": "print", "type": "toggle", "label": "Allow printing", "default": True},
                 {"key": "print_hq", "type": "toggle", "label": "Allow high-quality printing", "default": True},
                 {"key": "copy", "type": "toggle", "label": "Allow copying text and images", "default": False},
                 {"key": "accessibility", "type": "toggle", "label": "Allow screen readers", "default": True},
                 {"key": "modify", "type": "toggle", "label": "Allow editing", "default": False},
                 {"key": "annotate", "type": "toggle", "label": "Allow comments", "default": False},
                 {"key": "forms", "type": "toggle", "label": "Allow filling forms", "default": False},
                 {"key": "assemble", "type": "toggle", "label": "Allow page changes", "default": False}]),
    dict(id="unlock", name="Unlock PDF", plate="smart", reqs=[18], libs=["pypdf"], fn=secure.unlock, locked_ok=True,
         blurb="Remove the password from a PDF you can open.",
         params=[{"key": "password", "type": "password", "label": "Password (blank if it opens without one)"}]),
    dict(id="ocr", name="OCR: read scans", plate="smart", reqs=[19], libs=["pymupdf", "opencv", "pytesseract", "transformers", "pillow"], fn=ocr.ocr,
         blurb="Printed text with Tesseract, handwriting with TrOCR; makes a searchable PDF.",
         params=[seg("engine", "Text is", [["auto", "Auto-detect"], ["printed", "Printed"], ["handwritten", "Handwritten"], ["both", "Run both"]]),
                 {**P_PAGES, "default": "1-3"},
                 seg("dpi", "Scan resolution", [["200", "200 dpi"], ["300", "300 dpi"], ["400", "400 dpi"]], "300"),
                 {"key": "deskew", "type": "toggle", "label": "Straighten tilted pages", "default": True},
                 {"key": "clean", "type": "toggle", "label": "Remove speckle and binarise", "default": True},
                 {"key": "searchable", "type": "toggle", "label": "Also make a searchable PDF", "default": True}]),
    dict(id="receipt", name="Read receipt / invoice", plate="smart", reqs=[20], libs=["pymupdf", "pdfplumber", "pytesseract", "opencv", "stdlib", "pandas", "openpyxl"], fn=smart.receipt,
         blurb="Vendor, number, dates, tax, total and line items — from text or scans.", params=[{**P_PAGES}]),
    dict(id="tables_excel", name="Tables → Excel", plate="smart", reqs=[20], libs=["pdfplumber", "pymupdf", "pandas", "openpyxl"], fn=smart.tables_excel,
         blurb="A styled workbook: one sheet per table, or all stacked.",
         params=[seg("engine", "Engine", [["pdfplumber", "pdfplumber"], ["pymupdf", "PyMuPDF"], ["both", "Both"]]),
                 seg("layout", "Sheets", [["each", "One per table"], ["one", "All on one sheet"]]), P_PAGES]),
    dict(id="fill_form", name="Fill a form", plate="smart", reqs=[20], libs=["pypdf", "pymupdf"], fn=smart.fill_form,
         blurb="Type into the PDF's own fields, optionally flatten.",
         params=[{"key": "values", "type": "fields", "label": "Fields"}, {"key": "flatten", "type": "toggle", "label": "Flatten (make fields permanent text)", "default": False}]),
    dict(id="compress", name="Compress", plate="smart", reqs=[20], libs=["pymupdf", "pypdf"], fn=smart.compress,
         blurb="Shrink the file: clean structure, recompress streams, downsample images.",
         params=[seg("level", "Level", [["lossless", "Lossless"], ["balanced", "Balanced · 150 dpi"], ["strong", "Strong · 96 dpi"]], "balanced")]),
    dict(id="compare", name="Compare two PDFs", plate="smart", reqs=[], extra=True, libs=["pymupdf", "stdlib", "opencv"], fn=pages.compare,
         blurb="Changed lines and changed regions, boxed on the page.",
         params=[{"key": "other", "type": "file", "label": "Compare with"}]),
]
TOOL_MAP = {t["id"]: t for t in TOOLS}
for _t in TOOLS:
    _t.setdefault("input", "pdf")
    _t.setdefault("extra", False)
    assert set(_t["libs"]) <= LIB_KEYS, _t["id"]

PLATES = [
    {"id": "extract", "name": "Extract", "ink": "cyan", "line": "Read what's inside"},
    {"id": "pages", "name": "Pages", "ink": "magenta", "line": "Cut, turn, stamp, rearrange"},
    {"id": "create", "name": "Create & convert", "ink": "yellow", "line": "Make new files"},
    {"id": "smart", "name": "Secure & smart", "ink": "key", "line": "Lock, read scans, fill, shrink"},
]


def lib_versions() -> dict:
    out = {}
    for key, _, pip, *_ in LIBRARIES:
        if not pip:
            import sys

            out[key] = sys.version.split()[0]
            continue
        try:
            out[key] = metadata.version(pip)
        except metadata.PackageNotFoundError:
            out[key] = None
    return out


def public_tools() -> list[dict]:
    return [{k: v for k, v in t.items() if k != "fn"} for t in TOOLS]


def libraries() -> list[dict]:
    vers = lib_versions()
    used = {k: [t["id"] for t in TOOLS if k in t["libs"]] for k, *_ in LIBRARIES}
    reqs = {k: sorted({r for t in TOOLS if k in t["libs"] for r in t["reqs"]}) for k, *_ in LIBRARIES}
    return [{"key": k, "name": n, "pip": pip, "required": req, "role": role, "version": vers.get(k), "tools": used[k], "reqs": reqs[k]}
            for k, n, pip, req, role in LIBRARIES]


def requirements() -> list[dict]:
    return [{"n": n, "text": txt, "tools": [t["id"] for t in TOOLS if n in t["reqs"]],
             "libs": sorted({l for t in TOOLS if n in t["reqs"] for l in t["libs"]}, key=[k for k, *_ in LIBRARIES].index)}
            for n, txt in REQUIREMENTS.items()]
