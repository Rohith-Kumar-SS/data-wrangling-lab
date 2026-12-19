"""Site-level files (robots.txt, sitemaps, well-known files, manifest) and security posture."""
from __future__ import annotations

import json
import re
from email.utils import parsedate_to_datetime
from http.cookies import SimpleCookie
from urllib import robotparser
from urllib.parse import urljoin, urlsplit

from lxml import etree

from .fetch import fetch_text, gather_limited, session

SEC_HEADERS = [
    ("strict-transport-security", "HSTS", "Forces HTTPS on return visits"),
    ("content-security-policy", "Content-Security-Policy", "Limits where scripts and content may load from"),
    ("x-frame-options", "X-Frame-Options", "Blocks the page being framed (clickjacking)"),
    ("x-content-type-options", "X-Content-Type-Options", "Stops MIME-type sniffing"),
    ("referrer-policy", "Referrer-Policy", "Controls what the Referer header leaks"),
    ("permissions-policy", "Permissions-Policy", "Limits camera, mic, geolocation and other APIs"),
    ("cross-origin-opener-policy", "Cross-Origin-Opener-Policy", "Isolates the browsing context"),
    ("cross-origin-resource-policy", "Cross-Origin-Resource-Policy", "Limits who may embed resources"),
    ("cross-origin-embedder-policy", "Cross-Origin-Embedder-Policy", "Needed for cross-origin isolation"),
]
LEAKY = ("server", "x-powered-by", "x-aspnet-version", "x-aspnetmvc-version", "x-generator", "via", "x-runtime")
WELL_KNOWN = ["/robots.txt", "/sitemap.xml", "/.well-known/security.txt", "/humans.txt", "/ads.txt", "/llms.txt",
              "/favicon.ico", "/.well-known/assetlinks.json", "/.well-known/apple-app-site-association"]


def parse_robots(text: str, url: str) -> dict:
    groups: list[dict] = []
    cur = None
    sitemaps = []
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line or ":" not in line:
            continue
        k, v = line.split(":", 1)
        k, v = k.strip().lower(), v.strip()
        if k == "user-agent":
            if cur is None or cur["rules"]:
                cur = {"agents": [], "rules": [], "crawl_delay": None}
                groups.append(cur)
            cur["agents"].append(v)
        elif k in ("allow", "disallow") and cur is not None:
            cur["rules"].append([k, v])
        elif k == "crawl-delay" and cur is not None:
            cur["crawl_delay"] = v
        elif k == "sitemap":
            sitemaps.append(v)
    rp = robotparser.RobotFileParser()
    rp.parse(text.splitlines())
    agents = {}
    for ua in ("*", "Googlebot", "Bingbot", "GPTBot", "ClaudeBot", "CCBot"):
        try:
            agents[ua] = rp.can_fetch(ua, url)
        except Exception:  # noqa: BLE001
            agents[ua] = None
    return {"groups": groups[:60], "sitemaps": sitemaps[:50], "can_fetch": agents,
            "lines": len(text.splitlines()), "text": text[:20000]}


def parse_sitemap(xml_text: str) -> dict:
    try:
        root = etree.fromstring(xml_text.encode("utf-8", "replace"), parser=etree.XMLParser(recover=True, huge_tree=True))
    except Exception as e:  # noqa: BLE001
        return {"kind": "invalid", "error": str(e)[:200], "urls": [], "sitemaps": [], "total": 0}
    if root is None:
        return {"kind": "invalid", "urls": [], "sitemaps": [], "total": 0}
    tag = etree.QName(root).localname
    def txt(el, name):
        for ch in el:
            if isinstance(ch.tag, str) and etree.QName(ch).localname == name:
                return (ch.text or "").strip()
        return None
    if tag == "sitemapindex":
        maps = [{"loc": txt(s, "loc"), "lastmod": txt(s, "lastmod")} for s in root if isinstance(s.tag, str)]
        return {"kind": "index", "sitemaps": maps[:500], "urls": [], "total": len(maps)}
    urls = []
    total = 0
    for u in root:
        if not isinstance(u.tag, str):
            continue
        total += 1
        if len(urls) < 1000:
            urls.append({"loc": txt(u, "loc"), "lastmod": txt(u, "lastmod"), "changefreq": txt(u, "changefreq"),
                         "priority": txt(u, "priority")})
    return {"kind": "urlset" if tag == "urlset" else tag, "urls": urls, "sitemaps": [], "total": total}


