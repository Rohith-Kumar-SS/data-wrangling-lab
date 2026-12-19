"""Live selector playground: CSS (soupsieve), XPath (lxml), regex, and parsel chains over a stored page."""
from __future__ import annotations

import re
import time

import lxml.html
from bs4 import BeautifulSoup, Tag
from lxml import etree
from parsel import Selector

LIMIT = 500


def _css_path(el: Tag) -> str:
    parts = []
    while el is not None and isinstance(el, Tag) and el.name not in ("[document]",):
        if el.get("id"):
            parts.append(f"{el.name}#{el['id']}")
            break
        sibs = [s for s in el.parent.find_all(el.name, recursive=False)] if el.parent else []
        parts.append(f"{el.name}:nth-of-type({sibs.index(el) + 1})" if len(sibs) > 1 else el.name)
        el = el.parent
    return " > ".join(reversed(parts))


def _el_row(el: Tag) -> dict:
    outer = str(el)
    return {"tag": el.name, "text": " ".join(el.get_text(" ").split())[:400],
            "attrs": {k: (" ".join(v) if isinstance(v, list) else str(v))[:300] for k, v in el.attrs.items()},
            "html": outer[:1500], "chars": len(outer), "path": _css_path(el)}


def run(html: str, mode: str, expr: str, flags: str = "") -> dict:
    expr = (expr or "").strip()
    if not expr:
        return {"ok": False, "error": "Type a selector."}
    t0 = time.perf_counter()
    try:
        if mode == "css":
            soup = BeautifulSoup(html, "lxml")
            found = soup.select(expr, limit=LIMIT + 1)
            rows = [_el_row(e) for e in found[:LIMIT]]
            total = len(soup.select(expr)) if len(found) > LIMIT else len(found)
            kind, lib = "elements", "BeautifulSoup · soupsieve"
        elif mode == "xpath":
            root = lxml.html.document_fromstring(html.encode("utf-8", "replace"))
            res = root.xpath(expr)
            lib = "lxml XPath 1.0"
            if not isinstance(res, list):
                return {"ok": True, "kind": "value", "value": res if not isinstance(res, float) or not res.is_integer() else int(res),
                        "total": 1, "rows": [], "ms": _ms(t0), "lib": lib}
            total = len(res)
            rows = []
            kind = "elements"
            for r in res[:LIMIT]:
                if isinstance(r, etree._Element) and isinstance(r.tag, str):
                    outer = etree.tostring(r, encoding="unicode", method="html", with_tail=False)
                    rows.append({"tag": r.tag, "text": " ".join(r.text_content().split())[:400],
                                 "attrs": {k: v[:300] for k, v in r.attrib.items()}, "html": outer[:1500],
                                 "chars": len(outer), "path": root.getroottree().getpath(r)})
                else:
                    kind = "values"
                    rows.append({"value": str(r)[:1500]})
        elif mode == "regex":
            fl = 0
            if "i" in flags:
                fl |= re.I
            if "m" in flags:
                fl |= re.M
            if "s" in flags:
                fl |= re.S
            target = html
            if "t" in flags:
                soup = BeautifulSoup(html, "lxml")
                for x in soup(["script", "style", "noscript"]):
                    x.decompose()
                target = soup.get_text("\n")
            rx = re.compile(expr, fl)
            rows = []
            total = 0
            for m in rx.finditer(target):
                total += 1
                if len(rows) < LIMIT:
                    s, e = m.span()
                    rows.append({"value": m.group(0)[:600], "groups": [g[:200] if g else g for g in m.groups()][:10],
                                 "before": target[max(0, s - 60):s][-60:], "after": target[e:e + 60], "pos": s})
                if total > 20000:
                    break
            kind, lib = "matches", "Python re"
        elif mode == "parsel":
            sel = Selector(text=html)
            # chain syntax:  css:a::attr(href)  or  xpath://h1/text()  or plain css
            if expr.startswith("xpath:"):
                res = sel.xpath(expr[6:].strip())
            else:
                res = sel.css(expr[4:].strip() if expr.startswith("css:") else expr)
            vals = res.getall()
            total = len(vals)
            rows = [{"value": v[:1500]} for v in vals[:LIMIT]]
            kind, lib = "values", "parsel (Scrapy selectors)"
        else:
            return {"ok": False, "error": "Unknown mode."}
    except re.error as e:
        return {"ok": False, "error": f"Regex error: {e}"}
    except Exception as e:  # noqa: BLE001
        msg = str(e).split("\n")[0][:300]
        return {"ok": False, "error": f"Selector error: {msg}"}
    return {"ok": True, "kind": kind, "total": total, "rows": rows, "ms": _ms(t0), "lib": lib,
            "capped": total > LIMIT}


def _ms(t0: float) -> float:
    return round((time.perf_counter() - t0) * 1000, 1)
