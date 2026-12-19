"""Same-site crawler: breadth-first, concurrent, robots-aware, builds a link graph."""
from __future__ import annotations

import asyncio
import json
import re
import time
import uuid
from pathlib import Path
from urllib import robotparser
from urllib.parse import urldefrag, urljoin, urlsplit

from selectolax.lexbor import LexborHTMLParser

from .extract import FILE_EXT, reg_domain
from .fetch import decode, normalize_url, session

DATA = Path(__file__).resolve().parent.parent / "data" / "crawls"
DATA.mkdir(parents=True, exist_ok=True)
SKIP_PATH = re.compile(r"/(?:wp-json|feed|xmlrpc\.php|cdn-cgi)/|[?&](?:replytocom|share)=", re.I)


def _norm(u: str) -> str:
    u = urldefrag(u)[0]
    p = urlsplit(u)
    path = p.path or "/"
    return f"{p.scheme}://{p.netloc.lower()}{path}" + (f"?{p.query}" if p.query else "")


async def crawl(start: str, limit: int = 25, depth: int = 3, robots: bool = True, emit=None) -> dict:
    start = normalize_url(start)
    cid = uuid.uuid4().hex[:10]
    limit = max(1, min(int(limit), 300))
    depth = max(0, min(int(depth), 8))
    host = urlsplit(start).hostname or ""
    dom = reg_domain(start)
    pages: dict[str, dict] = {}
    edges: list[list[str]] = []
    queued = {_norm(start)}
    queue: asyncio.Queue = asyncio.Queue()
    await queue.put((_norm(start), 0, None))
    rp = None
    t_start = time.perf_counter()
    sem = asyncio.Semaphore(6)

    async with session(15) as s:
        if robots:
            try:
                r = await s.get(f"{urlsplit(start).scheme}://{urlsplit(start).netloc}/robots.txt", allow_redirects=True,
                                max_redirects=4, verify=False)
                if r.status_code == 200:
                    rp = robotparser.RobotFileParser()
                    rp.parse((r.text or "").splitlines())
            except Exception:  # noqa: BLE001
                rp = None

        async def visit(url: str, d: int, parent: str | None):
            async with sem:
                t0 = time.perf_counter()
                rec = {"url": url, "depth": d, "parent": parent}
                if rp and not rp.can_fetch("*", url):
                    rec.update(status="blocked", title=None, ms=0)
                    return rec, []
                try:
                    resp = await s.get(url, allow_redirects=True, max_redirects=6, verify=False)
                except Exception as e:  # noqa: BLE001
                    rec.update(status=0, error=str(e)[:120], ms=round((time.perf_counter() - t0) * 1000))
                    return rec, []
                ms = round((time.perf_counter() - t0) * 1000)
                ctype = (resp.headers.get("content-type") or "").lower()
                body = resp.content or b""
                rec.update(status=resp.status_code, ms=ms, bytes=len(body), type=ctype.split(";")[0],
                           final=_norm(str(resp.url)))
                if "html" not in ctype:
                    return rec, []
                text, _ = decode(body[:6_000_000])
                tree = LexborHTMLParser(text)
                title = tree.css_first("title")
                desc = tree.css_first('meta[name="description"]')
                h1 = tree.css_first("h1")
                canon = tree.css_first('link[rel="canonical"]')
                robots_meta = tree.css_first('meta[name="robots"]')
                lang = tree.css_first("html")
                for n in tree.css("script, style, noscript, template"):
                    n.decompose()
                words = len((tree.body.text(separator=" ") if tree.body else "").split())
                out = []
                ext = 0
                for a in tree.css("a[href]"):
                    href = (a.attributes.get("href") or "").strip()
                    if not href or href.startswith(("#", "mailto:", "tel:", "javascript:", "data:")):
                        continue
                    u = _norm(urljoin(str(resp.url), href))
                    p = urlsplit(u)
                    if p.scheme not in ("http", "https"):
                        continue
                    same = p.hostname == host or reg_domain(u) == dom
                    if not same:
                        ext += 1
                        continue
                    if FILE_EXT.search(p.path) or SKIP_PATH.search(u):
                        continue
                    out.append(u)
                out = list(dict.fromkeys(out))
                rec.update(title=(title.text(strip=True) if title else None),
                           description=(desc.attributes.get("content") if desc else None),
                           h1=(h1.text(strip=True)[:200] if h1 else None),
                           canonical=(canon.attributes.get("href") if canon else None),
                           noindex="noindex" in ((robots_meta.attributes.get("content") or "").lower() if robots_meta else ""),
                           lang=(lang.attributes.get("lang") if lang else None), words=words,
                           links_internal=len(out), links_external=ext, images=len(tree.css("img")))
                return rec, out

        active: set[asyncio.Task] = set()
        while (not queue.empty() or active) and len(pages) < limit:
            while not queue.empty() and len(active) < 6 and len(pages) + len(active) < limit:
                url, d, parent = await queue.get()
                active.add(asyncio.create_task(visit(url, d, parent)))
            if not active:
                break
            done, _ = await asyncio.wait(active, return_when=asyncio.FIRST_COMPLETED)
            for t in done:
                active.discard(t)
                rec, outs = t.result()
                pages[rec["url"]] = rec
                for u in outs:
                    edges.append([rec["url"], u])
                    if u not in queued and rec["depth"] < depth:
                        queued.add(u)
                        await queue.put((u, rec["depth"] + 1, rec["url"]))
                if emit:
                    await emit("page", {**rec, "n": len(pages), "queued": len(queued)})
        for t in active:
            t.cancel()

    crawled = set(pages)
    result = {
        "id": cid, "start": start, "host": host, "created": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "limit": limit, "depth": depth, "robots": robots, "ms": round((time.perf_counter() - t_start) * 1000),
        "pages": list(pages.values()), "edges": [e for e in edges if e[1] in crawled],
        "discovered": len(queued), "uncrawled": sorted(queued - crawled)[:2000],
    }
    statuses: dict = {}
    for p in pages.values():
        statuses[str(p.get("status"))] = statuses.get(str(p.get("status")), 0) + 1
    result["statuses"] = statuses
    inbound: dict[str, int] = {}
    for a, b in result["edges"]:
        if a != b:
            inbound[b] = inbound.get(b, 0) + 1
    for p in result["pages"]:
        p["inbound"] = inbound.get(p["url"], 0)
    (DATA / f"{cid}.json").write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    return result


def load(cid: str) -> dict | None:
    if not re.fullmatch(r"[0-9a-f]{10}", cid or ""):
        return None
    p = DATA / f"{cid}.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None
