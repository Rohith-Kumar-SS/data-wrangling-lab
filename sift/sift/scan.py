"""The scan pipeline: fetch -> render -> parse -> content -> style -> data -> site -> audit."""
from __future__ import annotations

import asyncio
import json
import re
import shutil
import time
import uuid
from collections import Counter
from pathlib import Path
from typing import Awaitable, Callable
from urllib.parse import urljoin

import extruct
from bs4 import BeautifulSoup
from selectolax.lexbor import LexborHTMLParser

from . import audit, colors as C, dom, extract as X, site, tech, text as T
from .css import CSSStats, google_fonts
from .fetch import FetchError, fetch_page, fetch_text, gather_limited, normalize_url, session
from .render import RENDERER, screenshot_palette

DATA = Path(__file__).resolve().parent.parent / "data" / "scans"
DATA.mkdir(parents=True, exist_ok=True)
KEEP = 80
MAX_CSS_FILES = 24
MAX_CSS_TOTAL = 8_000_000

Emit = Callable[[str, str, dict], Awaitable[None]]


async def _noop(*_a, **_k):
    return None


def _rgb_str(s: str):
    m = re.match(r"rgba?\(([^)]+)\)", s or "")
    if not m:
        return None
    parts = [p.strip() for p in m.group(1).replace("/", ",").split(",")]
    try:
        r, g, b = (int(float(x)) for x in parts[:3])
        a = float(parts[3]) if len(parts) > 3 else 1.0
        return r, g, b, a
    except (ValueError, IndexError):
        return None