async def site_files(page_url: str, manifest_url: str | None) -> dict:
    p = urlsplit(page_url)
    origin = f"{p.scheme}://{p.netloc}"
    out: dict = {"origin": origin, "files": [], "robots": None, "sitemap": None, "manifest": None, "security_txt": None}
    async with session(8) as s:
        res = await gather_limited([fetch_text(s, origin + path, limit=2_000_000) for path in WELL_KNOWN], 6)
        by = dict(zip(WELL_KNOWN, res))
        for path, r in by.items():
            ok = r.get("status") == 200 and not _looks_html_404(path, r)
            out["files"].append({"path": path, "url": origin + path, "status": r.get("status"), "ok": ok,
                                 "bytes": r.get("bytes"), "type": r.get("content_type", "")[:60]})
        rb = by["/robots.txt"]
        if rb.get("status") == 200 and not _looks_html_404("/robots.txt", rb):
            out["robots"] = parse_robots(rb["text"], page_url)
        sm_urls = (out["robots"] or {}).get("sitemaps") or []
        sm_text = None
        sm_url = None
        if sm_urls:
            sm_url = sm_urls[0]
            r = await fetch_text(s, sm_url, limit=8_000_000)
            if r.get("status") == 200:
                sm_text = r["text"]
        if sm_text is None and by["/sitemap.xml"].get("status") == 200 and not _looks_html_404("/sitemap.xml", by["/sitemap.xml"]):
            sm_url, sm_text = origin + "/sitemap.xml", by["/sitemap.xml"]["text"]
        if sm_text:
            sm = parse_sitemap(sm_text)
            sm["url"] = sm_url
            if sm["kind"] == "index" and sm["sitemaps"]:
                child = sm["sitemaps"][0]["loc"]
                if child:
                    r = await fetch_text(s, child, limit=8_000_000)
                    if r.get("status") == 200:
                        c = parse_sitemap(r["text"])
                        sm["child"] = {"url": child, "total": c["total"], "urls": c["urls"][:500]}
            out["sitemap"] = sm
        st = by["/.well-known/security.txt"]
        if st.get("status") == 200 and not _looks_html_404("/.well-known/security.txt", st):
            out["security_txt"] = st["text"][:4000]
        for name in ("/llms.txt", "/humans.txt", "/ads.txt"):
            r = by[name]
            if r.get("status") == 200 and not _looks_html_404(name, r):
                out[name.strip("/").replace(".", "_")] = r["text"][:6000]
        if manifest_url:
            r = await fetch_text(s, manifest_url, limit=500_000)
            if r.get("status") == 200:
                try:
                    out["manifest"] = json.loads(r["text"])
                except ValueError:
                    out["manifest"] = {"_raw": r["text"][:2000]}
    return out


def _looks_html_404(path: str, r: dict) -> bool:
    if path.endswith((".txt", ".xml", ".json")) or "apple-app" in path:
        ctype = r.get("content_type", "")
        head = (r.get("text") or "")[:400].lower()
        return "text/html" in ctype and ("<html" in head or "<!doctype" in head)
    return False


# ---------------------------------------------------------------------------------------------
def parse_cookie(raw: str) -> dict:
    c = SimpleCookie()
    try:
        c.load(raw)
    except Exception:  # noqa: BLE001
        pass
    name = raw.split("=", 1)[0].strip()
    low = raw.lower()
    attrs = {p.split("=", 1)[0].strip().lower(): (p.split("=", 1)[1].strip() if "=" in p else True)
             for p in raw.split(";")[1:] if p.strip()}
    exp = attrs.get("expires")
    expires = None
    if isinstance(exp, str):
        try:
            expires = parsedate_to_datetime(exp).isoformat()
        except Exception:  # noqa: BLE001
            expires = exp
    return {"name": name, "domain": attrs.get("domain"), "path": attrs.get("path"), "expires": expires,
            "max_age": attrs.get("max-age"), "secure": "secure" in attrs, "httponly": "httponly" in attrs,
            "samesite": attrs.get("samesite") if isinstance(attrs.get("samesite"), str) else None,
            "session": not exp and "max-age" not in attrs, "value_chars": len(raw.split(";")[0].split("=", 1)[-1]),
            "third_party_hint": "domain=" in low}


