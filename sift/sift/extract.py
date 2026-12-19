"""Content extraction: metadata, text, headings, links, images, media, forms, tables, scripts, contacts."""
from __future__ import annotations

import re
from collections import Counter
from urllib.parse import urljoin, urlsplit

import tldextract
from bs4 import BeautifulSoup, Tag

_TLD = tldextract.TLDExtract(suffix_list_urls=(), cache_dir=None)

FILE_EXT = re.compile(r"\.(pdf|zip|rar|7z|gz|tar|docx?|xlsx?|pptx?|csv|txt|json|xml|mp3|mp4|mov|avi|mkv|wav|"
                      r"exe|msi|dmg|apk|iso|epub|odt|ods|rtf|svg|png|jpe?g|gif|webp)(\?|#|$)", re.I)
IMG_EXT = re.compile(r"\.(png|jpe?g|gif|webp|avif|svg|bmp|ico|tiff?)(\?|#|$)", re.I)
EMAIL_RE = re.compile(r"(?<![\w.+-])[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9.-]{1,180}\.[A-Za-z]{2,24}(?![\w-])")
PHONE_RE = re.compile(r"(?<![\w/.-])(?:\+\d{1,3}[\s.-]?)?(?:\(\d{2,5}\)[\s.-]?)?\d{2,5}(?:[\s.-]\d{2,5}){1,4}(?![\w/-])")
PHONE_CTX = re.compile(r"(phone|tel\b|telephone|call|mobile|mob\b|contact|fax|whatsapp|helpline|toll|ph\b|☎|📞)")
SOCIAL = {
    "facebook.com": "Facebook", "fb.com": "Facebook", "instagram.com": "Instagram", "twitter.com": "X / Twitter",
    "x.com": "X / Twitter", "linkedin.com": "LinkedIn", "youtube.com": "YouTube", "youtu.be": "YouTube",
    "tiktok.com": "TikTok", "github.com": "GitHub", "gitlab.com": "GitLab", "pinterest.com": "Pinterest",
    "reddit.com": "Reddit", "t.me": "Telegram", "telegram.me": "Telegram", "wa.me": "WhatsApp",
    "whatsapp.com": "WhatsApp", "discord.gg": "Discord", "discord.com": "Discord", "medium.com": "Medium",
    "threads.net": "Threads", "snapchat.com": "Snapchat", "behance.net": "Behance", "dribbble.com": "Dribbble",
    "vimeo.com": "Vimeo", "twitch.tv": "Twitch", "mastodon.social": "Mastodon", "bsky.app": "Bluesky",
    "tumblr.com": "Tumblr", "quora.com": "Quora", "stackoverflow.com": "Stack Overflow", "kaggle.com": "Kaggle",
    "huggingface.co": "Hugging Face", "spotify.com": "Spotify", "soundcloud.com": "SoundCloud",
}
EMBEDS = {"youtube": "YouTube", "youtu.be": "YouTube", "vimeo": "Vimeo", "google.com/maps": "Google Maps",
          "maps.google": "Google Maps", "twitter.com": "X / Twitter", "x.com": "X / Twitter", "facebook.com": "Facebook",
          "instagram.com": "Instagram", "spotify.com": "Spotify", "soundcloud.com": "SoundCloud",
          "docs.google.com": "Google Docs", "calendar.google": "Google Calendar", "codepen.io": "CodePen",
          "typeform": "Typeform", "loom.com": "Loom", "figma.com": "Figma", "recaptcha": "reCAPTCHA",
          "googletagmanager": "Google Tag Manager", "doubleclick": "DoubleClick"}
LANDMARKS = ("nav", "header", "footer", "aside", "main", "form")
STOP = set("""a about above after again against all am an and any are as at be because been before being below between
both but by can could did do does doing down during each few for from further had has have having he her here hers
herself him himself his how i if in into is it its itself just me more most my myself no nor not now of off on once
only or other our ours ourselves out over own same she should so some such than that the their theirs them themselves
then there these they this those through to too under until up very was we were what when where which while who whom
why will with would you your yours yourself yourselves also may us one get new like use used using via within without
can't don't isn't it's we're you're i'm s t""".split())


def clean(s: str | None) -> str:
    return " ".join((s or "").split())