async def run_scan(raw_url: str, render: bool = False, emit: Emit = _noop) -> dict:
    url = normalize_url(raw_url)
    sid = uuid.uuid4().hex[:10]
    timings: dict[str, float] = {}
    libs: dict[str, list[str]] = {}

    async def stage(name: str, coro, done_info=None, lib=None):
        await emit(name, "start", {})
        t0 = time.perf_counter()
        res = await coro
        timings[name] = round((time.perf_counter() - t0) * 1000)
        if lib:
            libs[name] = lib
        await emit(name, "done", {"ms": timings[name], **(done_info(res) if done_info else {})})
        return res

    # 1. fetch ------------------------------------------------------------------------------
    fetch_err = None
    try:
        f = await stage("fetch", fetch_page(url),
                        lambda r: {"status": r["status"], "bytes": r["bytes"], "redirects": len(r["redirects"]) - 1,
                                   "http": r["http_version"], "preview": r["text"][:1800]},
                        ["curl_cffi (Chrome TLS fingerprint)", "UnicodeDammit"])
    except FetchError as e:
        if not render:
            raise
        fetch_err = str(e)
        f = None

    # 2. render -----------------------------------------------------------------------------
    rend = None
    if render:
        try:
            rend = await stage("render", RENDERER.render(f["final_url"] if f else url),
                               lambda r: {"requests": len(r["requests"]), "engine": r["engine"]},
                               ["Playwright", "headless Chrome"])
        except Exception as e:  # noqa: BLE001
            await emit("render", "error", {"message": f"JavaScript rendering failed: {str(e)[:200]}"})
            if f is None:
                raise FetchError(fetch_err or str(e)) from e
    if f is None:
        f = {"requested_url": url, "final_url": rend["final_url"], "status": rend["status"] or 0, "reason": "",
             "http_version": "", "headers": [], "set_cookies": [], "content_type": "text/html", "bytes": len(rend["html"]),
             "truncated": False, "encoding": "utf-8", "elapsed_ms": rend["ms"], "ttfb_ms": None,
             "redirects": [{"url": url, "status": rend["status"] or 0, "ms": rend["ms"]}], "insecure_tls": False,
             "raw": rend["html"].encode(), "text": rend["html"]}
    final_url = rend["final_url"] if rend else f["final_url"]
    html = rend["html"] if rend else f["text"]
    ctype = f["content_type"]
    if not rend and ctype and not any(x in ctype for x in ("html", "xml", "text/plain")) and not html.lstrip().startswith("<"):
        raise FetchError(f"That address returns {ctype.split(';')[0]}, not a web page.")

    # 3. parse ------------------------------------------------------------------------------
    def do_parse():
        soup = BeautifulSoup(html, "lxml")
        base = final_url
        b = soup.find("base", href=True)
        if b:
            base = urljoin(final_url, b["href"])
        d = dom.analyze_dom(soup)
        p = dom.compare_parsers(html)
        e = dom.html5_errors(html)
        return soup, base, d, p, e

    soup, base, dom_r, parsers, perrs = await stage(
        "parse", asyncio.to_thread(do_parse),
        lambda r: {"elements": r[2]["stats"]["elements"], "depth": r[2]["stats"]["max_depth"],
                   "tags": r[2]["stats"]["unique_tags"], "errors": r[4]["total"]},
        ["BeautifulSoup", "lxml", "html.parser", "html5lib", "selectolax (lexbor)"])

    manifest_url = None
    ml = soup.find("link", rel=lambda v: v and "manifest" in (v if isinstance(v, list) else [v]))
    if ml and ml.get("href"):
        manifest_url = urljoin(base, ml["href"])
    site_task = asyncio.create_task(site.site_files(final_url, manifest_url))

    # 4. content ----------------------------------------------------------------------------
    def do_content():
        meta = X.meta(soup, base)
        heads = X.headings(soup)
        lnk = X.links(soup, base, final_url)
        imgs = X.images(soup, base)
        med = X.media(soup, base)
        frm = X.forms(soup, base)
        tbl = X.tables(soup)
        blk = X.lists_and_blocks(soup)
        scr = X.scripts_styles(soup, base, final_url)
        vis = T.visible_text(html)
        paras = T.paragraphs(soup)
        main = T.main_content(html, final_url)
        tstats = T.analyze_text(vis, main.get("text", ""))
        cont = X.contacts(soup, vis, html, lnk["items"])
        return dict(meta=meta, headings=heads, links=lnk, images=imgs, media=med, forms=frm, tables=tbl, blocks=blk,
                    scripts=scr, text={"all": vis[:400_000], "stats": tstats}, paragraphs=paras[:2000], main=main,
                    contacts=cont)

    content = await stage("content", asyncio.to_thread(do_content),
                          lambda c: {"words": c["text"]["stats"]["words"], "links": c["links"]["total"],
                                     "images": c["images"]["total"], "paragraphs": len(c["paragraphs"]),
                                     "headings": len(c["headings"]["items"]), "tables": c["tables"]["total"]},
                          ["BeautifulSoup", "selectolax", "trafilatura", "readability-lxml", "langdetect", "textstat",
                           "YAKE", "tldextract"])

    # 5. style ------------------------------------------------------------------------------
    async def do_style():
        sheets = [s["url"] for s in content["scripts"]["stylesheets"]][:MAX_CSS_FILES]
        fetched = []
        if sheets:
            async with session(15) as s:
                fetched = await gather_limited([fetch_text(s, u, 3_000_000) for u in sheets], 8)
                # one level of @import
                extra = []
                for r in fetched:
                    for m in re.finditer(r"@import\s+(?:url\()?['\"]?([^'\")\s;]+)", r.get("text", "")[:200_000]):
                        extra.append(urljoin(r.get("final_url") or r["url"], m.group(1)))
                extra = [u for u in dict.fromkeys(extra) if u not in sheets][:8]
                if extra:
                    fetched += await gather_limited([fetch_text(s, u, 3_000_000) for u in extra], 8)

        def parse_all():
            st = CSSStats()
            total = 0
            for r in fetched:
                info = {"url": r["url"], "status": r.get("status"), "bytes": r.get("bytes", 0), "ms": r.get("ms"),
                        "error": r.get("error")}
                if r.get("status") == 200 and r.get("text") and total < MAX_CSS_TOTAL:
                    total += len(r["text"])
                    info.update(st.parse_sheet(r["text"], "stylesheet", r.get("final_url") or r["url"]))
                st.files.append(info)
            for blk in soup.find_all("style"):
                st.parse_sheet(blk.get_text(), "style block", base)
            for el in soup.find_all(style=True):
                st.parse_inline(el["style"], "inline style", base)
            for el in soup.find_all(attrs={"bgcolor": True}):
                st.add_color(el["bgcolor"], "background", "html attribute")
            for el in soup.find_all(attrs={"color": True}):
                if el.name in ("font", "basefont", "hr"):
                    st.add_color(el["color"], "color", "html attribute")
            for el in soup.find_all(["path", "rect", "circle", "g", "svg", "polygon", "stop", "line", "ellipse", "text"]):
                for a in ("fill", "stroke", "stop-color"):
                    if el.get(a):
                        st.add_color(el[a], a, "svg attribute")
            tc = content["meta"].get("theme_color")
            if tc:
                st.add_color(tc, "theme-color", "meta theme-color")
            return st.result()

        return await asyncio.to_thread(parse_all)

    css = await stage("style", do_style(),
                      lambda c: {"colors": len(c["colors"]), "fonts": len(c["fonts"]), "files": len(c["files"]),
                                 "rules": c["stats"]["rules"], "variables": c["variable_count"]},
                      ["curl_cffi", "tinycss2", "webcolors"])

    # 6. data -------------------------------------------------------------------------------
    def do_data():
        try:
            sd = extruct.extract(html, base_url=final_url, uniform=True, errors="ignore",
                                 syntaxes=["json-ld", "microdata", "opengraph", "rdfa", "microformat", "dublincore"])
        except Exception as e:  # noqa: BLE001
            sd = {"error": str(e)[:200]}
        counts = {k: len(v) for k, v in sd.items() if isinstance(v, list)}
        types = Counter()
        for k in ("json-ld", "microdata", "rdfa"):
            for item in sd.get(k, []) or []:
                t = item.get("@type") if isinstance(item, dict) else None
                for tt in (t if isinstance(t, list) else [t]):
                    if tt:
                        types[str(tt).split("/")[-1]] += 1
        script_urls = [s["url"] for s in content["scripts"]["external"]]
        link_urls = [l.get("href", "") for l in content["meta"]["link_tags"]]
        techs = tech.detect(f["headers"], f["set_cookies"], content["meta"].get("generator"), script_urls, link_urls,
                            html, (rend or {}).get("collected", {}).get("globals"))
        return {"structured": {"data": _jsonable(sd), "counts": counts, "types": types.most_common(30)}, "tech": techs}

    data = await stage("data", asyncio.to_thread(do_data),
                       lambda d: {"tech": len(d["tech"]), "structured": sum(d["structured"]["counts"].values())},
                       ["extruct", "regex fingerprints"])

    # 7. site -------------------------------------------------------------------------------
    async def do_site():
        files = await site_task
        sec = site.security(f, final_url, content["scripts"], content["links"]["items"], content["images"]["items"],
                            content["media"]["iframes"], content["forms"]["items"])
        return files, sec

    site_files, sec = await stage("site", do_site(),
                                  lambda r: {"robots": bool(r[0].get("robots")),
                                             "sitemap": (r[0].get("sitemap") or {}).get("total", 0),
                                             "grade": r[1]["grade"]},
                                  ["urllib.robotparser", "lxml.etree", "http.cookies"])

    # assemble ------------------------------------------------------------------------------
    result = {
        "id": sid, "url": url, "final_url": final_url, "created": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "rendered": bool(rend), "fetch_error": fetch_err,
        "response": site.response_info(f), "security": sec, "site": site_files,
        **content, "css": css, "dom": dom_r, "parsers": parsers, "parse_errors": perrs, **data,
        "fonts": _fonts(css, content, rend), "timings": timings, "libs": libs,
    }
    result["google_fonts"] = google_fonts([l.get("href", "") for l in content["meta"]["link_tags"]])
    if rend:
        result["render"] = _render_block(rend, f, html, content)
        _merge_natural_sizes(result["images"]["items"], rend["collected"].get("images", []))
    result["palette"] = _palette(css, result.get("render"))

    # 8. audit ------------------------------------------------------------------------------
    result["audit"] = await stage("audit", asyncio.to_thread(audit.run, result),
                                  lambda a: {"score": a["overall"]}, ["Sift checks"])
    result["timings"] = timings
    result["counts"] = _counts(result)
    await asyncio.to_thread(_save, sid, result, html, f, rend)
    return result


