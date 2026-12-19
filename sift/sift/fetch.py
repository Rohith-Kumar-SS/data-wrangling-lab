"""HTTP fetching with browser TLS impersonation (curl_cffi) and a manual redirect trail."""
from __future__ import annotations

import asyncio
import time
from urllib.parse import urljoin, urlsplit

from bs4.dammit import UnicodeDammit
from curl_cffi.requests import AsyncSession

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
HEADERS = {
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}
HTTP_VERSIONS = {1: "HTTP/1.0", 2: "HTTP/1.1", 3: "HTTP/2", 4: "HTTP/2", 30: "HTTP/3", 31: "HTTP/3"}
MAX_BYTES = 15 * 1024 * 1024
REDIRECT_CODES = {301, 302, 303, 307, 308}


class FetchError(Exception):
    pass


def normalize_url(raw: str) -> str:
    raw = (raw or "").strip()
    if not raw:
        raise FetchError("Enter a web address.")
    if "://" not in raw:
        raw = "https://" + raw.lstrip("/")
    parts = urlsplit(raw)
    if parts.scheme not in ("http", "https"):
        raise FetchError("Only http and https addresses can be scraped.")
    if not parts.netloc:
        raise FetchError("That address has no host name.")
    return raw


def session(timeout: float = 20) -> AsyncSession:
    return AsyncSession(impersonate="chrome", timeout=timeout, headers=HEADERS, max_redirects=0)


def _hdrs(r) -> list[list[str]]:
    out = []
    try:
        for k, v in r.headers.multi_items():
            out.append([k.lower(), v])
    except Exception:
        for k, v in r.headers.items():
            out.append([k.lower(), v])
    return out


async def fetch_page(url: str, timeout: float = 20) -> dict:
    """Fetch a page, following redirects by hand so every hop is recorded."""
    url = normalize_url(url)
    hops: list[dict] = []
    insecure = False
    t_start = time.perf_counter()
    async with session(timeout) as s:
        cur = url
        r = None
        for _ in range(12):
            t0 = time.perf_counter()
            try:
                r = await s.get(cur, allow_redirects=False, verify=not insecure)
            except Exception as e:  # noqa: BLE001
                msg = str(e)
                if not insecure and ("SSL" in msg or "certificate" in msg.lower()):
                    insecure = True
                    continue
                raise FetchError(_friendly(msg, cur)) from e
            ms = round((time.perf_counter() - t0) * 1000, 1)
            loc = r.headers.get("location")
            hops.append({"url": cur, "status": r.status_code, "reason": r.reason or "", "ms": ms,
                         "location": urljoin(cur, loc) if loc else None})
            if r.status_code in REDIRECT_CODES and loc:
                cur = urljoin(cur, loc)
                continue
            break
        assert r is not None
        body = r.content or b""
    total_ms = round((time.perf_counter() - t_start) * 1000, 1)
    truncated = len(body) > MAX_BYTES
    if truncated:
        body = body[:MAX_BYTES]
    headers = _hdrs(r)
    ctype = (r.headers.get("content-type") or "").lower()
    header_charset = None
    if "charset=" in ctype:
        header_charset = ctype.split("charset=")[-1].split(";")[0].strip().strip('"')
    text, encoding = decode(body, header_charset)
    try:
        cookies = r.headers.get_list("set-cookie")
    except Exception:
        cookies = [v for k, v in headers if k == "set-cookie"]
    return {
        "requested_url": url,
        "final_url": cur,
        "status": r.status_code,
        "reason": r.reason or "",
        "http_version": HTTP_VERSIONS.get(r.http_version, str(r.http_version)),
        "ip": getattr(r, "primary_ip", None),
        "port": getattr(r, "primary_port", None),
        "headers": headers,
        "set_cookies": cookies,
        "content_type": ctype,
        "bytes": len(body),
        "truncated": truncated,
        "encoding": encoding,
        "elapsed_ms": total_ms,
        "ttfb_ms": hops[-1]["ms"] if hops else None,
        "redirects": hops,
        "insecure_tls": insecure,
        "raw": body,
        "text": text,
    }


def decode(body: bytes, header_charset: str | None = None) -> tuple[str, str]:
    if not body:
        return "", header_charset or "utf-8"
    hints = [header_charset] if header_charset else []
    d = UnicodeDammit(body, hints, is_html=True)
    if d.unicode_markup is None:
        return body.decode("utf-8", "replace"), "utf-8"
    return d.unicode_markup, d.original_encoding or "utf-8"


async def fetch_text(s: AsyncSession, url: str, limit: int = 3 * 1024 * 1024) -> dict:
    """Small helper for sub-resources (CSS, robots, sitemaps); follows redirects."""
    t0 = time.perf_counter()
    try:
        r = await s.get(url, allow_redirects=True, max_redirects=6, verify=False)
        body = (r.content or b"")[:limit]
        ctype = (r.headers.get("content-type") or "").lower()
        text, _ = decode(body, None)
        return {"url": url, "final_url": str(r.url), "status": r.status_code, "content_type": ctype,
                "bytes": len(r.content or b""), "text": text, "ms": round((time.perf_counter() - t0) * 1000, 1)}
    except Exception as e:  # noqa: BLE001
        return {"url": url, "status": 0, "error": _friendly(str(e), url), "text": "", "bytes": 0,
                "ms": round((time.perf_counter() - t0) * 1000, 1)}


async def fetch_bytes(url: str, limit: int = 10 * 1024 * 1024, timeout: float = 20, referer: str | None = None):
    async with session(timeout) as s:
        h = {"Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8"}
        if referer:
            h["Referer"] = referer
        r = await s.get(url, allow_redirects=True, max_redirects=6, verify=False, headers=h)
        return r.status_code, (r.headers.get("content-type") or "").lower(), (r.content or b"")[:limit]


def _friendly(msg: str, url: str) -> str:
    host = urlsplit(url).netloc
    low = msg.lower()
    if "could not resolve" in low or "resolve host" in low:
        return f"Could not find {host}. Check the spelling of the address."
    if "timed out" in low or "timeout" in low:
        return f"{host} took too long to answer."
    if "connection refused" in low or "couldn't connect" in low or "failed to connect" in low:
        return f"{host} refused the connection."
    if "ssl" in low or "certificate" in low:
        return f"{host} has a broken HTTPS certificate."
    return f"Could not load {host}: {msg[:160]}"


async def gather_limited(coros, limit: int = 6):
    sem = asyncio.Semaphore(limit)

    async def run(c):
        async with sem:
            return await c

    return await asyncio.gather(*(run(c) for c in coros))