def reg_domain(url_or_host: str) -> str:
    host = urlsplit(url_or_host).hostname if "://" in url_or_host else url_or_host
    ext = _TLD(host or "")
    return ext.top_domain_under_public_suffix or (host or "") if hasattr(ext, "top_domain_under_public_suffix") \
        else (ext.registered_domain or host or "")


def landmark(el: Tag) -> str | None:
    for p in el.parents:
        if not isinstance(p, Tag):
            continue
        if p.name in LANDMARKS:
            return p.name
        role = p.get("role")
        if role in ("navigation", "banner", "contentinfo", "complementary", "main"):
            return {"navigation": "nav", "banner": "header", "contentinfo": "footer",
                    "complementary": "aside", "main": "main"}[role]
    return None


def attr(el: Tag, name: str) -> str | None:
    v = el.get(name)
    if isinstance(v, list):
        v = " ".join(v)
    return v


# ---------------------------------------------------------------------------------------------
def meta(soup: BeautifulSoup, base: str) -> dict:
    head_meta = []
    og, tw, other_social = {}, {}, {}
    named: dict[str, str] = {}
    for m in soup.find_all("meta"):
        a = {k: (" ".join(v) if isinstance(v, list) else v) for k, v in m.attrs.items()}
        head_meta.append(a)
        key = (a.get("property") or a.get("name") or a.get("itemprop") or a.get("http-equiv") or "").strip()
        content = a.get("content", "")
        if not key:
            continue
        kl = key.lower()
        if kl.startswith("og:"):
            og.setdefault(kl, content)
        elif kl.startswith("twitter:"):
            tw.setdefault(kl, content)
        elif kl.split(":")[0] in ("fb", "article", "al", "product", "music", "video", "book", "profile"):
            other_social.setdefault(kl, content)
        named.setdefault(kl, content)
    links = []
    icons, feeds, alternates, hints = [], [], [], []
    canonical = manifest = None
    for l in soup.find_all("link"):
        rel = " ".join(l.get("rel", [])) if isinstance(l.get("rel"), list) else (l.get("rel") or "")
        href = l.get("href")
        absu = urljoin(base, href) if href else None
        item = {"rel": rel, "href": absu, "type": l.get("type"), "media": l.get("media"),
                "sizes": attr(l, "sizes"), "hreflang": l.get("hreflang"), "as": l.get("as"),
                "crossorigin": l.get("crossorigin")}
        links.append({k: v for k, v in item.items() if v})
        rl = rel.lower()
        if "icon" in rl:
            icons.append({"href": absu, "rel": rel, "sizes": attr(l, "sizes"), "type": l.get("type")})
        if rl == "canonical" and not canonical:
            canonical = absu
        if rl == "manifest":
            manifest = absu
        if "alternate" in rl and l.get("type") in ("application/rss+xml", "application/atom+xml", "application/feed+json"):
            feeds.append({"href": absu, "type": l.get("type"), "title": l.get("title")})
        elif "alternate" in rl and l.get("hreflang"):
            alternates.append({"href": absu, "hreflang": l.get("hreflang")})
        if any(x in rl for x in ("preconnect", "dns-prefetch", "preload", "prefetch", "modulepreload", "prerender")):
            hints.append({"rel": rel, "href": absu, "as": l.get("as")})
    html_el = soup.find("html")
    charset = None
    cm = soup.find("meta", charset=True)
    if cm:
        charset = cm.get("charset")
    elif named.get("content-type"):
        ct = named["content-type"]
        charset = ct.split("charset=")[-1] if "charset=" in ct else None
    base_el = soup.find("base", href=True)
    title_el = soup.find("title")
    return {
        "title": clean(title_el.get_text()) if title_el else None,
        "description": named.get("description"),
        "keywords": named.get("keywords"),
        "author": named.get("author"),
        "generator": named.get("generator"),
        "robots": named.get("robots"),
        "googlebot": named.get("googlebot"),
        "viewport": named.get("viewport"),
        "theme_color": named.get("theme-color"),
        "color_scheme": named.get("color-scheme"),
        "referrer": named.get("referrer"),
        "lang": html_el.get("lang") if html_el else None,
        "dir": html_el.get("dir") if html_el else None,
        "charset": charset,
        "canonical": canonical,
        "base_href": urljoin(base, base_el["href"]) if base_el else None,
        "manifest": manifest,
        "icons": icons,
        "feeds": feeds,
        "alternates": alternates,
        "resource_hints": hints[:80],
        "og": og, "twitter": tw, "social_other": other_social,
        "meta_tags": head_meta[:300],
        "link_tags": links[:300],
        "verification": {k: v for k, v in named.items() if "verification" in k or "site-verification" in k},
    }


