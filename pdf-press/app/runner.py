"""Runs a tool, catches errors, writes the Press log. Also the self-test that exercises every tool."""
from __future__ import annotations

import threading
import time
import traceback
from datetime import datetime

from .core import LOCK, SAMPLES, Job, UserError, add_to_shelf, append_log, get_file, list_shelf
from .registry import TOOL_MAP

SECRET_KEYS = ("password",)


def _clean_params(params: dict) -> dict:
    out = {}
    for k, v in (params or {}).items():
        if any(s in k for s in SECRET_KEYS):
            out[k] = "•••" if v else ""
        elif isinstance(v, str) and len(v) > 300:
            out[k] = v[:300] + "…"
        elif isinstance(v, list) and len(v) > 40:
            out[k] = v[:40] + ["…"]
        else:
            out[k] = v
    return out


def execute(tool_id: str, fid: str | None, params: dict, source: str = "you") -> dict:
    tool = TOOL_MAP.get(tool_id)
    if not tool:
        raise UserError(f"There's no tool called “{tool_id}”.")
    params = dict(params or {})
    for spec in tool["params"]:
        if spec["key"] not in params and "default" in spec:
            params[spec["key"]] = spec["default"]
    job = Job(tool_id)
    t0 = time.perf_counter()
    f = None
    res: dict = {"summary": "", "views": []}
    error = None
    try:
        if tool["input"] == "pdf":
            f = get_file(fid)
            if f.meta.get("locked") and not tool.get("locked_ok"):
                raise UserError(f"“{f.name}” needs a password. Run Unlock PDF on it first.")
        with LOCK:
            res = tool["fn"](job, f, params or {})
        ok = True
    except UserError as e:
        ok, error = False, str(e)
    except Exception as e:  # unexpected: keep the traceback in the log
        ok = False
        error = f"{type(e).__name__}: {e}"
        job.t.add("stdlib", "traceback", "Unexpected error", traceback.format_exc(limit=4)[-900:])
    ms = round((time.perf_counter() - t0) * 1000)
    libs_used = list(dict.fromkeys(s["lib"] for s in job.t.steps))
    entry = {
        "id": job.id, "ts": datetime.now().isoformat(timespec="seconds"), "tool": tool_id, "name": tool["name"], "plate": tool["plate"],
        "reqs": tool["reqs"], "file": f.name if f else None, "params": _clean_params(params), "ok": ok, "error": error, "ms": ms,
        "summary": res.get("summary") if ok else error, "steps": job.t.steps, "libs": libs_used, "source": source,
        "outputs": [{"label": o["label"], "url": o["url"], "bytes": o["bytes"]} for o in job.outputs if not o.get("hidden")],
    }
    append_log(entry)
    return {"ok": ok, "job": job.id, "summary": entry["summary"], "error": error, "views": res.get("views", []) if ok else [],
            "outputs": job.outputs, "steps": job.t.steps, "libs": libs_used, "ms": ms}


# ---------------------------------------------------------------- samples

SAMPLE_FILES = {
    "report": ("field_report.pdf", "Field report", "7 pages: text, tables, images, links, bookmarks, drawings, comments"),
    "scan": ("scanned_letter.pdf", "Scanned letter", "Image-only page, slightly tilted — for OCR"),
    "handwriting": ("handwritten_note.pdf", "Handwritten note", "Ink on ruled paper — for TrOCR"),
    "invoice": ("invoice_sample.pdf", "Invoice", "A real-text invoice with a line-item table"),
    "receipt": ("scanned_receipt.pdf", "Scanned receipt", "A till receipt photographed as an image"),
    "form": ("application_form.pdf", "Fillable form", "Text boxes, a dropdown and check boxes"),
    "logo": ("watermark_logo.png", "Logo image", "Transparent PNG for image watermarks"),
}


def add_sample(name: str, reuse: bool = False) -> dict:
    if name not in SAMPLE_FILES:
        raise UserError("Unknown sample.")
    fn, label, _ = SAMPLE_FILES[name]
    if reuse:
        for m in list_shelf():
            if m.get("origin") == f"sample:{name}":
                return m
    p = SAMPLES / fn
    if not p.exists():
        raise UserError("Samples haven't been generated yet. Run: python samples\\make_samples.py")
    return add_to_shelf(p, fn, origin=f"sample:{name}")


# ---------------------------------------------------------------- self-test