def security(fetch: dict, page_url: str, scripts: dict, link_rows: list[dict], images: list[dict],
             iframes: list[dict], forms_: list[dict]) -> dict:
    h = {}
    for k, v in fetch["headers"]:
        h[k] = (h[k] + ", " + v) if k in h else v
    https = page_url.startswith("https://")
    present = []
    for key, label, why in SEC_HEADERS:
        val = h.get(key)
        present.append({"header": label, "key": key, "value": val, "ok": bool(val), "why": why})
    csp = []
    if h.get("content-security-policy"):
        for part in h["content-security-policy"].split(";"):
            bits = part.strip().split()
            if bits:
                csp.append({"directive": bits[0], "sources": bits[1:40]})
    leaks = [{"header": k, "value": h[k]} for k in LEAKY if h.get(k)]
    mixed = []
    if https:
        for s in scripts.get("external", []):
            if s["url"].startswith("http://"):
                mixed.append({"kind": "script", "url": s["url"]})
        for s in scripts.get("stylesheets", []):
            if s["url"].startswith("http://"):
                mixed.append({"kind": "stylesheet", "url": s["url"]})
        for i in images:
            if i["url"].startswith("http://"):
                mixed.append({"kind": "image", "url": i["url"]})
        for f in iframes:
            if (f.get("src") or "").startswith("http://"):
                mixed.append({"kind": "iframe", "url": f["src"]})
    cookies = [parse_cookie(c) for c in fetch.get("set_cookies", [])]
    third_party = [s for s in scripts.get("external", []) if s["third_party"]]
    no_sri = [s["url"] for s in third_party if not s["integrity"]]
    blank_unsafe = sum(1 for l in link_rows if l.get("target") == "_blank" and not l.get("noopener") and l["scope"] == "external")
    insecure_forms = [f["action"] for f in forms_ if f["action"].startswith("http://")]
    score = 0
    score += 25 if https else 0
    score += sum(8 for p in present[:6] if p["ok"])
    score += 10 if not mixed else 0
    score += 5 if not leaks else 0
    score += 5 if not insecure_forms else 0
    score += 7 if all(c["secure"] for c in cookies) else 0
    score = min(100, score)
    grade = "A" if score >= 85 else "B" if score >= 70 else "C" if score >= 55 else "D" if score >= 40 else "E"
    return {"https": https, "headers": present, "csp": csp, "leaks": leaks, "mixed": mixed[:100],
            "cookies": cookies, "sri_missing": no_sri[:60], "third_party_scripts": len(third_party),
            "blank_without_noopener": blank_unsafe, "insecure_forms": insecure_forms, "score": score, "grade": grade,
            "tls_warning": fetch.get("insecure_tls", False),
            "cors": h.get("access-control-allow-origin"), "cache_control": h.get("cache-control")}


def response_info(fetch: dict) -> dict:
    h = fetch["headers"]
    groups = {"caching": [], "security": [], "content": [], "server": [], "other": []}
    for k, v in h:
        if k in ("cache-control", "expires", "etag", "last-modified", "age", "vary", "pragma", "cf-cache-status", "x-cache"):
            groups["caching"].append([k, v])
        elif k in {x[0] for x in SEC_HEADERS} or k.startswith(("access-control", "x-xss")) or k == "set-cookie":
            groups["security"].append([k, v])
        elif k.startswith("content-") or k in ("transfer-encoding", "accept-ranges"):
            groups["content"].append([k, v])
        elif k in LEAKY or k in ("date", "alt-svc", "nel", "report-to", "server-timing", "cf-ray"):
            groups["server"].append([k, v])
        else:
            groups["other"].append([k, v])
    return {"status": fetch["status"], "reason": fetch["reason"], "http_version": fetch["http_version"],
            "ip": fetch.get("ip"), "port": fetch.get("port"), "bytes": fetch["bytes"], "encoding": fetch["encoding"],
            "content_type": fetch["content_type"], "elapsed_ms": fetch["elapsed_ms"], "ttfb_ms": fetch["ttfb_ms"],
            "redirects": fetch["redirects"], "headers": h, "groups": groups, "truncated": fetch["truncated"],
            "compression": dict(h).get("content-encoding")}