# ---------------------------------------------------------------------------------------------
def headings(soup: BeautifulSoup) -> dict:
    items = []
    for h in soup.find_all(re.compile(r"^h[1-6]$")):
        txt = clean(h.get_text(" "))
        items.append({"level": int(h.name[1]), "text": txt, "id": h.get("id"), "empty": not txt})
    issues = []
    h1 = sum(1 for h in items if h["level"] == 1)
    if h1 == 0:
        issues.append("No h1 heading")
    elif h1 > 1:
        issues.append(f"{h1} h1 headings")
    prev = 0
    for h in items:
        if prev and h["level"] > prev + 1:
            issues.append(f"Skips from h{prev} to h{h['level']}: “{h['text'][:50]}”")
        prev = h["level"]
    if any(h["empty"] for h in items):
        issues.append(f"{sum(1 for h in items if h['empty'])} empty headings")
    counts = Counter(f"h{h['level']}" for h in items)
    return {"items": items[:1500], "counts": {f"h{i}": counts.get(f"h{i}", 0) for i in range(1, 7)}, "issues": issues[:30]}


# ---------------------------------------------------------------------------------------------
def links(soup: BeautifulSoup, base: str, page_url: str) -> dict:
    page_dom = reg_domain(page_url)
    page_host = urlsplit(page_url).hostname
    rows: list[dict] = []
    seen: Counter = Counter()
    for a in soup.find_all(["a", "area"]):
        href = a.get("href")
        if href is None:
            continue
        href = href.strip()
        text = clean(a.get_text(" "))
        if not text:
            img = a.find("img")
            text = clean(img.get("alt")) if img and img.get("alt") else ""
        label = text or clean(a.get("aria-label")) or clean(a.get("title"))
        low = href.lower()
        absu = urljoin(base, href)
        if low.startswith("#") or (absu.split("#")[0] == page_url.split("#")[0] and "#" in href):
            kind = "anchor"
        elif low.startswith("mailto:"):
            kind = "email"
        elif low.startswith("tel:") or low.startswith("sms:"):
            kind = "phone"
        elif low.startswith("javascript:"):
            kind = "script"
        elif low.startswith("data:"):
            kind = "data"
        elif FILE_EXT.search(urlsplit(absu).path) or a.has_attr("download"):
            kind = "file"
        else:
            kind = "page"
        host = urlsplit(absu).hostname or ""
        if kind in ("page", "file", "anchor"):
            dom = reg_domain(host) if host else page_dom
            scope = "internal" if (host == page_host or dom == page_dom) else "external"
        else:
            scope = "—"
        rel = " ".join(a.get("rel", [])) if isinstance(a.get("rel"), list) else (a.get("rel") or "")
        seen[absu] += 1
        rows.append({
            "url": absu, "href": href[:500], "text": label[:200], "kind": kind, "scope": scope,
            "host": host, "rel": rel, "target": a.get("target"), "title": clean(a.get("title"))[:160] or None,
            "nofollow": "nofollow" in rel, "landmark": landmark(a), "img": bool(a.find("img")),
            "noopener": ("noopener" in rel or "noreferrer" in rel),
        })
    for r in rows:
        r["times"] = seen[r["url"]]
    ext_domains = Counter(reg_domain(r["host"]) for r in rows if r["scope"] == "external" and r["host"])
    kinds = Counter(r["kind"] for r in rows)
    return {
        "items": rows[:5000], "total": len(rows), "unique": len(seen),
        "internal": sum(1 for r in rows if r["scope"] == "internal"),
        "external": sum(1 for r in rows if r["scope"] == "external"),
        "nofollow": sum(1 for r in rows if r["nofollow"]),
        "kinds": dict(kinds), "domains": ext_domains.most_common(60),
        "empty_text": sum(1 for r in rows if not r["text"] and r["kind"] == "page"),
    }


