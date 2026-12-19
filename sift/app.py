"""Sift web server: FastAPI + Server-Sent Events for live scan progress."""
from __future__ import annotations

import asyncio
import json
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import quote, urlsplit

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import sift  # noqa: F401  (warning filters)
from sift import crawl as CR, export as EX, query as Q, scan as S, text as T
from sift.fetch import FetchError, fetch_bytes
from sift.render import RENDERER

ROOT = Path(__file__).resolve().parent
STATIC = ROOT / "static"


@asynccontextmanager
async def lifespan(_app):
    asyncio.get_running_loop().run_in_executor(None, T.warm)
    yield
    await RENDERER.shutdown()


app = FastAPI(title="Sift", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=STATIC), name="static")


def sse(event: str, data) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False, default=str)}\n\n"


@app.get("/")
async def index():
    return FileResponse(STATIC / "index.html", headers={"Cache-Control": "no-cache"})


@app.get("/favicon.ico")
async def favicon():
    return FileResponse(STATIC / "img" / "kernels-mark.png")


@app.get("/api/health")
async def health():
    return {"ok": True, "version": sift.__version__, "browser": RENDERER.engine}


# ----------------------------------------------------------------------------- scan
@app.get("/api/scan/stream")
async def scan_stream(request: Request, url: str, render: int = 0):
    q: asyncio.Queue = asyncio.Queue()

    async def emit(stage, status, info):
        await q.put(("stage", {**info, "stage": stage, "phase": status}))

    async def worker():
        try:
            res = await S.run_scan(url, bool(render), emit)
            await q.put(("done", {"id": res["id"], "counts": res["counts"]}))
        except FetchError as e:
            await q.put(("fail", {"message": str(e)}))
        except Exception as e:  # noqa: BLE001
            await q.put(("fail", {"message": f"Scan failed: {type(e).__name__}: {str(e)[:300]}"}))
        await q.put(None)

    task = asyncio.create_task(worker())

    async def gen():
        yield sse("hello", {"url": url})
        try:
            while True:
                try:
                    item = await asyncio.wait_for(q.get(), 15)
                except asyncio.TimeoutError:
                    yield ": ping\n\n"
                    if await request.is_disconnected():
                        break
                    continue
                if item is None:
                    break
                yield sse(*item)
        finally:
            if not task.done():
                # let it finish in the background; result is saved to history anyway
                pass

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.get("/api/scan/{sid}")
async def scan_get(sid: str):
    r = await asyncio.to_thread(S.load, sid)
    if not r:
        raise HTTPException(404, "Scan not found")
    return JSONResponse(r)


@app.get("/api/scan/{sid}/source")
async def scan_source(sid: str, which: str = "page"):
    h = S.page_html(sid, which)
    if h is None:
        raise HTTPException(404, "Not found")
    return Response(h, media_type="text/plain; charset=utf-8")


@app.get("/api/scan/{sid}/screenshot.jpg")
async def scan_shot(sid: str):
    p = S.shot_path(sid)
    if not p:
        raise HTTPException(404, "No screenshot")
    return FileResponse(p, media_type="image/jpeg")


class QueryIn(BaseModel):
    mode: str = "css"
    expr: str = ""
    flags: str = ""
    which: str = "page"


@app.post("/api/scan/{sid}/query")
async def scan_query(sid: str, body: QueryIn):
    h = S.page_html(sid, body.which)
    if h is None:
        raise HTTPException(404, "Scan not found")
    return await asyncio.to_thread(Q.run, h, body.mode, body.expr, body.flags)


def _name(r: dict, ext: str) -> str:
    host = urlsplit(r["final_url"]).hostname or "page"
    return f"sift-{host}-{r['id']}.{ext}"


def _dl(data: bytes, name: str, mime: str) -> Response:
    return Response(data, media_type=mime,
                    headers={"Content-Disposition": f"attachment; filename=\"{name}\"; filename*=UTF-8''{quote(name)}"})


