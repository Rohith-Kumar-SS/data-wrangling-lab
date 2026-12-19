# Data Wrangling Lab

One WHO life-expectancy dataset (4,656 records, 194 countries, 1990 / 2000 / 2012)
stored three ways, five Python scripts that read it, and **Wrangle Lab**: a local web
page with a Python backend that parses, checks, tidies and explores the data live.

## What's here

| Path | What it is |
|---|---|
| `data-text.csv`, `data-text.json`, `data-text.xml` | The same WHO Global Health Observatory export in three formats |
| `import_csv_data.py` | Reads the CSV with `csv.reader` (each row is a list of strings) |
| `import_csv_dict_data.py` | Reads the CSV with `csv.DictReader` (each row is a dict) |
| `import_json_data.py` | Reads the JSON with `json.loads` (numbers stay numbers) |
| `import_xml_data.py` | Reads the XML with `ElementTree` (values stay as codes like `AND`, `BTSX`) |
| `import_with_pandas.py` | Loads all three files into pandas DataFrames |
| `webapp/` | Wrangle Lab: FastAPI backend (`server.py`, `wrangle.py`) and the page (`static/`) |
| `DataWranglingLab.bat` | Starts the web app on Windows |
| `pdf-press/` | PDF Press: a local PDF workbench covering the 20 PDF-library tasks (PyMuPDF, pypdf, pdfplumber, OCR and more). See [pdf-press/README.md](pdf-press/README.md) |
| `sift/` | Sift: a local web scraper. Give it any address and it extracts text, links, images, colours, fonts, CSS, the DOM tree, five-parser comparison, structured data and more, or crawls a whole site (BeautifulSoup, lxml, selectolax, trafilatura, Playwright). See [sift/README.md](sift/README.md) |

## Run the web app

```
python -m pip install fastapi uvicorn pandas lxml
python webapp/server.py
```

Then open http://127.0.0.1:8470 (on Windows you can double-click `DataWranglingLab.bat`).

The page shows one record in all three files side by side, runs each script for real,
checks that the three files hold identical data (4,656 / 4,656), profiles and tidies the
columns with pandas, and lets you filter, compare countries and export slices.
See [webapp/README.md](webapp/README.md) for the details. Tests: `cd webapp && python -m pytest -q tests`.

## Two things to know about the scripts

- `import_with_pandas.py` fails on pandas 3.x at `pd.read_xml`, because `stylesheet=`
  no longer accepts raw bytes. Use `stylesheet=io.BytesIO(xsl)` (and `import io`).
- The scripts call `open()` without `encoding=`. On Windows that uses cp1252, so the UTF-8
  files print "CÃ´te d'Ivoire" instead of "Côte d'Ivoire". Pass `encoding='utf-8'`.

## Data source

World Health Organization, Global Health Observatory (export created 27 Oct 2014).
© World Health Organization. Any use of the data should acknowledge WHO as the source.