# ---------------------------------------------------------------------------------------------
def _srcset(v: str | None, base: str) -> list[dict]:
    out = []
    for part in (v or "").split(","):
        bits = part.strip().split()
        if not bits:
            continue
        u = bits[0]
        d = bits[1] if len(bits) > 1 else "1x"
        if u.startswith("data:") and len(u) > 200:
            continue
        out.append({"url": urljoin(base, u), "descriptor": d})
    return out


def _fmt(url: str, mime: str | None = None) -> str:
    if url.startswith("data:"):
        return url[5:].split(";")[0].split(",")[0].replace("image/", "") or "data"
    m = IMG_EXT.search(urlsplit(url).path)
    if m:
        e = m.group(1).lower()
        return "jpg" if e == "jpeg" else e
    if mime:
        return mime.replace("image/", "")
    return "?"


def images(soup: BeautifulSoup, base: str) -> dict:
    rows: list[dict] = []
    for img in soup.find_all("img"):
        src = img.get("src") or ""
        lazy = None
        for k in ("data-src", "data-lazy-src", "data-original", "data-lazy", "data-srcset", "data-url"):
            if img.get(k):
                lazy = img.get(k).split(",")[0].split()[0]
                break
        real = lazy if (lazy and (not src or src.startswith("data:") and len(src) < 400)) else src
        if not real:
            continue
        absu = real if real.startswith("data:") else urljoin(base, real)
        srcset = _srcset(img.get("srcset") or img.get("data-srcset"), base)
        pic = img.find_parent("picture")
        sources = []
        if pic:
            for s in pic.find_all("source"):
                sources.append({"type": s.get("type"), "media": s.get("media"), "srcset": _srcset(s.get("srcset"), base)[:6]})
        fig = img.find_parent("figure")
        cap = clean(fig.find("figcaption").get_text(" ")) if fig and fig.find("figcaption") else None
        alt = img.get("alt")
        rows.append({
            "url": absu if not absu.startswith("data:") or len(absu) < 6000 else absu[:6000],
            "is_data": absu.startswith("data:"),
            "alt": alt, "alt_missing": alt is None, "title": img.get("title"),
            "width": img.get("width"), "height": img.get("height"),
            "loading": img.get("loading"), "decoding": img.get("decoding"), "fetchpriority": img.get("fetchpriority"),
            "srcset": srcset[:12], "sources": sources, "lazy": bool(lazy) or img.get("loading") == "lazy",
            "format": _fmt(absu), "caption": cap, "landmark": landmark(img),
            "class": attr(img, "class"),
        })
    svgs = []
    for s in soup.find_all("svg"):
        if s.find_parent("svg"):
            continue
        markup = str(s)
        t = s.find("title")
        svgs.append({"markup": markup if len(markup) < 25000 else None, "chars": len(markup),
                     "viewBox": s.get("viewBox") or s.get("viewbox"), "title": clean(t.get_text()) if t else None,
                     "label": s.get("aria-label"), "class": attr(s, "class"), "width": s.get("width"),
                     "height": s.get("height")})
    fmts = Counter(r["format"] for r in rows)
    return {
        "items": rows[:3000], "total": len(rows), "svgs": svgs[:400], "svg_total": len(svgs),
        "formats": fmts.most_common(),
        "missing_alt": sum(1 for r in rows if r["alt_missing"]),
        "empty_alt": sum(1 for r in rows if r["alt"] == ""),
        "lazy": sum(1 for r in rows if r["lazy"]),
        "no_dimensions": sum(1 for r in rows if not (r["width"] and r["height"])),
        "unique": len({r["url"] for r in rows}),
    }


