"""DOM tree, DOM statistics and a side-by-side comparison of HTML parsers."""
from __future__ import annotations

import sys
import time
from collections import Counter

import html5lib
import lxml.html
from bs4 import BeautifulSoup, Comment, Doctype, NavigableString, Tag
from html5lib.constants import E as HTML5_ERRORS
from selectolax.lexbor import LexborHTMLParser

TREE_CAP = 9000
DEPRECATED = {"font", "center", "marquee", "frame", "frameset", "big", "strike", "tt", "blink", "acronym",
              "applet", "basefont", "dir", "isindex", "noframes", "spacer", "u"}
EVENTS_PREFIX = "on"
SKIP_TEXT_PARENTS = {"script", "style", "noscript", "template"}


def _short(v, n: int = 140) -> str:
    if isinstance(v, list):
        v = " ".join(v)
    v = str(v)
    return v if len(v) <= n else v[:n] + "…"


class Walker:
    def __init__(self) -> None:
        self.emitted = 0
        self.tags: Counter = Counter()
        self.attrs: Counter = Counter()
        self.classes: Counter = Counter()
        self.ids: Counter = Counter()
        self.data_attrs: Counter = Counter()
        self.aria: Counter = Counter()
        self.roles: Counter = Counter()
        self.events: Counter = Counter()
        self.custom: Counter = Counter()
        self.deprecated: Counter = Counter()
        self.inline_styles = 0
        self.text_nodes = 0
        self.comments: list[str] = []
        self.max_depth = 0
        self.depth_sum = 0
        self.elements = 0
        self.depth_hist: Counter = Counter()
        self.empty = 0
        self.hidden = 0

    def node(self, el: Tag, depth: int) -> dict:
        self.elements += 1
        self.depth_sum += depth
        self.depth_hist[depth] += 1
        self.max_depth = max(self.max_depth, depth)
        name = el.name
        self.tags[name] += 1
        if "-" in name:
            self.custom[name] += 1
        if name in DEPRECATED:
            self.deprecated[name] += 1
        attrs = {}
        for k, v in el.attrs.items():
            self.attrs[k] += 1
            if k == "class":
                for c in (v if isinstance(v, list) else str(v).split()):
                    self.classes[c] += 1
            elif k == "id":
                self.ids[str(v)] += 1
            elif k == "style":
                self.inline_styles += 1
            elif k == "role":
                self.roles[str(v)] += 1
            elif k == "hidden" or (k == "aria-hidden" and v == "true"):
                self.hidden += 1
            if k.startswith("data-"):
                self.data_attrs[k] += 1
            elif k.startswith("aria-"):
                self.aria[k] += 1
            elif k.startswith(EVENTS_PREFIX) and len(k) > 4 and k.isalpha():
                self.events[k] += 1
            attrs[k] = _short(v, 400 if k in ("href", "src") else 140)
        out: dict = {"t": name}
        if attrs:
            out["a"] = attrs
        kids = []
        desc = 0
        has_content = False
        for ch in el.children:
            if isinstance(ch, Tag):
                has_content = True
                if self.emitted >= TREE_CAP:
                    sub = self.node_count_only(ch, depth + 1)
                    desc += sub
                    if kids and "more" in kids[-1]:
                        kids[-1]["more"] += sub
                    else:
                        kids.append({"more": sub})
                    continue
                self.emitted += 1
                k = self.node(ch, depth + 1)
                desc += 1 + k.get("d", 0)
                kids.append(k)
            elif isinstance(ch, Comment):
                txt = str(ch).strip()
                if len(self.comments) < 300 and txt:
                    self.comments.append(_short(txt, 400))
                if self.emitted < TREE_CAP:
                    self.emitted += 1
                    kids.append({"m": _short(txt, 160)})
            elif isinstance(ch, Doctype):
                continue
            elif isinstance(ch, NavigableString):
                txt = str(ch).strip()
                if txt:
                    has_content = True
                    if name not in SKIP_TEXT_PARENTS:
                        self.text_nodes += 1
                    if self.emitted < TREE_CAP:
                        self.emitted += 1
                        kids.append({"x": _short(" ".join(txt.split()), 200)})
        if not has_content and name not in ("img", "br", "hr", "input", "meta", "link", "source", "track",
                                            "wbr", "area", "col", "embed", "param", "base", "iframe", "svg",
                                            "path", "use", "circle", "rect", "line", "polygon", "polyline",
                                            "ellipse", "stop", "textarea", "video", "audio", "canvas", "script"):
            self.empty += 1
        if kids:
            out["c"] = kids
        if desc:
            out["d"] = desc
        return out

    def node_count_only(self, el: Tag, depth: int) -> int:
        """Count (and gather stats for) a subtree we will not emit."""
        cap_before = self.emitted
        self.emitted = TREE_CAP  # keep everything below in count-only mode
        n = self.node(el, depth)
        self.emitted = cap_before
        return 1 + n.get("d", 0)


