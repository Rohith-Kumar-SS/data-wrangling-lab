"""Shared plumbing: paths, the step-by-step trace, jobs, the file shelf and page ranges."""
from __future__ import annotations

import json
import mimetypes
import os
import re
import shutil
import threading
import time
import uuid
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORK = Path(os.environ.get("PDFPRESS_WORK") or ROOT / "workspace")
FILES = WORK / "files"
OUT = WORK / "outputs"
LOG = WORK / "log.jsonl"
SAMPLES = ROOT / "samples" / "pdfs"
MODELS = ROOT / "models"
for _d in (FILES, OUT, MODELS):
    _d.mkdir(parents=True, exist_ok=True)

os.environ.setdefault("HF_HOME", str(MODELS))
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")

# MuPDF is not thread-safe: every PDF job and every thumbnail render runs under this lock.
LOCK = threading.RLock()


class UserError(Exception):
    """A problem the person can fix (bad page range, wrong password...). Shown as-is."""


# ---------------------------------------------------------------- trace

class Trace:
    """Records which library did what, in order, with timings. Feeds the Press log."""

    def __init__(self) -> None:
        self.steps: list[dict] = []

    @contextmanager
    def step(self, lib: str, call: str, why: str):
        s = {"lib": lib, "call": call, "why": why, "detail": "", "ms": 0.0}
        t0 = time.perf_counter()
        try:
            yield s
        finally:
            s["ms"] = round((time.perf_counter() - t0) * 1000, 1)
            self.steps.append(s)

    def add(self, lib: str, call: str, why: str, detail: str = "") -> None:
        self.steps.append({"lib": lib, "call": call, "why": why, "detail": detail, "ms": 0.0})


# ---------------------------------------------------------------- shelf

def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def sniff_kind(head: bytes) -> str | None:
    if head[:1024].find(b"%PDF") != -1:
        return "pdf"
    if head.startswith(b"\x89PNG"):
        return "image"
    if head.startswith(b"\xff\xd8"):
        return "image"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "image"
    if head[:4] in (b"II*\x00", b"MM\x00*"):
        return "image"
    if head[:2] == b"BM":
        return "image"
    return None


def safe_name(name: str) -> str:
    name = Path(name or "file").name
    name = re.sub(r"[^\w.\- ()]+", "_", name).strip() or "file"
    return name[:120]


class ShelfFile:
    def __init__(self, fid: str):
        self.fid = fid
        self.dir = FILES / fid
        meta_p = self.dir / "meta.json"
        if not meta_p.exists():
            raise UserError("That file is no longer on the shelf. Upload it again.")
        self.meta = json.loads(meta_p.read_text(encoding="utf-8"))

    @property
    def path(self) -> Path:
        return self.dir / self.meta["stored"]

    @property
    def name(self) -> str:
        return self.meta["name"]

    @property
    def stem(self) -> str:
        return Path(self.meta["name"]).stem

    def save_meta(self) -> None:
        (self.dir / "meta.json").write_text(json.dumps(self.meta, indent=1), encoding="utf-8")


def inspect_pdf(path: Path) -> dict:
    """Quick facts for the shelf card. Uses PyMuPDF."""
    import pymupdf

    info: dict = {"pages": 0, "locked": False, "encrypted": False, "has_text": False, "title": ""}
    with LOCK:
        doc = pymupdf.open(path)
        try:
            info["encrypted"] = bool(doc.is_encrypted) or bool(doc.metadata.get("encryption") if doc.metadata else False)
            if doc.needs_pass:
                info["locked"] = True
                return info
            info["pages"] = doc.page_count
            md = doc.metadata or {}
            info["title"] = (md.get("title") or "").strip()
            chars = 0
            for p in doc.pages(0, min(3, doc.page_count)):
                chars += len(p.get_text("text").strip())
            info["has_text"] = chars > 25
            if doc.page_count:
                r = doc[0].rect
                info["size"] = [round(r.width, 1), round(r.height, 1)]
            info["forms"] = bool(doc.is_form_pdf)
        finally:
            doc.close()
    return info


