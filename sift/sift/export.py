"""Exports: Excel workbook (pandas + openpyxl), JSON, Markdown, image ZIP."""
from __future__ import annotations

import asyncio
import base64
import hashlib
import io
import json
import re
import zipfile
from urllib.parse import urlsplit

import pandas as pd
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .fetch import gather_limited, session

NAVY = "0E2344"


def _df(rows, cols=None) -> pd.DataFrame:
    df = pd.DataFrame(rows)
    if cols:
        df = df[[c for c in cols if c in df.columns]]
    for c in df.columns:
        df[c] = df[c].map(lambda v: json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v)
    return df


def sheets(r: dict) -> dict[str, pd.DataFrame]:
    m = r["meta"]
    over = [
        ["URL", r["final_url"]], ["Title", m.get("title")], ["Description", m.get("description")],
        ["Language", m.get("lang")], ["Status", r["response"]["status"]], ["HTTP", r["response"]["http_version"]],
        ["Bytes", r["response"]["bytes"]], ["Rendered with JS", r["rendered"]], ["Scanned", r["created"]],
        ["Audit score", r["audit"]["overall"]], ["Security grade", r["security"]["grade"]],
    ] + [[k.replace("_", " ").title(), v] for k, v in r["counts"].items()]
    out = {
        "Overview": pd.DataFrame(over, columns=["Field", "Value"]),
        "Meta tags": _df(r["meta"]["meta_tags"]),
        "Headings": _df(r["headings"]["items"], ["level", "text", "id"]),
        "Paragraphs": _df(r["paragraphs"], ["text", "words"]),
        "Links": _df(r["links"]["items"], ["url", "text", "kind", "scope", "host", "rel", "target", "nofollow", "landmark", "times"]),
        "Images": _df(r["images"]["items"], ["url", "alt", "title", "width", "height", "format", "loading", "lazy", "caption", "natural"]),
        "Colours": _df(r["css"]["colors"], ["hex", "rgb", "hsl", "name", "count", "props", "sources", "raw"]),
        "Fonts": _df(r["css"]["fonts"]),
        "Font faces": _df(r["css"]["font_faces"]),
        "CSS variables": _df(r["css"]["variables"]),
        "Stylesheets": _df(r["css"]["files"]),
        "Scripts": _df(r["scripts"]["external"]),
        "Forms": _df([{"form": i + 1, "action": f["action"], "method": f["method"], "role": f["role"], **x}
                      for i, f in enumerate(r["forms"]["items"]) for x in f["fields"]]),
        "Tech": _df(r["tech"]),
        "Contacts": _df([{"type": "email", **e} for e in r["contacts"]["emails"]] +
                        [{"type": "phone", **p} for p in r["contacts"]["phones"]] +
                        [{"type": s["network"], "value": s["url"]} for s in r["contacts"]["social"]]),
        "Tags": pd.DataFrame(r["dom"]["tags"], columns=["tag", "count"]),
        "Classes": pd.DataFrame(r["dom"]["classes"], columns=["class", "count"]),
        "Parsers": _df(r["parsers"]["rows"]),
        "Parse errors": _df(r["parse_errors"]["errors"]),
        "Headers": pd.DataFrame(r["response"]["headers"], columns=["header", "value"]),
        "Audit": _df(r["audit"]["checks"]),
        "Keywords": pd.DataFrame(r["text"]["stats"].get("keywords", []), columns=["keyword", "score"]),
    }
    for i, t in enumerate(r["tables"]["items"][:20]):
        width = t["col_count"]
        head = t["headers"] + [f"col{j + 1}" for j in range(len(t["headers"]), width)]
        rows = [row + [""] * (width - len(row)) for row in t["rows"]]
        out[f"Table {i + 1}"] = pd.DataFrame(rows, columns=_unique(head[:width]))
    if r.get("render"):
        out["Network"] = _df(r["render"]["requests"])
        out["Visible colours"] = _df(r["render"]["visible_colors"], ["hex", "share", "elements", "props"])
        out["Contrast"] = _df(r["render"]["contrast"])
    if (r.get("site") or {}).get("sitemap"):
        out["Sitemap"] = _df(r["site"]["sitemap"].get("urls") or (r["site"]["sitemap"].get("child") or {}).get("urls", []))
    return {k: v for k, v in out.items() if not v.empty}


def _unique(cols):
    seen, out = {}, []
    for c in cols:
        c = c or "col"
        if c in seen:
            seen[c] += 1
            out.append(f"{c} ({seen[c]})")
        else:
            seen[c] = 0
            out.append(c)
    return out