# ---------------------------------------------------------------------------------------------
def _jsonable(o):
    try:
        return json.loads(json.dumps(o, default=str))
    except Exception:  # noqa: BLE001
        return {}


def _fonts(css: dict, content: dict, rend: dict | None) -> dict:
    out = {"declared": css["fonts"], "faces": css["font_faces"], "sizes": css["font_sizes"],
           "weights": css["font_weights"], "line_heights": css["line_heights"]}
    if rend:
        col = rend["collected"]
        tot = sum(v["w"] for v in col.get("fonts", {}).values()) or 1
        out["rendered"] = sorted([{"family": k, "share": round(v["w"] / tot, 4), "elements": v["n"]}
                                  for k, v in col.get("fonts", {}).items()], key=lambda x: -x["share"])[:20]
        tot_s = sum(v["w"] for v in col.get("sizes", {}).values()) or 1
        out["rendered_sizes"] = sorted([[k, round(v["w"] / tot_s, 4)] for k, v in col.get("sizes", {}).items()],
                                       key=lambda x: -float(x[0][:-2]))[:24]
        tot_w = sum(v["w"] for v in col.get("weights", {}).values()) or 1
        out["rendered_weights"] = sorted([[k, round(v["w"] / tot_w, 4)] for k, v in col.get("weights", {}).items()],
                                         key=lambda x: x[0])
        faces = {}
        for fc in col.get("faces", []):
            faces.setdefault(fc["family"], set()).add(f"{fc['weight']} {fc['style']}".strip())
        out["loaded_faces"] = [{"family": k, "variants": sorted(v)} for k, v in faces.items()][:40]
    return out


