# PDF Press

A local web workbench for PDFs. Drop in any PDF (or image), pick a tool, and every result shows the library calls that produced it. A separate **Press log** page records every job, which library did each step, and how the 20 tasks in the brief are covered.

Powered by **Kernels**.

## Run it

Double-click `PDFPress.bat`, or:

```powershell
.venv\Scripts\python.exe -m app.server --port 8590
```

- Workbench: http://127.0.0.1:8590
- Press log: http://127.0.0.1:8590/log
- API docs: http://127.0.0.1:8590/api/docs

Everything runs on this machine. Uploads and outputs live in `workspace/` (delete it to start clean).

## Setup on a new machine

```powershell
python -m venv --system-site-packages .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
winget install --id UB-Mannheim.TesseractOCR
.venv\Scripts\python.exe samples\make_samples.py
```

The TrOCR handwriting model (`microsoft/trocr-base-handwritten`, about 1.3 GB) downloads into `models/hub` the first time handwriting OCR runs. It uses the GPU when one is available.

## The 20 tasks and the tools that do them

| # | Task | Tool(s) | Libraries |
|---|------|---------|-----------|
| 1 | Text, page-wise and whole document | Extract text | PyMuPDF, pdfplumber, pypdf |
| 2 | Embedded images | Extract images | PyMuPDF, Pillow, pdfplumber |
| 3 | Hyperlinks and URLs | Extract links | PyMuPDF, pdfplumber, pandas |
| 4 | Tables | Extract tables | pdfplumber, PyMuPDF, pandas, openpyxl |
| 5 | Metadata (title, author, subject) | Metadata, Edit metadata | PyMuPDF, pypdf |
| 6 | Bookmarks / table of contents | Bookmarks & contents, Auto-bookmarks | PyMuPDF, pypdf |
| 7 | Text coordinates / bounding boxes | Text positions | PyMuPDF, pdfplumber, pandas |
| 8 | Vector graphics / drawings | Vector graphics | PyMuPDF, pdfplumber |
| 9 | Annotations, comments, highlights | Annotations | PyMuPDF, pypdf |
| 10 | Generate reports and invoices | Make an invoice, Document report | reportlab, fpdf2 |
| 11 | Add, remove, split, merge pages | Organise pages, Add pages, Remove pages, Split, Merge | pypdf, PyMuPDF |
| 12 | Crop / visible area | Crop | pypdf, PyMuPDF |
| 13 | Text or image watermarks | Watermark | reportlab, pypdf, PyMuPDF, Pillow |
| 14 | Extract selected pages | Extract pages | pypdf |
| 15 | Rotate individual pages | Rotate pages, Organise pages | pypdf |
| 16 | Combine pages from several PDFs | Combine selected pages | pypdf |
| 17 | Convert to TXT, DOCX, Excel, CSV, HTML, images | Convert | PyMuPDF, pdf2docx, pandas, openpyxl, Pillow (+ Markdown, SVG) |
| 18 | Security settings, restrict copying | Protect & restrict, Unlock PDF | pypdf, PyMuPDF |
| 19 | OCR, printed and handwritten | OCR: read scans | OpenCV, pytesseract, TrOCR (transformers), PyMuPDF |
| 20 | Receipts/invoices, tables to Excel, fill forms, compress | Read receipt / invoice, Tables → Excel, Fill a form, Compress | pdfplumber, pytesseract, OpenCV, pandas, openpyxl, PyMuPDF, pypdf |

Extra tools: Fonts, Find & highlight, Page numbers, Redact, Images to PDF, Compare two PDFs.

## Sample files

`samples/pdfs` holds a 7-page field report (text, tables, images, vector charts, links, bookmarks, annotations), a scanned letter, a handwritten note, a scanned receipt, a GST invoice and a fillable form. The sample chips on the workbench put them on the shelf.

## Tests

```powershell
.venv\Scripts\python.exe -m pytest tests -q
```

The suite runs all 52 self-test jobs against the samples in a temporary workspace (about 2–3 minutes; the first handwriting job loads TrOCR). The same jobs run from the **Run the self-test** button on the Press log page.

## Layout

```
app/
  core.py       shelf, jobs, page ranges, the trace that records each library call
  registry.py   the 20 tasks, libraries and tool definitions (drive the UI forms)
  runner.py     runs a tool, writes the log, self-test
  server.py     FastAPI routes
  ops/          extract, pages, generate, convert, secure, ocr, smart
static/         index.html (workbench), log.html (Press log), css, js, Kernels logos
samples/        make_samples.py and the sample PDFs
tests/          pytest suite
```
