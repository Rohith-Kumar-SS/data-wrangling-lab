"""Local web server for the Data Wrangling page.

Run:  python server.py            (then open http://127.0.0.1:8470)
      python server.py --port 9000 --no-browser

Every /api/... endpoint below calls one function in wrangle.py, so all the
parsing, checking and number-crunching happens in Python on this machine.
The page in ./static only draws what these endpoints return.
"""
from __future__ import annotations

import argparse
import threading
import time
import webbrowser
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from wrangle import SCRIPTS, Store

HERE = Path(__file__).resolve().parent
STATIC = HERE / "static"

app = FastAPI(title="Wrangle Lab API", version="1.0",
              description="Reads the WHO life-expectancy files in CSV, JSON and XML and serves them to the page.")
STORE: Store | None = None
STARTED = time.time()
CALLS = {"count": 0}


def store() -> Store:
    global STORE
    if STORE is None:
        STORE = Store()
    return STORE


def _codes(v: str | None) -> list[str]:
    return [x for x in (v or "").split(",") if x]


@app.middleware("http")
async def count_calls(request, call_next):
    if request.url.path.startswith("/api/"):
        CALLS["count"] += 1
    response = await call_next(request)
    # API answers are always fresh; page files are revalidated so edits show up on reload
    response.headers["Cache-Control"] = "no-store" if request.url.path.startswith("/api/") else "no-cache"
    return response


@app.exception_handler(KeyError)
async def not_found(_, exc: KeyError):
    return JSONResponse(status_code=404, content={"detail": f"Not found: {exc.args[0] if exc.args else ''}"})


@app.exception_handler(ValueError)
async def bad_value(_, exc: ValueError):
    return JSONResponse(status_code=400, content={"detail": str(exc)})


@app.get("/api/health")
def health():
    h = store().health()
    h["uptime_s"] = round(time.time() - STARTED)
    h["api_calls"] = CALLS["count"]
    return h


@app.get("/api/overview")
def overview():
    return store().overview()


@app.get("/api/files/{fmt}")
def file_preview(fmt: str, start: int = 0, lines: int = Query(40, ge=1, le=400)):
    return store().file_preview(fmt, start, lines)


@app.get("/api/rosetta")
def rosetta(iso3: str | None = None, year: int | None = None, sex: str | None = None,
            gho: str | None = None, index: int | None = None):
    return store().rosetta(iso3=iso3, year=year, sex=sex, gho=gho, index=index)


@app.get("/api/scripts")
def scripts():
    return store().scripts()


@app.post("/api/scripts/{name}/run")
def run_script(name: str):
    if name not in SCRIPTS:
        raise HTTPException(404, f"Unknown script '{name}'")
    return store().run_script(name)


@app.get("/api/inspect/{method}")
def inspect(method: str, n: int = Query(3, ge=1, le=10)):
    return store().inspect(method, n)


@app.get("/api/verify")
def verify():
    return store().verify()


@app.get("/api/quality")
def quality():
    return store().quality()


@app.get("/api/explore")
def explore(gho: str = "WHOSIS_000001", year: int = 2012, sex: str = "BTSX",
            regions: str = "", incomes: str = "", q: str = ""):
    return store().explore(gho, year, sex, _codes(regions), _codes(incomes), q.strip())


@app.get("/api/export")
def export(fmt: str = "csv", gho: str = "WHOSIS_000001", year: int = 2012, sex: str = "BTSX",
           regions: str = "", incomes: str = "", q: str = ""):
    body, media = store().export(fmt, gho, year, sex, _codes(regions), _codes(incomes), q.strip())
    name = f"life_expectancy_{gho}_{year}_{sex}.{fmt}"
    return Response(body, media_type=media + "; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


@app.get("/api/export/tidy")
def export_tidy(shape: str = Query("long", pattern="^(long|wide)$")):
    body = store().export_tidy(shape)
    return Response(body, media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="life_expectancy_tidy_{shape}.csv"'})


@app.get("/api/country/{iso3}")
def country(iso3: str):
    return store().country(iso3)


@app.get("/api/insights")
def insights():
    return store().insights()


app.mount("/", StaticFiles(directory=STATIC, html=True), name="static")


def main():
    import uvicorn

    ap = argparse.ArgumentParser(description="Run the Wrangle Lab page locally.")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8470)
    ap.add_argument("--no-browser", action="store_true")
    args = ap.parse_args()
    s = store()
    print(f"Loaded {len(s.tidy):,} records from {s.dir} in {s.load_ms} ms")
    url = f"http://{args.host}:{args.port}"
    print(f"Wrangle Lab running at {url}  (Ctrl+C to stop)")
    if not args.no_browser:
        threading.Timer(1.2, lambda: webbrowser.open(url)).start()
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