SELFTEST = [
    ("extract_text", "report", {"engine": "compare", "mode": "pages", "pages": "1-3"}),
    ("extract_images", "report", {}),
    ("extract_links", "report", {}),
    ("extract_tables", "report", {"engine": "both"}),
    ("metadata", "report", {}),
    ("edit_metadata", "report", {"title": "Riverside Garden — Season Report (edited)", "keywords": "garden, sensors, 2026"}),
    ("toc", "report", {}),
    ("auto_bookmarks", "invoice", {}),
    ("coords", "report", {"level": "words", "pages": "1"}),
    ("coords", "report", {"level": "lines", "engine": "pdfplumber", "pages": "2"}),
    ("vectors", "report", {"pages": "1-4"}),
    ("annotations", "report", {}),
    ("fonts", "report", {}),
    ("search_highlight", "report", {"query": "moisture"}),
    ("invoice", None, {"engine": "reportlab"}),
    ("invoice", None, {"engine": "fpdf2"}),
    ("report", "report", {}),
    ("organize", "report", {"plan": [{"p": 3, "r": 0}, {"p": 1, "r": 90}, {"p": 2, "r": 0}, {"p": 5, "r": 180}]}),
    ("add_pages", "report", {"source": "blank", "after": 2, "count": 1}),
    ("add_pages", "report", {"source": "other", "after": 0, "other": "@invoice", "other_pages": "1"}),
    ("remove_pages", "report", {"pages": "2, 4"}),
    ("split", "report", {"mode": "bookmarks"}),
    ("split", "report", {"mode": "ranges", "ranges": "1-2; 3-5; 6-"}),
    ("merge", None, {"files": ["@report", "@invoice", "@form"]}),
    ("crop", "report", {"mode": "margins", "top": 6, "right": 8, "bottom": 6, "left": 8}),
    ("crop", "report", {"mode": "auto", "pages": "1-2"}),
    ("watermark", "report", {"kind": "text", "text": "DRAFT", "layout": "tile", "opacity": 14}),
    ("watermark", "report", {"kind": "image", "image": "@logo", "layout": "footer", "scale": 18, "opacity": 60}),
    ("extract_pages", "report", {"pages": "5, 1-2"}),
    ("rotate", "report", {"pages": "2", "angle": "90"}),
    ("combine", None, {"picks": [{"fid": "@report", "pages": "1"}, {"fid": "@invoice", "pages": "1"}, {"fid": "@report", "pages": "4-5"}]}),
    ("page_numbers", "report", {}),
    ("redact", "report", {"terms": "Meera Iyer", "emails": True, "phones": True}),
    ("convert", "report", {"format": "txt"}),
    ("convert", "report", {"format": "docx", "pages": "1-3"}),
    ("convert", "report", {"format": "xlsx"}),
    ("convert", "report", {"format": "csv"}),
    ("convert", "report", {"format": "html", "pages": "1-2"}),
    ("convert", "report", {"format": "md", "pages": "1-3"}),
    ("convert", "report", {"format": "png", "pages": "1-2", "dpi": 110}),
    ("convert", "report", {"format": "tiff", "pages": "1-2", "dpi": 100}),
    ("images_to_pdf", None, {"images": ["@logo"]}),
    ("protect", "report", {"user_password": "", "owner_password": "owner-2026", "copy": False, "modify": False}),
    ("unlock", "@protected", {"password": "owner-2026"}),
    ("ocr", "scan", {"engine": "printed", "pages": "1"}),
    ("ocr", "handwriting", {"engine": "handwritten", "pages": "1"}),
    ("receipt", "invoice", {}),
    ("receipt", "receipt", {}),
    ("tables_excel", "report", {"layout": "each"}),
    ("fill_form", "form", {"values": {"full_name": "Rohith Kumar", "email": "rohith@example.com", "department": "Data Science", "agree": True}, "flatten": False}),
    ("compress", "report", {"level": "balanced"}),
    ("compare", "report", {"other": "@redacted"}),
]

STATE = {"running": False, "done": 0, "total": len(SELFTEST), "current": None, "results": [], "started": None, "finished": None}
_lock = threading.Lock()


def _resolve(v, made: dict):
    if isinstance(v, str) and v.startswith("@"):
        key = v[1:]
        if key in made:
            return made[key]
        return add_sample(key, reuse=True)["fid"]
    if isinstance(v, list):
        return [_resolve(x, made) for x in v]
    if isinstance(v, dict):
        return {k: _resolve(x, made) for k, x in v.items()}
    return v


def _selftest_worker():
    made: dict[str, str] = {}
    for k, (tool, sample, params) in enumerate(SELFTEST):
        STATE["current"] = tool
        try:
            fid = None
            if sample:
                fid = _resolve("@" + sample if not sample.startswith("@") else sample, made)
            res = execute(tool, fid, _resolve(params, made), source="self-test")
            for o in res["outputs"]:
                if o.get("fid") and tool == "protect":
                    made["protected"] = o["fid"]
                if o.get("fid") and tool == "redact":
                    made["redacted"] = o["fid"]
            STATE["results"].append({"tool": tool, "ok": res["ok"], "ms": res["ms"], "summary": res["summary"]})
        except Exception as e:
            STATE["results"].append({"tool": tool, "ok": False, "ms": 0, "summary": f"{type(e).__name__}: {e}"})
        STATE["done"] = k + 1
    STATE["running"] = False
    STATE["current"] = None
    STATE["finished"] = datetime.now().isoformat(timespec="seconds")


def start_selftest() -> dict:
    with _lock:
        if STATE["running"]:
            return STATE
        STATE.update({"running": True, "done": 0, "total": len(SELFTEST), "current": None, "results": [],
                      "started": datetime.now().isoformat(timespec="seconds"), "finished": None})
        threading.Thread(target=_selftest_worker, daemon=True).start()
    return STATE