# ---------------------------------------------------------------------------------------------
def media(soup: BeautifulSoup, base: str) -> dict:
    vids, auds, frames, embeds = [], [], [], []
    for v in soup.find_all("video"):
        srcs = [urljoin(base, s.get("src")) for s in v.find_all("source") if s.get("src")]
        if v.get("src"):
            srcs.insert(0, urljoin(base, v.get("src")))
        vids.append({"sources": srcs, "poster": urljoin(base, v["poster"]) if v.get("poster") else None,
                     "autoplay": v.has_attr("autoplay"), "muted": v.has_attr("muted"), "loop": v.has_attr("loop"),
                     "controls": v.has_attr("controls"), "tracks": [t.get("srclang") or t.get("label") for t in v.find_all("track")]})
    for a in soup.find_all("audio"):
        srcs = [urljoin(base, s.get("src")) for s in a.find_all("source") if s.get("src")]
        if a.get("src"):
            srcs.insert(0, urljoin(base, a.get("src")))
        auds.append({"sources": srcs, "autoplay": a.has_attr("autoplay"), "controls": a.has_attr("controls")})
    for f in soup.find_all("iframe"):
        src = f.get("src") or f.get("data-src") or ""
        absu = urljoin(base, src) if src else ""
        kind = next((v for k, v in EMBEDS.items() if k in absu), "Frame")
        frames.append({"src": absu, "title": f.get("title"), "kind": kind, "width": f.get("width"),
                       "height": f.get("height"), "loading": f.get("loading"), "sandbox": attr(f, "sandbox"),
                       "allow": f.get("allow")})
    for e in soup.find_all(["embed", "object"]):
        src = e.get("src") or e.get("data")
        embeds.append({"tag": e.name, "src": urljoin(base, src) if src else None, "type": e.get("type")})
    return {"videos": vids[:200], "audios": auds[:200], "iframes": frames[:200], "embeds": embeds[:100],
            "canvas": len(soup.find_all("canvas")), "maps": len(soup.find_all("map"))}


# ---------------------------------------------------------------------------------------------
def _label_for(soup: BeautifulSoup, el: Tag) -> str | None:
    if el.get("id"):
        lab = soup.find("label", attrs={"for": el.get("id")})
        if lab:
            return clean(lab.get_text(" "))
    p = el.find_parent("label")
    if p:
        return clean(p.get_text(" "))
    return el.get("aria-label") or el.get("title")


def _field(soup: BeautifulSoup, el: Tag) -> dict:
    f = {"tag": el.name, "type": el.get("type") or ("text" if el.name == "input" else el.name),
         "name": el.get("name"), "id": el.get("id"), "label": _label_for(soup, el),
         "placeholder": el.get("placeholder"), "required": el.has_attr("required"),
         "autocomplete": el.get("autocomplete"), "pattern": el.get("pattern"), "disabled": el.has_attr("disabled")}
    if el.name == "input" and (f["type"] in ("hidden", "submit", "button", "checkbox", "radio", "reset")):
        f["value"] = (el.get("value") or "")[:120]
    if el.name == "select":
        f["options"] = [clean(o.get_text()) for o in el.find_all("option")][:60]
    if el.name == "button":
        f["text"] = clean(el.get_text(" "))[:80]
    return {k: v for k, v in f.items() if v not in (None, False, "")} | {"tag": el.name}


def forms(soup: BeautifulSoup, base: str) -> dict:
    out = []
    for fm in soup.find_all("form"):
        fields = [_field(soup, el) for el in fm.find_all(["input", "select", "textarea", "button"])]
        action = fm.get("action")
        out.append({"action": urljoin(base, action) if action else base, "method": (fm.get("method") or "get").upper(),
                    "id": fm.get("id"), "name": fm.get("name"), "enctype": fm.get("enctype"),
                    "role": guess_form(fields), "fields": fields[:200]})
    loose = [_field(soup, el) for el in soup.find_all(["input", "select", "textarea"]) if not el.find_parent("form")]
    buttons = [clean(b.get_text(" "))[:80] or b.get("aria-label") or "(icon)" for b in soup.find_all("button")]
    return {"items": out[:100], "loose_fields": loose[:200], "buttons": buttons[:300],
            "total_fields": sum(len(f["fields"]) for f in out) + len(loose)}


def guess_form(fields: list[dict]) -> str:
    types = {f.get("type") for f in fields}
    names = " ".join((f.get("name") or "") + " " + (f.get("label") or "") for f in fields).lower()
    if "password" in types:
        return "Sign-up" if ("confirm" in names or "register" in names or len([t for t in fields if t.get("type") == "password"]) > 1) else "Login"
    if "search" in types or "search" in names or names.strip() in ("q", "s"):
        return "Search"
    if "email" in types and len(fields) <= 3:
        return "Newsletter"
    if "message" in names or "textarea" in {f["tag"] for f in fields}:
        return "Contact"
    return "Form"


