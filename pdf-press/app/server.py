"""PDF Press — FastAPI server. Run: python -m app.server   (http://127.0.0.1:8590)"""
from __future__ import annotations

import io
import mimetypes
import os
import shutil
import subprocess
from pathlib import Path

from fastapi import Body, FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from . import core
from .core import FILES, LOCK, LOG, OUT, ROOT, UserError, add_to_shelf, get_file, list_shelf, read_log
from .registry import PLATES, TOOL_MAP, libraries, public_tools, requirements
from .runner import SAMPLE_FILES, STATE, add_sample, execute, start_selftest

STATIC = ROOT / "static"
mimetypes.add_type("image/svg+xml", ".svg")
mimetypes.add_type("text/markdown; charset=utf-8", ".md")
mimetypes.add_type("image/webp", ".webp")

app = FastAPI(title="PDF Press", docs_url="/api/docs")


@app.exception_handler(UserError)
def _user_error(_: Request, e: UserError):
    return JSONResponse({"ok": False, "error": str(e)}, status_code=400)


@app.middleware("http")
async def _no_cache(request: Request, call_next):
    resp = await call_next(request)
    if request.url.path.startswith(("/static", "/api/meta")) or request.url.path in ("/", "/log"):
        resp.headers["Cache-Control"] = "no-cache"
    return resp


# ---------------------------------------------------------------- pages

@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


@app.get("/log")
def log_page():
    return FileResponse(STATIC / "log.html")


app.mount("/static", StaticFiles(directory=STATIC), name="static")


# ---------------------------------------------------------------- meta / status

def _status() -> dict:
    from .ops.ocr import tesseract_path, trocr_cached

    tess = tesseract_path()
    ver = None
    if tess:
        try:
            ver = subprocess.run([tess, "--version"], capture_output=True, text=True, timeout=10).stdout.split("\n")[0].replace("tesseract ", "")
        except Exception:
            ver = "?"
    gpu = None
    try:
        import torch

        gpu = torch.cuda.get_device_name(0) if torch.cuda.is_available() else None
    except Exception:
        pass
    return {"tesseract": ver, "trocr": trocr_cached(), "gpu": gpu}


@app.get("/api/meta")
def meta():
    return {"tools": public_tools(), "plates": PLATES, "libraries": libraries(), "requirements": requirements(),
            "samples": [{"id": k, "file": v[0], "label": v[1], "about": v[2]} for k, v in SAMPLE_FILES.items()], "status": _status()}


# ---------------------------------------------------------------- shelf

@app.get("/api/files")
def files():
    return list_shelf()


@app.post("/api/files")
async def upload(files: list[UploadFile] = File(...)):
    added, errors = [], []
    for up in files:
        data = await up.read()
        if not data:
            errors.append(f"“{up.filename}” is empty.")
            continue
        if len(data) > 200 * 1024 * 1024:
            errors.append(f"“{up.filename}” is over 200 MB.")
            continue
        try:
            added.append(add_to_shelf(data, up.filename or "upload.pdf", origin="upload"))
        except UserError as e:
            errors.append(str(e))
    return {"added": added, "errors": errors}


@app.post("/api/samples/{name}")
def sample(name: str):
    return add_sample(name)


@app.delete("/api/files/{fid}")
def delete_file(fid: str):
    f = get_file(fid, kind=None)
    shutil.rmtree(f.dir, ignore_errors=True)
    return {"ok": True}


@app.delete("/api/files")
def clear_shelf():
    for d in FILES.iterdir():
        shutil.rmtree(d, ignore_errors=True)
    return {"ok": True}


@app.get("/api/files/{fid}/download")
def download(fid: str, inline: int = 0):
    f = get_file(fid, kind=None)
    return FileResponse(f.path, filename=f.name, content_disposition_type="inline" if inline else "attachment")