def analyze_dom(soup: BeautifulSoup) -> dict:
    old = sys.getrecursionlimit()
    sys.setrecursionlimit(max(old, 20000))
    try:
        w = Walker()
        root_el = soup.find("html") or soup
        doctype = next((str(x) for x in soup.contents if isinstance(x, Doctype)), None)
        if isinstance(root_el, Tag) and root_el.name == "html":
            tree = w.node(root_el, 0)
        else:
            tree = {"t": "#document", "c": [w.node(c, 0) for c in soup.children if isinstance(c, Tag)]}
    finally:
        sys.setrecursionlimit(old)
    dupe_ids = [[i, n] for i, n in w.ids.items() if n > 1]
    return {
        "tree": tree,
        "doctype": doctype,
        "truncated": w.elements > TREE_CAP,
        "stats": {
            "elements": w.elements, "text_nodes": w.text_nodes, "comments": len(w.comments),
            "max_depth": w.max_depth, "avg_depth": round(w.depth_sum / max(w.elements, 1), 1),
            "unique_tags": len(w.tags), "attributes": sum(w.attrs.values()), "unique_classes": len(w.classes),
            "ids": len(w.ids), "duplicate_ids": len(dupe_ids), "inline_styles": w.inline_styles,
            "inline_events": sum(w.events.values()), "custom_elements": sum(w.custom.values()),
            "deprecated": sum(w.deprecated.values()), "empty_elements": w.empty, "hidden": w.hidden,
        },
        "tags": w.tags.most_common(),
        "attributes": w.attrs.most_common(60),
        "classes": w.classes.most_common(80),
        "ids": sorted(w.ids)[:500],
        "duplicate_ids": dupe_ids[:100],
        "data_attributes": w.data_attrs.most_common(60),
        "aria": w.aria.most_common(40),
        "roles": w.roles.most_common(40),
        "events": w.events.most_common(30),
        "custom_elements": w.custom.most_common(60),
        "deprecated": w.deprecated.most_common(),
        "comments": w.comments,
        "depth_histogram": sorted(w.depth_hist.items()),
    }


# ---------------------------------------------------------------------------------------
# Parser comparison
# ---------------------------------------------------------------------------------------

def _bs_depth(soup) -> int:
    best = 0
    stack = [(soup, 0)]
    while stack:
        el, d = stack.pop()
        best = max(best, d)
        for ch in el.children:
            if isinstance(ch, Tag):
                stack.append((ch, d + 1))
    return best


def compare_parsers(html: str) -> dict:
    rows = []
    tag_maps: dict[str, Counter] = {}
    size = len(html)

    def bs(parser: str, label: str, lib: str):
        t0 = time.perf_counter()
        s = BeautifulSoup(html, parser)
        ms = (time.perf_counter() - t0) * 1000
        tags = Counter(t.name for t in s.find_all(True))
        tag_maps[label] = tags
        rows.append({"parser": label, "lib": lib, "ms": round(ms, 2), "elements": sum(tags.values()),
                     "depth": _bs_depth(s), "text": len(s.get_text()),
                     "has_html": bool(s.find("html")), "has_body": bool(s.find("body"))})

    bs("lxml", "BeautifulSoup · lxml", "bs4 + lxml")
    bs("html.parser", "BeautifulSoup · html.parser", "bs4 + stdlib")
    if size < 3_000_000:
        bs("html5lib", "BeautifulSoup · html5lib", "bs4 + html5lib")

    t0 = time.perf_counter()
    root = lxml.html.document_fromstring(html.encode("utf-8", "replace")) if html.strip() else None
    ms = (time.perf_counter() - t0) * 1000
    if root is not None:
        els = [e for e in root.iter() if isinstance(e.tag, str)]
        tags = Counter(e.tag for e in els)
        tag_maps["lxml.html"] = tags
        depth = max((len(list(e.iterancestors())) for e in els[:20000]), default=0)
        rows.append({"parser": "lxml.html", "lib": "lxml (libxml2)", "ms": round(ms, 2), "elements": len(els),
                     "depth": depth, "text": len(root.text_content()), "has_html": True,
                     "has_body": root.find("body") is not None})

    t0 = time.perf_counter()
    lex = LexborHTMLParser(html)
    ms = (time.perf_counter() - t0) * 1000
    tags = Counter(n.tag for n in lex.root.traverse(include_text=False) if not n.tag.startswith("-")) if lex.root else Counter()
    tag_maps["selectolax · lexbor"] = tags
    rows.append({"parser": "selectolax · lexbor", "lib": "selectolax (C)", "ms": round(ms, 2),
                 "elements": sum(tags.values()), "depth": None,
                 "text": len(lex.body.text()) if lex.body else 0, "has_html": True, "has_body": lex.body is not None})

    # Tags where parsers disagree
    all_tags = set().union(*tag_maps.values()) if tag_maps else set()
    diffs = []
    for t in all_tags:
        vals = {k: m.get(t, 0) for k, m in tag_maps.items()}
        if len(set(vals.values())) > 1:
            diffs.append({"tag": t, "counts": vals, "spread": max(vals.values()) - min(vals.values())})
    diffs.sort(key=lambda d: -d["spread"])
    fastest = min(rows, key=lambda r: r["ms"])["parser"] if rows else None
    return {"rows": rows, "diffs": diffs[:40], "fastest": fastest, "bytes": size}


def html5_errors(html: str, limit: int = 400) -> dict:
    """Spec parse errors from the html5lib tokenizer (what browsers silently repair)."""
    if len(html) > 3_000_000:
        return {"skipped": True, "errors": [], "total": 0, "by_code": []}
    p = html5lib.HTMLParser(tree=html5lib.getTreeBuilder("etree"), namespaceHTMLElements=False)
    try:
        p.parse(html)
    except Exception as e:  # noqa: BLE001
        return {"skipped": True, "reason": str(e)[:200], "errors": [], "total": 0, "by_code": []}
    lines = html.splitlines()
    out = []
    codes: Counter = Counter()
    for (line, col), code, data in p.errors:
        codes[code] += 1
        if len(out) >= limit:
            continue
        try:
            msg = HTML5_ERRORS.get(code, code) % (data or {})
        except Exception:  # noqa: BLE001
            msg = code
        src = lines[line - 1] if 0 < line <= len(lines) else ""
        start = max(0, col - 60)
        out.append({"line": line, "col": col, "code": code, "message": msg,
                    "context": src[start: col + 60].strip()[:160]})
    return {"skipped": False, "errors": out, "total": len(p.errors), "by_code": codes.most_common(20)}
