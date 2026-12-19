"""Stylesheet analysis with tinycss2: colours, fonts, variables, media queries, rules."""
from __future__ import annotations

import re
from collections import Counter
from urllib.parse import urljoin

import tinycss2

from . import colors as C

GENERIC_FONTS = {"serif", "sans-serif", "monospace", "cursive", "fantasy", "system-ui", "ui-sans-serif",
                 "ui-serif", "ui-monospace", "ui-rounded", "emoji", "math", "fangsong", "-apple-system",
                 "blinkmacsystemfont", "inherit", "initial", "unset", "var"}
COLOR_PROP_GROUP = [
    ("text", ("color", "-webkit-text-fill-color", "caret-color", "text-decoration-color")),
    ("background", ("background", "background-color", "background-image")),
    ("border", ("border", "outline", "column-rule")),
    ("fill", ("fill", "stroke", "stop-color", "flood-color", "lighting-color")),
    ("shadow", ("box-shadow", "text-shadow", "drop-shadow")),
]
IMG_EXT = re.compile(r"\.(png|jpe?g|gif|webp|avif|svg|bmp|ico)(\?|#|$)", re.I)
URL_RE = re.compile(r"url\(\s*(['\"]?)([^'\")]+)\1\s*\)", re.I)
BP_RE = re.compile(r"(min|max)-width\s*:\s*([\d.]+)(px|em|rem)", re.I)


def prop_group(prop: str) -> str:
    p = prop.lower()
    if p.startswith("--"):
        return "variable"
    for g, keys in COLOR_PROP_GROUP:
        if any(p == k or p.startswith(k + "-") or p.startswith(k) for k in keys):
            return g
    return "other"