@app.get("/api/files/{fid}/page/{n}.png")
def page_png(fid: str, n: int, w: int = 300):
    f = get_file(fid, kind=None)
    w = max(60, min(1600, int(w)))
    cache = f.dir / "thumbs" / f"p{n}_w{w}.png"
    if not cache.exists():
        cache.parent.mkdir(exist_ok=True)
        if f.meta["kind"] == "image":
            from PIL import Image

            with Image.open(f.path) as im:
                im = im.convert("RGBA")
                im.thumbnail((w, w * 4))
                im.save(cache)
        else:
            import pymupdf

            with LOCK:
                doc = pymupdf.open(f.path)
                try:
                    if doc.needs_pass:
                        raise HTTPException(423, "locked")
                    if not 1 <= n <= doc.page_count:
                        raise HTTPException(404, "no such page")
                    page = doc[n - 1]
                    zoom = w / page.rect.width
                    pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
                    pix.save(cache)
                finally:
                    doc.close()
    return FileResponse(cache, media_type="image/png", headers={"Cache-Control": "max-age=3600"})


@app.get("/api/files/{fid}/fields")
def form_fields(fid: str):
    from .ops.smart import list_fields

    f = get_file(fid)
    with LOCK:
        return {"fields": list_fields(f.path)}


@app.get("/api/files/{fid}/docinfo")
def docinfo(fid: str):
    import pymupdf

    f = get_file(fid)
    with LOCK:
        doc = pymupdf.open(f.path)
        md = doc.metadata or {}
        doc.close()
    return {k: md.get(k, "") for k in ("title", "author", "subject", "keywords", "creator")}


# ---------------------------------------------------------------- run tools

@app.post("/api/run/{tool_id}")
def run(tool_id: str, body: dict = Body(default={})):
    if tool_id not in TOOL_MAP:
        raise HTTPException(404, "unknown tool")
    return execute(tool_id, body.get("file"), body.get("params") or {})


def _out_path(job: str, path: str) -> Path:
    p = (OUT / job / path).resolve()
    if OUT.resolve() not in p.parents or not p.is_file():
        raise HTTPException(404, "not found")
    return p


@app.get("/api/out/{job}/{path:path}")
def out_file(job: str, path: str, dl: int = 0):
    p = _out_path(job, path)
    mt = mimetypes.guess_type(p.name)[0] or "application/octet-stream"
    if p.suffix.lower() in (".txt", ".csv", ".md", ".json", ".html", ".svg") and "charset" not in mt and not mt.startswith("image/svg"):
        mt += "; charset=utf-8"
    headers = {}
    if dl:
        headers["Content-Disposition"] = f'attachment; filename="{p.name}"'
    if p.suffix.lower() == ".html":
        headers["Content-Security-Policy"] = "default-src 'none'; img-src data: 'self'; style-src 'unsafe-inline'; font-src data:"
    return FileResponse(p, media_type=mt, headers=headers)


@app.post("/api/out/{job}/{path:path}")
def shelve_output(job: str, path: str):
    p = _out_path(job, path)
    if p.suffix.lower() != ".pdf":
        raise UserError("Only PDFs can go on the shelf.")
    return add_to_shelf(p, p.name, origin="output")


# ---------------------------------------------------------------- log + self-test

@app.get("/api/log")
def log():
    return {"entries": read_log()}


@app.delete("/api/log")
def clear_log():
    if LOG.exists():
        LOG.unlink()
    return {"ok": True}


@app.post("/api/selftest")
def selftest():
    return start_selftest()


@app.get("/api/selftest")
def selftest_state():
    return STATE


def main():
    import argparse

    import uvicorn

    ap = argparse.ArgumentParser(description="PDF Press — local PDF workbench")
    ap.add_argument("--port", type=int, default=int(os.environ.get("PDFPRESS_PORT", 8590)))
    args = ap.parse_args()
    print(f"PDF Press is running on http://127.0.0.1:{args.port}  (press log: /log, API docs: /api/docs)", flush=True)
    uvicorn.run("app.server:app", host="127.0.0.1", port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