# ---------------------------------------------------------------------------------------------
def tables(soup: BeautifulSoup) -> dict:
    out = []
    for t in soup.find_all("table"):
        if t.find_parent("table"):
            continue
        rows = []
        head = []
        thead = t.find("thead")
        if thead:
            tr = thead.find("tr")
            if tr:
                head = [clean(c.get_text(" ")) for c in tr.find_all(["th", "td"])]
        for tr in t.find_all("tr"):
            if thead and tr.find_parent("thead"):
                continue
            if tr.find_parent("table") is not t:
                continue
            cells = [clean(c.get_text(" "))[:300] for c in tr.find_all(["td", "th"], recursive=False)]
            if not cells:
                continue
            if not head and all(c.name == "th" for c in tr.find_all(["td", "th"], recursive=False)):
                head = cells
                continue
            rows.append(cells)
        if not rows and not head:
            continue
        width = max([len(head)] + [len(r) for r in rows]) if (rows or head) else 0
        cap = t.find("caption")
        layout = (len(rows) <= 1 and width <= 2 and not head) or t.get("role") == "presentation"
        out.append({"caption": clean(cap.get_text(" ")) if cap else None, "headers": head, "rows": rows[:400],
                    "row_count": len(rows), "col_count": width, "id": t.get("id"), "class": attr(t, "class"),
                    "layout": layout})
    return {"items": out[:80], "total": len(out)}


def lists_and_blocks(soup: BeautifulSoup) -> dict:
    lists = []
    for l in soup.find_all(["ul", "ol"]):
        if l.find_parent(["ul", "ol"]):
            continue
        items = [clean(li.get_text(" "))[:240] for li in l.find_all("li", recursive=False)]
        items = [i for i in items if i]
        if items:
            lists.append({"type": l.name, "items": items[:120], "count": len(items), "landmark": landmark(l)})
    dls = []
    for dl in soup.find_all("dl"):
        pairs = []
        for dt in dl.find_all("dt"):
            dd = dt.find_next_sibling("dd")
            pairs.append([clean(dt.get_text(" "))[:200], clean(dd.get_text(" "))[:400] if dd else ""])
        if pairs:
            dls.append(pairs[:80])
    quotes = [{"text": clean(q.get_text(" "))[:1200], "cite": q.get("cite")} for q in soup.find_all("blockquote")]
    code = []
    for pre in soup.find_all("pre"):
        c = pre.find("code")
        cls = attr(c or pre, "class") or ""
        lang = next((x.split("-", 1)[1] for x in cls.split() if x.startswith(("language-", "lang-"))), None)
        code.append({"lang": lang, "code": (c or pre).get_text()[:6000]})
    inline_code = Counter(clean(c.get_text()) for c in soup.find_all("code") if not c.find_parent("pre"))
    times = [{"datetime": t.get("datetime"), "text": clean(t.get_text(" "))} for t in soup.find_all("time")]
    abbr = [{"abbr": clean(a.get_text()), "title": a.get("title")} for a in soup.find_all("abbr") if a.get("title")]
    details = [{"summary": clean(d.find("summary").get_text(" ")) if d.find("summary") else "",
                "text": clean(d.get_text(" "))[:600]} for d in soup.find_all("details")]
    addresses = [clean(a.get_text(" "))[:400] for a in soup.find_all("address")]
    emphasis = Counter(clean(e.get_text(" "))[:120] for e in soup.find_all(["strong", "b", "em", "mark"]) if clean(e.get_text()))
    return {"lists": lists[:200], "definitions": dls[:60], "quotes": quotes[:100], "code": code[:80],
            "inline_code": inline_code.most_common(60), "times": times[:200], "abbr": abbr[:100],
            "details": details[:100], "addresses": addresses[:30], "emphasis": emphasis.most_common(60)}