def xlsx(r: dict) -> bytes:
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        for name, df in sheets(r).items():
            safe = re.sub(r"[\[\]:*?/\\]", "", name)[:31]
            df = df.map(lambda v: (str(v)[:32000] if isinstance(v, str) else v))
            df.to_excel(xw, sheet_name=safe, index=False)
            ws = xw.sheets[safe]
            for cell in ws[1]:
                cell.font = Font(bold=True, color="FFFFFF")
                cell.fill = PatternFill("solid", fgColor=NAVY)
                cell.alignment = Alignment(vertical="center")
            ws.freeze_panes = "A2"
            for i, col in enumerate(df.columns, 1):
                width = max([len(str(col))] + [len(str(v)) for v in df[col].head(200).tolist()])
                ws.column_dimensions[get_column_letter(i)].width = min(60, max(10, width + 2))
            if safe == "Colours":
                for row in range(2, ws.max_row + 1):
                    hx = str(ws.cell(row, 1).value or "")[1:7]
                    if re.fullmatch(r"[0-9a-fA-F]{6}", hx):
                        ws.cell(row, 1).fill = PatternFill("solid", fgColor=hx.upper())
                        lum = sum(int(hx[i:i + 2], 16) for i in (0, 2, 4)) / 3
                        ws.cell(row, 1).font = Font(color="FFFFFF" if lum < 140 else "000000", bold=True)
    return buf.getvalue()


def markdown(r: dict) -> str:
    m = r["meta"]
    lines = [f"# {m.get('title') or r['final_url']}", "", f"<{r['final_url']}>", ""]
    if m.get("description"):
        lines += [f"> {m['description']}", ""]
    md = r["main"].get("markdown") or r["main"].get("text") or r["text"]["all"]
    lines.append(md)
    return "\n".join(lines)


async def images_zip(r: dict, limit: int = 400, max_total: int = 250 * 1024 * 1024) -> bytes:
    urls = []
    for i in r["images"]["items"]:
        if not i["is_data"]:
            urls.append(i["url"])
        for s in i.get("srcset") or []:
            pass
    for b in r["css"].get("bg_images", []):
        if not b["url"].startswith("data:"):
            urls.append(b["url"])
    for ic in r["meta"].get("icons", []):
        if ic.get("href"):
            urls.append(ic["href"])
    if r["meta"]["og"].get("og:image"):
        urls.append(r["meta"]["og"]["og:image"])
    urls = list(dict.fromkeys(urls))[:limit]
    buf = io.BytesIO()
    total = 0
    manifest = []
    async with session(20) as s:
        async def get(u):
            try:
                resp = await s.get(u, allow_redirects=True, max_redirects=6, verify=False,
                                   headers={"Referer": r["final_url"], "Accept": "image/*,*/*;q=0.8"})
                return u, resp.status_code, (resp.headers.get("content-type") or ""), resp.content or b""
            except Exception as e:  # noqa: BLE001
                return u, 0, str(e)[:80], b""
        res = await gather_limited([get(u) for u in urls], 10)
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        used = set()
        for u, status, ctype, body in res:
            if status != 200 or not body or total + len(body) > max_total:
                manifest.append({"url": u, "status": status, "saved": None})
                continue
            total += len(body)
            name = _fname(u, ctype, used)
            z.writestr(f"images/{name}", body)
            manifest.append({"url": u, "status": status, "saved": f"images/{name}", "bytes": len(body)})
        for i, img in enumerate(x for x in r["images"]["items"] if x["is_data"] and ";base64," in x["url"][:100]):
            try:
                head, b64 = img["url"].split(",", 1)
                ext = head[5:].split(";")[0].split("/")[-1].replace("svg+xml", "svg")
                z.writestr(f"images/inline-{i + 1}.{ext}", base64.b64decode(b64))
            except Exception:  # noqa: BLE001
                pass
        for i, svg in enumerate(x for x in r["images"]["svgs"] if x.get("markup")):
            z.writestr(f"svg/inline-{i + 1}.svg", svg["markup"])
        z.writestr("manifest.json", json.dumps(manifest, indent=2))
    return buf.getvalue()


def _fname(url: str, ctype: str, used: set) -> str:
    path = urlsplit(url).path
    base = re.sub(r"[^\w.-]", "_", path.rsplit("/", 1)[-1])[:80] or "image"
    if "." not in base:
        ext = (ctype.split(";")[0].split("/")[-1] or "bin").replace("svg+xml", "svg").replace("jpeg", "jpg")
        base = f"{base}.{ext}"
    if base in used:
        stem, _, ext = base.rpartition(".")
        base = f"{stem}-{hashlib.md5(url.encode()).hexdigest()[:6]}.{ext}"
    used.add(base)
    return base


def csv_bytes(rows: list[dict]) -> bytes:
    return _df(rows).to_csv(index=False).encode("utf-8-sig")


def run_sync(coro):
    return asyncio.run(coro)