@app.get("/api/scan/{sid}/export/{kind}")
async def scan_export(sid: str, kind: str):
    r = await asyncio.to_thread(S.load, sid)
    if not r:
        raise HTTPException(404, "Scan not found")
    if kind == "json":
        return _dl(json.dumps(r, ensure_ascii=False, indent=1).encode("utf-8"), _name(r, "json"), "application/json")
    if kind == "xlsx":
        data = await asyncio.to_thread(EX.xlsx, r)
        return _dl(data, _name(r, "xlsx"), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    if kind == "md":
        return _dl(EX.markdown(r).encode("utf-8"), _name(r, "md"), "text/markdown")
    if kind == "html":
        return _dl((S.page_html(sid) or "").encode("utf-8"), _name(r, "html"), "text/html")
    if kind == "txt":
        return _dl(r["text"]["all"].encode("utf-8"), _name(r, "txt"), "text/plain")
    if kind == "images":
        data = await EX.images_zip(r)
        return _dl(data, _name(r, "images.zip"), "application/zip")
    raise HTTPException(404, "Unknown export")


@app.get("/api/history")
async def hist():
    return await asyncio.to_thread(S.history)


@app.delete("/api/history/{sid}")
async def hist_delete(sid: str):
    return {"deleted": S.delete(sid)}


# ----------------------------------------------------------------------------- image proxy
@app.get("/api/proxy")
async def proxy(url: str = Query(...), ref: str | None = None):
    if not url.startswith(("http://", "https://")):
        raise HTTPException(400, "Bad URL")
    try:
        status, ctype, body = await fetch_bytes(url, referer=ref)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(502, str(e)[:120]) from e
    if status != 200 or not (ctype.startswith("image/") or ctype.startswith("font/") or body[:5] in (b"<?xml", b"<svg ")):
        raise HTTPException(415 if status == 200 else 502, "Not an image")
    if ctype.startswith("image/svg") or body[:5] in (b"<?xml", b"<svg "):
        ctype = "image/svg+xml"
    return Response(body, media_type=ctype, headers={"Cache-Control": "max-age=3600",
                                                     "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; sandbox"})


# ----------------------------------------------------------------------------- crawl
@app.get("/api/crawl/stream")
async def crawl_stream(request: Request, url: str, limit: int = 25, depth: int = 3, robots: int = 1):
    q: asyncio.Queue = asyncio.Queue()

    async def emit(kind, data):
        await q.put((kind, data))

    async def worker():
        try:
            res = await CR.crawl(url, limit, depth, bool(robots), emit)
            await q.put(("done", {"id": res["id"]}))
        except FetchError as e:
            await q.put(("fail", {"message": str(e)}))
        except Exception as e:  # noqa: BLE001
            await q.put(("fail", {"message": f"Crawl failed: {type(e).__name__}: {str(e)[:300]}"}))
        await q.put(None)

    asyncio.create_task(worker())

    async def gen():
        yield sse("hello", {"url": url})
        while True:
            try:
                item = await asyncio.wait_for(q.get(), 15)
            except asyncio.TimeoutError:
                yield ": ping\n\n"
                if await request.is_disconnected():
                    break
                continue
            if item is None:
                break
            yield sse(*item)

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.get("/api/crawl/{cid}")
async def crawl_get(cid: str):
    r = CR.load(cid)
    if not r:
        raise HTTPException(404, "Crawl not found")
    return r


@app.get("/api/crawl/{cid}/export/{kind}")
async def crawl_export(cid: str, kind: str):
    r = CR.load(cid)
    if not r:
        raise HTTPException(404, "Crawl not found")
    host = r["host"] or "site"
    if kind == "json":
        return _dl(json.dumps(r, ensure_ascii=False, indent=1).encode(), f"sift-crawl-{host}.json", "application/json")
    if kind == "csv":
        return _dl(EX.csv_bytes(r["pages"]), f"sift-crawl-{host}.csv", "text/csv")
    raise HTTPException(404, "Unknown export")