# ---------------------------------------------------------------------------------------------
def scripts_styles(soup: BeautifulSoup, base: str, page_url: str) -> dict:
    page_dom = reg_domain(page_url)
    ext, inline, data = [], [], []
    for s in soup.find_all("script"):
        typ = (s.get("type") or "text/javascript").lower()
        if s.get("src"):
            u = urljoin(base, s["src"])
            host = urlsplit(u).hostname or ""
            ext.append({"url": u, "type": typ, "async": s.has_attr("async"), "defer": s.has_attr("defer"),
                        "module": typ == "module", "nomodule": s.has_attr("nomodule"),
                        "integrity": bool(s.get("integrity")), "crossorigin": s.get("crossorigin"),
                        "host": host, "third_party": bool(host) and reg_domain(host) != page_dom,
                        "in_head": bool(s.find_parent("head"))})
        else:
            body = s.string or s.get_text() or ""
            if "json" in typ:
                data.append({"type": typ, "id": s.get("id"), "chars": len(body), "preview": body[:600]})
            else:
                inline.append({"type": typ, "id": s.get("id"), "chars": len(body), "preview": body.strip()[:400]})
    sheets = []
    for l in soup.find_all("link"):
        rel = " ".join(l.get("rel", [])).lower() if isinstance(l.get("rel"), list) else (l.get("rel") or "").lower()
        if "stylesheet" in rel and l.get("href"):
            sheets.append({"url": urljoin(base, l["href"]), "media": l.get("media"), "integrity": bool(l.get("integrity")),
                           "in_head": bool(l.find_parent("head"))})
    blocks = [{"chars": len(st.get_text()), "media": st.get("media")} for st in soup.find_all("style")]
    return {"external": ext[:400], "inline": inline[:200], "data": data[:60], "stylesheets": sheets[:200],
            "style_blocks": blocks[:200], "noscript": len(soup.find_all("noscript")),
            "inline_js_chars": sum(i["chars"] for i in inline), "inline_css_chars": sum(b["chars"] for b in blocks),
            "third_party_hosts": Counter(e["host"] for e in ext if e["third_party"]).most_common(40)}


# ---------------------------------------------------------------------------------------------
def contacts(soup: BeautifulSoup, text: str, html: str, link_rows: list[dict]) -> dict:
    emails: dict[str, str] = {}
    phones: dict[str, str] = {}
    for r in link_rows:
        if r["kind"] == "email":
            e = r["href"][7:].split("?")[0].strip()
            if e:
                emails.setdefault(e.lower(), "mailto link")
        elif r["kind"] == "phone":
            p = r["href"].split(":", 1)[1].strip()
            if p:
                phones.setdefault(p, "tel link")
    for m in EMAIL_RE.findall(text + " " + html[:2_000_000]):
        low = m.lower()
        if re.search(r"\.(png|jpe?g|gif|webp|svg|css|js)$", low) or "@2x" in low or "@3x" in low or low.endswith(".wixpress.com") \
                or "sentry" in low or low.startswith(("example@", "user@", "your@", "name@", "email@")):
            continue
        emails.setdefault(low, "text")
    for m in PHONE_RE.finditer(text):
        val = m.group(0).strip()
        digits = re.sub(r"\D", "", val)
        if not 8 <= len(digits) <= 15:
            continue
        if re.fullmatch(r"(?:19|20)\d{2}[-/.]\d{1,2}[-/.]\d{1,2}|\d{1,2}[-/.]\d{1,2}[-/.](?:19|20)?\d{2}|\d{4}\s*[-–]\s*\d{4}", val):
            continue
        ctx = text[max(0, m.start() - 48):m.start()].lower()
        if val.startswith("+") or "(" in val or PHONE_CTX.search(ctx):
            phones.setdefault(val, "text")
    social: dict[str, dict] = {}
    for r in link_rows:
        host = (r["host"] or "").lower().removeprefix("www.").removeprefix("m.")
        for dom, net in SOCIAL.items():
            if host == dom or host.endswith("." + dom):
                path = urlsplit(r["url"]).path.strip("/")
                if path and not path.startswith(("sharer", "share", "intent", "dialog", "plugins")):
                    social.setdefault(r["url"].split("?")[0], {"network": net, "url": r["url"].split("?")[0]})
    return {"emails": [{"value": k, "found": v} for k, v in emails.items()][:200],
            "phones": [{"value": k, "found": v} for k, v in phones.items()][:120],
            "social": list(social.values())[:120]}


# ---------------------------------------------------------------------------------------------
def word_freq(text: str, n: int = 50) -> list:
    words = re.findall(r"[^\W\d_][\w'’-]{2,}", text.lower())
    c = Counter(w.strip("'’-") for w in words if w not in STOP and len(w) > 2)
    return c.most_common(n)


def bigrams(text: str, n: int = 30) -> list:
    words = [w for w in re.findall(r"[^\W\d_][\w'’-]+", text.lower())]
    c: Counter = Counter()
    for a, b in zip(words, words[1:]):
        if a not in STOP and b not in STOP and len(a) > 2 and len(b) > 2:
            c[f"{a} {b}"] += 1
    return [x for x in c.most_common(n) if x[1] > 1]
