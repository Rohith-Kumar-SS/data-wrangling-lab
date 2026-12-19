# Sift

Local web scraper by Kernels. Paste any address; Sift pulls the page apart: text, headings, tables,
lists, forms, links, images, media, colours, fonts, CSS, the DOM tree (outline + graph), five-parser
comparison, CSS/XPath/regex/parsel query, meta and social previews, structured data, technologies,
contacts, headers, security, scripts, network requests, robots/sitemap/well-known files and an audit.
"Whole site" crawls up to 300 pages and maps them.

## Set up (once)

```
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

"Render JavaScript" drives an installed Chrome or Edge through Playwright. With neither,
run `.venv\Scripts\python.exe -m playwright install chromium`.

## Run

Double-click `Sift.bat`, or:

```
.venv\Scripts\python.exe run.py --open      # http://127.0.0.1:8620
```

"Render JavaScript" uses Playwright with the installed Chrome (falls back to Edge).

## Tests

```
.venv\Scripts\python.exe -m pytest tests -q
```

Scans are kept in `data/scans/` (last 80) and crawls in `data/crawls/`.