def _render_block(rend: dict, f: dict, html: str, content: dict) -> dict:
    col = rend["collected"]
    visible = []
    for raw, v in col.get("colors", {}).items():
        rgba = _rgb_str(raw)
        if not rgba:
            continue
        visible.append({"hex": C.to_hex(rgba), "weight": v["w"], "elements": v["n"], "props": v["props"]})
    merged: dict[str, dict] = {}
    for v in visible:
        e = merged.setdefault(v["hex"], {"hex": v["hex"], "weight": 0, "elements": 0, "props": Counter()})
        e["weight"] += v["weight"]
        e["elements"] += v["elements"]
        e["props"].update(v["props"])
    tot = sum(e["weight"] for e in merged.values()) or 1
    vis_list = sorted([{**e, "share": round(e["weight"] / tot, 4), "props": dict(e["props"]),
                        **{k: C.info(C.parse(e["hex"]))[k] for k in ("rgb", "hsl", "name")}} for e in merged.values()],
                      key=lambda x: -x["weight"])
    pairs = []
    for p in col.get("pairs", {}).values():
        fg, bg = _rgb_str(p["fg"]), _rgb_str(p["bg"])
        if not fg or not bg:
            continue
        fg_flat = C.blend(fg, bg[:3])
        ratio = C.contrast(fg_flat, bg[:3])
        large = p["size"] >= 24 or (p["size"] >= 18.66 and str(p["weight"]) in ("700", "800", "900", "bold"))
        pairs.append({"fg": C.to_hex((*fg_flat, 1)), "bg": C.to_hex((*bg[:3], 1)), "ratio": ratio, "chars": p["chars"],
                      "size": p["size"], "weight": p["weight"], "large": large,
                      "aa": ratio >= (3 if large else 4.5), "aaa": ratio >= (4.5 if large else 7), "sample": p["sample"]})
    pairs.sort(key=lambda x: -x["chars"])
    reqs = rend["requests"]
    by_type: dict[str, dict] = {}
    for r in reqs:
        e = by_type.setdefault(r["type"], {"type": r["type"], "count": 0, "bytes": 0, "failed": 0})
        e["count"] += 1
        e["bytes"] += r.get("size") or 0
        e["failed"] += 1 if (r["status"] == 0 or r["status"] >= 400) else 0
    hosts = Counter(re.sub(r"^https?://([^/]+).*", r"\1", r["url"]) for r in reqs if r["url"].startswith("http"))
    raw_count = 0
    try:
        raw_tree = LexborHTMLParser(f["text"])
        raw_count = len(raw_tree.css("*"))
    except Exception:  # noqa: BLE001
        pass
    shot_pal = []
    try:
        shot_pal = screenshot_palette(rend["screenshot"])
    except Exception:  # noqa: BLE001
        pass
    return {
        "engine": rend["engine"], "ms": rend["ms"], "status": rend["status"],
        "requests": reqs[:1500], "request_types": sorted(by_type.values(), key=lambda x: -x["count"]),
        "request_hosts": hosts.most_common(40), "console": rend["console"],
        "timing": col.get("timing"), "paints": col.get("paints"), "page": col.get("page"),
        "visible_colors": vis_list[:80], "contrast": pairs[:60], "screenshot_palette": shot_pal,
        "elements_rendered": col.get("counts", {}).get("elements"), "elements_visible": col.get("counts", {}).get("visible"),
        "elements_raw": raw_count, "raw_bytes": len(f.get("raw") or b""), "rendered_bytes": len(html.encode("utf-8", "replace")),
        "globals": col.get("globals", []),
    }


def _merge_natural_sizes(items: list[dict], rendered: list[dict]) -> None:
    by = {r["src"]: r for r in rendered if r.get("src")}
    for it in items:
        r = by.get(it["url"])
        if r:
            it["natural"] = [r["w"], r["h"]]
            it["displayed"] = [r["dw"], r["dh"]]