class CSSStats:
    def __init__(self) -> None:
        self.colors: dict[str, dict] = {}
        self.fonts: Counter = Counter()
        self.font_sizes: Counter = Counter()
        self.font_weights: Counter = Counter()
        self.line_heights: Counter = Counter()
        self.font_faces: list[dict] = []
        self.variables: dict[str, dict] = {}
        self.media: Counter = Counter()
        self.breakpoints: Counter = Counter()
        self.keyframes: list[str] = []
        self.gradients: Counter = Counter()
        self.shadows: Counter = Counter()
        self.radii: Counter = Counter()
        self.z_index: Counter = Counter()
        self.transitions = 0
        self.animations = 0
        self.properties: Counter = Counter()
        self.important = 0
        self.rules = 0
        self.selectors = 0
        self.declarations = 0
        self.id_selectors = 0
        self.imports: list[str] = []
        self.at_rules: Counter = Counter()
        self.bg_images: list[dict] = []
        self.files: list[dict] = []

    # -- colour bookkeeping --------------------------------------------------------------
    def add_color(self, raw: str, prop: str, source: str, weight: float = 1.0) -> None:
        rgba = C.parse(raw)
        if not rgba:
            return
        hx = C.to_hex(rgba)
        e = self.colors.get(hx)
        if not e:
            e = self.colors[hx] = {**C.info(rgba), "count": 0, "weight": 0.0, "props": Counter(),
                                   "sources": Counter(), "raw": []}
        e["count"] += 1
        e["weight"] += weight
        e["props"][prop_group(prop)] += 1
        e["sources"][source] += 1
        if raw not in e["raw"] and len(e["raw"]) < 6:
            e["raw"].append(raw)

    def scan_value(self, prop: str, value: str, source: str, base: str) -> None:
        prop = prop.lower()
        self.properties[prop] += 1
        self.declarations += 1
        v = value.strip()
        if prop.startswith("--"):
            var = self.variables.setdefault(prop, {"value": v[:200], "count": 0})
            var["count"] += 1
        for col in C.find_all(v):
            self.add_color(col, prop, source)
        if prop in ("font-family",):
            for fam in split_families(v):
                self.fonts[fam] += 1
        elif prop == "font":
            m = re.search(r"\d[\w.%]*(?:\s*/\s*[\w.%-]+)?\s+(.+)$", v)
            if m:
                for f in split_families(m.group(1)):
                    self.fonts[f] += 1
        elif prop == "font-size":
            self.font_sizes[v[:30]] += 1
        elif prop == "font-weight":
            self.font_weights[v[:20]] += 1
        elif prop == "line-height":
            self.line_heights[v[:20]] += 1
        elif prop in ("box-shadow", "text-shadow") and v not in ("none", "0"):
            self.shadows[v[:160]] += 1
        elif "radius" in prop:
            self.radii[v[:40]] += 1
        elif prop == "z-index":
            self.z_index[v[:12]] += 1
        elif prop.startswith("transition"):
            self.transitions += 1
        elif prop.startswith("animation"):
            self.animations += 1
        if "gradient(" in v:
            for g in re.findall(r"(?:repeating-)?(?:linear|radial|conic)-gradient\((?:[^()]|\([^()]*\))*\)", v):
                self.gradients[g[:300]] += 1
        if "url(" in v and prop.startswith(("background", "mask", "list-style", "content", "border-image", "cursor")):
            for _, u in URL_RE.findall(v):
                if u.startswith("data:") or IMG_EXT.search(u):
                    self.bg_images.append({"url": u if u.startswith("data:") else urljoin(base, u),
                                           "prop": prop, "source": source})

    # -- parsing ---------------------------------------------------------------------------
    def parse_sheet(self, css: str, source: str, base: str) -> dict:
        before = (self.rules, self.selectors, self.declarations, len(self.colors))
        rules = tinycss2.parse_stylesheet(css, skip_whitespace=True, skip_comments=True)
        self._walk(rules, source, base, media=None)
        return {"rules": self.rules - before[0], "selectors": self.selectors - before[1],
                "declarations": self.declarations - before[2], "new_colors": len(self.colors) - before[3]}

    def _walk(self, rules, source: str, base: str, media: str | None) -> None:
        for rule in rules:
            if rule.type == "qualified-rule":
                prelude = tinycss2.serialize(rule.prelude).strip()
                if prelude and re.fullmatch(r"(?:from|to|[\d.]+%)(?:\s*,\s*(?:from|to|[\d.]+%))*", prelude):
                    # keyframe step
                    self._decls(rule.content, source, base)
                    continue
                self.rules += 1
                sels = [s for s in prelude.split(",") if s.strip()]
                self.selectors += len(sels)
                self.id_selectors += sum(1 for s in sels if "#" in s)
                self._decls(rule.content, source, base)
            elif rule.type == "at-rule":
                kw = rule.lower_at_keyword
                self.at_rules[kw] += 1
                prelude = tinycss2.serialize(rule.prelude).strip()
                if kw == "media":
                    self.media[prelude[:120]] += 1
                    for mm, num, unit in BP_RE.findall(prelude):
                        px = float(num) * (16 if unit.lower() in ("em", "rem") else 1)
                        self.breakpoints[f"{mm}-width {round(px)}px"] += 1
                    if rule.content:
                        self._walk(tinycss2.parse_rule_list(rule.content, skip_whitespace=True, skip_comments=True),
                                   source, base, prelude)
                elif kw in ("supports", "layer", "container", "document", "scope", "starting-style"):
                    if rule.content:
                        self._walk(tinycss2.parse_rule_list(rule.content, skip_whitespace=True, skip_comments=True),
                                   source, base, media)
                elif kw == "font-face" and rule.content:
                    face: dict = {}
                    for d in tinycss2.parse_declaration_list(rule.content, skip_whitespace=True, skip_comments=True):
                        if d.type == "declaration":
                            face[d.lower_name] = tinycss2.serialize(d.value).strip()
                    fam = face.get("font-family", "").strip("'\" ")
                    srcs = [urljoin(base, u) for _, u in URL_RE.findall(face.get("src", "")) if not u.startswith("data:")]
                    fmt = re.findall(r"format\(['\"]?([\w-]+)", face.get("src", ""))
                    self.font_faces.append({"family": fam, "weight": face.get("font-weight", "normal"),
                                            "style": face.get("font-style", "normal"),
                                            "display": face.get("font-display", ""),
                                            "unicode_range": face.get("unicode-range", "")[:60],
                                            "formats": sorted(set(fmt)), "src": srcs[:4], "source": source})
                elif kw in ("keyframes", "-webkit-keyframes", "-moz-keyframes"):
                    name = prelude.strip()
                    if name not in self.keyframes:
                        self.keyframes.append(name)
                    if rule.content:
                        self._walk(tinycss2.parse_rule_list(rule.content, skip_whitespace=True, skip_comments=True),
                                   source, base, media)
                elif kw == "import":
                    m = URL_RE.search(prelude) or re.search(r"['\"]([^'\"]+)['\"]", prelude)
                    if m:
                        self.imports.append(urljoin(base, m.groups()[-1]))

    def _decls(self, content, source: str, base: str) -> None:
        if not content:
            return
        for d in tinycss2.parse_declaration_list(content, skip_whitespace=True, skip_comments=True):
            if d.type != "declaration":
                continue
            if d.important:
                self.important += 1
            self.scan_value(d.lower_name if not d.name.startswith("--") else d.name, tinycss2.serialize(d.value), source, base)

    def parse_inline(self, style: str, source: str, base: str) -> None:
        for d in tinycss2.parse_declaration_list(style, skip_whitespace=True, skip_comments=True):
            if d.type == "declaration":
                if d.important:
                    self.important += 1
                self.scan_value(d.lower_name if not d.name.startswith("--") else d.name, tinycss2.serialize(d.value), source, base)

    # -- output ----------------------------------------------------------------------------
    def result(self) -> dict:
        cols = []
        for e in self.colors.values():
            cols.append({**{k: v for k, v in e.items() if k not in ("props", "sources")},
                         "props": dict(e["props"]), "sources": dict(e["sources"])})
        cols.sort(key=lambda c: -c["count"])
        resolved_vars = []
        for name, v in sorted(self.variables.items()):
            rgba = C.parse(v["value"])
            resolved_vars.append({"name": name, "value": v["value"], "count": v["count"],
                                  "color": C.to_hex(rgba) if rgba else None})
        return {
            "colors": cols,
            "fonts": [{"family": f, "count": n, "generic": f.lower() in GENERIC_FONTS} for f, n in self.fonts.most_common(40)],
            "font_sizes": self.font_sizes.most_common(30),
            "font_weights": self.font_weights.most_common(15),
            "line_heights": self.line_heights.most_common(15),
            "font_faces": self.font_faces[:120],
            "variables": resolved_vars[:600],
            "variable_count": len(self.variables),
            "media": self.media.most_common(40),
            "breakpoints": sorted(self.breakpoints.most_common(40), key=lambda x: int(re.findall(r"\d+", x[0])[0])),
            "keyframes": self.keyframes[:80],
            "gradients": self.gradients.most_common(30),
            "shadows": self.shadows.most_common(20),
            "radii": self.radii.most_common(20),
            "z_index": sorted(self.z_index.most_common(30), key=lambda x: _int(x[0])),
            "properties": self.properties.most_common(50),
            "stats": {"rules": self.rules, "selectors": self.selectors, "declarations": self.declarations,
                      "important": self.important, "id_selectors": self.id_selectors,
                      "transitions": self.transitions, "animations": self.animations,
                      "unique_properties": len(self.properties), "at_rules": dict(self.at_rules)},
            "imports": self.imports[:30],
            "bg_images": dedupe(self.bg_images, "url")[:300],
            "files": self.files,
        }


def split_families(v: str) -> list[str]:
    out = []
    for part in v.split(","):
        f = part.strip().strip("'\"").strip()
        if f and not f.startswith("var(") and len(f) < 60:
            out.append(f)
    return out


def dedupe(items: list[dict], key: str) -> list[dict]:
    seen, out = set(), []
    for it in items:
        if it[key] in seen:
            continue
        seen.add(it[key])
        out.append(it)
    return out


def _int(s: str) -> int:
    try:
        return int(s)
    except ValueError:
        return 10 ** 9


def google_fonts(hrefs: list[str]) -> list[dict]:
    out = []
    from urllib.parse import parse_qs, urlsplit
    for h in hrefs:
        if "fonts.googleapis.com" not in h:
            continue
        q = parse_qs(urlsplit(h).query)
        for fam in q.get("family", []):
            for f in fam.split("|"):
                name, _, spec = f.partition(":")
                out.append({"family": name.replace("+", " "), "spec": spec[:120], "href": h})
    return out