def add_to_shelf(src: Path | bytes, name: str, origin: str, move: bool = False) -> dict:
    fid = uuid.uuid4().hex[:12]
    d = FILES / fid
    d.mkdir(parents=True)
    head = src[:2048] if isinstance(src, bytes) else src.open("rb").read(2048)
    kind = sniff_kind(head)
    if kind is None:
        shutil.rmtree(d, ignore_errors=True)
        raise UserError(f"“{name}” isn't a PDF or an image (PNG, JPG, WEBP, TIFF, BMP).")
    name = safe_name(name)
    ext = Path(name).suffix.lower() or (".pdf" if kind == "pdf" else ".png")
    stored = "source" + ext
    target = d / stored
    if isinstance(src, bytes):
        target.write_bytes(src)
    elif move:
        shutil.move(str(src), target)
    else:
        shutil.copyfile(src, target)
    meta = {"fid": fid, "name": name, "kind": kind, "stored": stored, "bytes": target.stat().st_size,
            "origin": origin, "created": _now()}
    try:
        if kind == "pdf":
            meta.update(inspect_pdf(target))
        else:
            from PIL import Image
            with Image.open(target) as im:
                meta.update({"pages": 1, "width": im.width, "height": im.height, "mode": im.mode})
    except UserError:
        raise
    except Exception as e:  # damaged file
        shutil.rmtree(d, ignore_errors=True)
        raise UserError(f"Couldn't open “{name}”: {e}") from e
    (d / "meta.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    return meta


def list_shelf() -> list[dict]:
    items = []
    for d in FILES.iterdir():
        m = d / "meta.json"
        if m.exists():
            try:
                items.append(json.loads(m.read_text(encoding="utf-8")))
            except Exception:
                pass
    items.sort(key=lambda x: x.get("created", ""))
    return items


def get_file(fid: str | None, kind: str | None = "pdf") -> ShelfFile:
    if not fid or not re.fullmatch(r"[0-9a-f]{12}", str(fid)):
        raise UserError("Pick a file from the shelf first.")
    f = ShelfFile(fid)
    if kind and f.meta["kind"] != kind:
        raise UserError(f"“{f.name}” is an {f.meta['kind']}, this tool needs a {kind.upper()}.")
    return f


# ---------------------------------------------------------------- jobs

class Job:
    """One tool run: its trace, its output folder and the files it produced."""

    def __init__(self, tool_id: str):
        self.id = datetime.now().strftime("%H%M%S") + "-" + uuid.uuid4().hex[:6]
        self.tool_id = tool_id
        self.t = Trace()
        self.dir = OUT / self.id
        self.dir.mkdir(parents=True, exist_ok=True)
        self.outputs: list[dict] = []

    def path(self, name: str) -> Path:
        p = self.dir / name
        p.parent.mkdir(parents=True, exist_ok=True)
        return p

    def url(self, name: str) -> str:
        return f"/api/out/{self.id}/{name}"

    def output(self, name: str, label: str | None = None, shelve: bool = False, hidden: bool = False) -> dict:
        """Register a file already written at self.path(name). PDFs can be put on the shelf."""
        p = self.dir / name
        kind = (mimetypes.guess_type(name)[0] or "application/octet-stream")
        rec = {"name": name, "label": label or name, "url": self.url(name), "bytes": p.stat().st_size,
               "mime": kind, "ext": p.suffix.lower().lstrip("."), "hidden": hidden}
        if shelve and p.suffix.lower() == ".pdf":
            meta = add_to_shelf(p, label or name, origin=f"tool:{self.tool_id}")
            rec["fid"] = meta["fid"]
            rec["shelf"] = meta
        self.outputs.append(rec)
        return rec


# ---------------------------------------------------------------- page ranges

def parse_pages(spec, n: int, *, default_all: bool = True, unique: bool = False) -> list[int]:
    """'1-3, 5, 8-, odd, even, last' -> zero-based indices (in the order written)."""
    if isinstance(spec, list):
        out = [int(x) - 1 for x in spec]
    else:
        s = (str(spec) if spec is not None else "").strip().lower()
        if s in ("", "all", "*"):
            if not default_all:
                raise UserError("Choose at least one page.")
            return list(range(n))
        if s == "odd":
            return list(range(0, n, 2))
        if s == "even":
            return list(range(1, n, 2))
        out = []
        for part in re.split(r"[,;\s]+", s.replace("last", str(n)).replace("–", "-")):
            if not part:
                continue
            m = re.fullmatch(r"(\d*)-(\d*)", part)
            if m:
                a = int(m.group(1) or 1)
                b = int(m.group(2) or n)
                step = 1 if b >= a else -1
                out += [i - 1 for i in range(a, b + step, step)]
            elif part.isdigit():
                out.append(int(part) - 1)
            else:
                raise UserError(f"Can't read the page range “{part}”. Use forms like 1-3, 5, 8-, odd, even, last.")
    bad = [i + 1 for i in out if not 0 <= i < n]
    if bad:
        raise UserError(f"Page {bad[0]} doesn't exist — this PDF has {n} page{'s' if n != 1 else ''}.")
    if unique:
        seen = set()
        out = [i for i in out if not (i in seen or seen.add(i))]
    if not out:
        raise UserError("That page range is empty.")
    return out


def fmt_pages(idx: list[int]) -> str:
    """[0,1,2,4] -> '1-3, 5'"""
    if not idx:
        return "none"
    s = sorted(set(idx))
    parts, a, prev = [], s[0], s[0]
    for i in s[1:] + [None]:
        if i is not None and i == prev + 1:
            prev = i
            continue
        parts.append(f"{a + 1}" if a == prev else f"{a + 1}-{prev + 1}")
        if i is not None:
            a = prev = i
    return ", ".join(parts)


def human_bytes(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} GB"


# ---------------------------------------------------------------- log

def append_log(entry: dict) -> None:
    with LOG.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")


def read_log() -> list[dict]:
    if not LOG.exists():
        return []
    rows = []
    for line in LOG.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                pass
    return rows