def _palette(css: dict, rend: dict | None) -> list[dict]:
    if rend and rend.get("visible_colors"):
        return C.group([{"hex": c["hex"], "weight": c["weight"]} for c in rend["visible_colors"]], 6, 16)
    cols = [c for c in css["colors"] if c["alpha"] >= 0.5]
    return C.group([{"hex": c["hex"], "weight": c["count"]} for c in cols], 7, 16)


def _counts(r: dict) -> dict:
    return {
        "elements": r["dom"]["stats"]["elements"], "words": r["text"]["stats"]["words"],
        "paragraphs": len(r["paragraphs"]), "headings": len(r["headings"]["items"]), "links": r["links"]["total"],
        "images": r["images"]["total"], "svgs": r["images"]["svg_total"], "colors": len(r["css"]["colors"]),
        "fonts": len(r["css"]["fonts"]), "tables": r["tables"]["total"], "forms": len(r["forms"]["items"]),
        "scripts": len(r["scripts"]["external"]) + len(r["scripts"]["inline"]),
        "stylesheets": len(r["scripts"]["stylesheets"]), "meta": len(r["meta"]["meta_tags"]),
        "tech": len(r["tech"]), "structured": sum(r["structured"]["counts"].values()),
        "emails": len(r["contacts"]["emails"]), "phones": len(r["contacts"]["phones"]),
        "social": len(r["contacts"]["social"]), "comments": r["dom"]["stats"]["comments"],
        "media": len(r["media"]["videos"]) + len(r["media"]["audios"]) + len(r["media"]["iframes"]),
        "lists": len(r["blocks"]["lists"]), "requests": len((r.get("render") or {}).get("requests", [])),
        "variables": r["css"]["variable_count"], "parse_errors": r["parse_errors"]["total"],
    }


# ---------------------------------------------------------------------------------------------
def _save(sid: str, result: dict, html: str, f: dict, rend: dict | None) -> None:
    d = DATA / sid
    d.mkdir(parents=True, exist_ok=True)
    (d / "result.json").write_text(json.dumps(result, ensure_ascii=False, default=str), encoding="utf-8")
    (d / "page.html").write_text(html, encoding="utf-8")
    if rend:
        (d / "raw.html").write_text(f["text"], encoding="utf-8")
        (d / "shot.jpg").write_bytes(rend["screenshot"])
    _prune()


def _prune() -> None:
    dirs = sorted((p for p in DATA.iterdir() if p.is_dir()), key=lambda p: p.stat().st_mtime, reverse=True)
    for p in dirs[KEEP:]:
        shutil.rmtree(p, ignore_errors=True)


def load(sid: str) -> dict | None:
    if not re.fullmatch(r"[0-9a-f]{10}", sid or ""):
        return None
    p = DATA / sid / "result.json"
    if not p.exists():
        return None
    return json.loads(p.read_text(encoding="utf-8"))


def page_html(sid: str, which: str = "page") -> str | None:
    if not re.fullmatch(r"[0-9a-f]{10}", sid or "") or which not in ("page", "raw"):
        return None
    p = DATA / sid / f"{which}.html"
    return p.read_text(encoding="utf-8") if p.exists() else None


def shot_path(sid: str) -> Path | None:
    if not re.fullmatch(r"[0-9a-f]{10}", sid or ""):
        return None
    p = DATA / sid / "shot.jpg"
    return p if p.exists() else None


def history(limit: int = 30) -> list[dict]:
    out = []
    dirs = sorted((p for p in DATA.iterdir() if p.is_dir()), key=lambda p: p.stat().st_mtime, reverse=True)
    for p in dirs[:limit]:
        rp = p / "result.json"
        if not rp.exists():
            continue
        try:
            with rp.open(encoding="utf-8") as fh:
                r = json.load(fh)
        except Exception:  # noqa: BLE001
            continue
        icon = (r.get("meta", {}).get("icons") or [{}])[0].get("href")
        out.append({"id": r["id"], "url": r["final_url"], "title": r.get("meta", {}).get("title"),
                    "created": r["created"], "rendered": r.get("rendered"), "icon": icon,
                    "elements": r.get("counts", {}).get("elements"), "palette": [c["hex"] for c in r.get("palette", [])[:5]]})
    return out


def delete(sid: str) -> bool:
    if not re.fullmatch(r"[0-9a-f]{10}", sid or ""):
        return False
    p = DATA / sid
    if p.exists():
        shutil.rmtree(p, ignore_errors=True)
        return True
    return False
