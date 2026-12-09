# Wrangle Lab

A local web page for the files in `D:\DataWrangling`: one WHO life-expectancy
dataset (4,656 records, 194 countries, 1990/2000/2012) saved as CSV, JSON and
XML, plus the five Python scripts that read it.

## Start it

Double-click `D:\DataWrangling\DataWranglingLab.bat`, or:

```
cd D:\DataWrangling\webapp
python server.py              # opens http://127.0.0.1:8470
python server.py --port 9000 --no-browser
```

Needs Python 3.10+ with `fastapi`, `uvicorn`, `pandas` and `lxml`
(`python -m pip install fastapi uvicorn pandas lxml`). Stop it with Ctrl+C or
by closing the window. API docs: http://127.0.0.1:8470/docs

## What is where

| File | Job |
|---|---|
| `wrangle.py` | All the data work: parses each format the way the scripts do, decodes XML codes from `<Metadata>`, compares the three files, profiles and tidies the columns, builds slices, stats and insights. |
| `server.py` | FastAPI app. Each `/api/...` URL calls one `wrangle.py` function and returns JSON. Also runs your scripts in a subprocess for the Run button. |
| `static/index.html`, `styles.css` | The page layout and look (light and dark). |
| `static/app.js` | Calls the API and fills in each section. |
| `static/charts.js` | Hand-written SVG charts (no libraries, works offline). |
| `tests/test_api.py` | `python -m pytest -q tests`: checks every endpoint against the real files. |

The original data files and scripts are only read, never changed.

## Things the page found in the scripts

- `import_with_pandas.py` crashes on pandas 3.x at `pd.read_xml`: `stylesheet=`
  no longer accepts raw bytes. Fix: `stylesheet=io.BytesIO(xsl)` plus `import io`.
- The `open()` calls have no `encoding=`, so on this Windows PC (cp1252) the
  UTF-8 files print "CÃ´te d'Ivoire" instead of "Côte d'Ivoire" (24 rows).
  Fix: `open('data-text.csv', encoding='utf-8')`.
