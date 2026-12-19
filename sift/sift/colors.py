"""Colour parsing, conversion and grouping."""
from __future__ import annotations

import colorsys
import math
import re

import webcolors

NAMED = {n: webcolors.name_to_hex(n) for n in webcolors.names("css3")}
NAMED["rebeccapurple"] = "#663399"
SKIP_IDENTS = {"transparent", "currentcolor", "inherit", "initial", "unset", "revert", "none", "auto"}

NUM = r"[-+]?(?:\d+\.?\d*|\.\d+)(?:e[-+]?\d+)?"
FUNC_RE = re.compile(r"\b(rgba?|hsla?|hwb|oklab|oklch|lab|lch)\(\s*([^()]*)\)", re.I)
HEX_RE = re.compile(r"#([0-9a-fA-F]{8}|[0-9a-fA-F]{6}|[0-9a-fA-F]{3,4})\b")


def _num(tok: str, scale: float = 1.0, pct_of: float | None = None) -> float:
    tok = tok.strip()
    if tok.lower() == "none":
        return 0.0
    if tok.endswith("%"):
        v = float(tok[:-1])
        return v / 100 * (pct_of if pct_of is not None else 1.0)
    for unit, mul in (("deg", 1), ("grad", 0.9), ("rad", 180 / math.pi), ("turn", 360)):
        if tok.lower().endswith(unit):
            return float(tok[: -len(unit)]) * mul
    return float(tok) * scale


def _split_args(s: str) -> tuple[list[str], str | None]:
    s = s.replace(",", " ")
    alpha = None
    if "/" in s:
        s, alpha = s.split("/", 1)
        alpha = alpha.strip()
    return [p for p in s.split() if p], alpha


def _alpha(a: str | None) -> float:
    if a is None:
        return 1.0
    try:
        return max(0.0, min(1.0, _num(a)))
    except ValueError:
        return 1.0


def _clamp(v: float) -> int:
    return max(0, min(255, round(v)))


def _lin_to_srgb(c: float) -> float:
    c = max(0.0, min(1.0, c))
    return 12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055


def _oklab_rgb(L: float, a: float, b: float) -> tuple[int, int, int]:
    l_ = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3
    m_ = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3
    s_ = (L - 0.0894841775 * a - 1.2914855480 * b) ** 3
    r = 4.0767416621 * l_ - 3.3077115913 * m_ + 0.2309699292 * s_
    g = -1.2684380046 * l_ + 2.6097574011 * m_ - 0.3413193965 * s_
    bl = -0.0041960863 * l_ - 0.7034186147 * m_ + 1.7076147010 * s_
    return tuple(_clamp(_lin_to_srgb(x) * 255) for x in (r, g, bl))  # type: ignore[return-value]


def _lab_rgb(L: float, a: float, b: float) -> tuple[int, int, int]:
    fy = (L + 16) / 116
    fx = fy + a / 500
    fz = fy - b / 200
    e = 216 / 24389
    k = 24389 / 27
    x = fx ** 3 if fx ** 3 > e else (116 * fx - 16) / k
    y = ((L + 16) / 116) ** 3 if L > k * e else L / k
    z = fz ** 3 if fz ** 3 > e else (116 * fz - 16) / k
    x, y, z = x * 0.96422, y * 1.0, z * 0.82521  # D50
    # Bradford D50 -> D65
    X = 0.9554734527042182 * x - 0.023098536874261423 * y + 0.0632593086610217 * z
    Y = -0.028369706963208136 * x + 1.0099954580058226 * y + 0.021041398966943008 * z
    Z = 0.012314001688319899 * x - 0.020507696433477912 * y + 1.3303659366080753 * z
    r = 3.2409699419 * X - 1.5373831776 * Y - 0.4986107603 * Z
    g = -0.9692436363 * X + 1.8759675015 * Y + 0.0415550574 * Z
    bl = 0.0556300797 * X - 0.2039769589 * Y + 1.0569715142 * Z
    return tuple(_clamp(_lin_to_srgb(v) * 255) for v in (r, g, bl))  # type: ignore[return-value]


def parse(value: str) -> tuple[int, int, int, float] | None:
    """Parse one CSS colour string to (r, g, b, a). Returns None when it is not a colour."""
    v = value.strip().lower()
    if not v or v in SKIP_IDENTS:
        return None
    if v.startswith("#"):
        h = v[1:]
        if len(h) in (3, 4):
            h = "".join(c * 2 for c in h)
        if len(h) not in (6, 8) or not re.fullmatch(r"[0-9a-f]+", h):
            return None
        a = int(h[6:8], 16) / 255 if len(h) == 8 else 1.0
        return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), round(a, 3)
    if v in NAMED:
        h = NAMED[v]
        return int(h[1:3], 16), int(h[3:5], 16), int(h[5:7], 16), 1.0
    m = FUNC_RE.fullmatch(v)
    if not m:
        return None
    fn, body = m.group(1), m.group(2)
    if "var(" in body or "calc(" in body or "from " in body:
        return None
    args, alpha = _split_args(body)
    try:
        if fn in ("rgb", "rgba"):
            if len(args) == 4 and alpha is None:
                alpha = args.pop()
            if len(args) != 3:
                return None
            r, g, b = (_num(x, 1, 255) for x in args)
            return _clamp(r), _clamp(g), _clamp(b), _alpha(alpha)
        if fn in ("hsl", "hsla"):
            if len(args) == 4 and alpha is None:
                alpha = args.pop()
            if len(args) != 3:
                return None
            h = _num(args[0]) % 360
            s = _num(args[1], 0.01, 1)
            l_ = _num(args[2], 0.01, 1)
            r, g, b = colorsys.hls_to_rgb(h / 360, l_, s)
            return _clamp(r * 255), _clamp(g * 255), _clamp(b * 255), _alpha(alpha)
        if fn == "hwb":
            h = _num(args[0]) % 360
            w = _num(args[1], 0.01, 1)
            bk = _num(args[2], 0.01, 1)
            if w + bk >= 1:
                gray = w / (w + bk)
                return _clamp(gray * 255), _clamp(gray * 255), _clamp(gray * 255), _alpha(alpha)
            r, g, b = colorsys.hls_to_rgb(h / 360, 0.5, 1)
            f = lambda c: (c * (1 - w - bk) + w) * 255  # noqa: E731
            return _clamp(f(r)), _clamp(f(g)), _clamp(f(b)), _alpha(alpha)
        if fn == "oklab":
            L = _num(args[0], 1, 1)
            a = _num(args[1], 1, 0.4)
            b = _num(args[2], 1, 0.4)
            return (*_oklab_rgb(L, a, b), _alpha(alpha))
        if fn == "oklch":
            L = _num(args[0], 1, 1)
            C = _num(args[1], 1, 0.4)
            H = math.radians(_num(args[2]))
            return (*_oklab_rgb(L, C * math.cos(H), C * math.sin(H)), _alpha(alpha))
        if fn == "lab":
            return (*_lab_rgb(_num(args[0], 1, 100), _num(args[1], 1, 125), _num(args[2], 1, 125)), _alpha(alpha))
        if fn == "lch":
            L = _num(args[0], 1, 100)
            C = _num(args[1], 1, 150)
            H = math.radians(_num(args[2]))
            return (*_lab_rgb(L, C * math.cos(H), C * math.sin(H)), _alpha(alpha))
    except (ValueError, IndexError, ZeroDivisionError, OverflowError):
        return None
    return None


def find_all(text: str) -> list[str]:
    """Every colour-looking token in a CSS value or style string."""
    out: list[str] = []
    for m in HEX_RE.finditer(text):
        out.append(m.group(0))
    for m in FUNC_RE.finditer(text):
        out.append(m.group(0))
    for word in re.findall(r"(?<![-#\w])([a-zA-Z]{3,20})(?![-\w(])", text):
        if word.lower() in NAMED:
            out.append(word)
    return out


def to_hex(rgba) -> str:
    r, g, b, a = rgba
    h = "#%02x%02x%02x" % (r, g, b)
    if a < 1:
        h += "%02x" % round(a * 255)
    return h


def info(rgba) -> dict:
    r, g, b, a = rgba
    h, l_, s = colorsys.rgb_to_hls(r / 255, g / 255, b / 255)
    return {
        "hex": to_hex(rgba), "rgb": f"rgb({r}, {g}, {b})" if a >= 1 else f"rgba({r}, {g}, {b}, {a:g})",
        "hsl": f"hsl({round(h * 360)}, {round(s * 100)}%, {round(l_ * 100)}%)", "alpha": a,
        "lum": round(luminance((r, g, b)), 4), "name": nearest_name((r, g, b)),
    }


def luminance(rgb) -> float:
    def ch(c):
        c = c / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = rgb[:3]
    return 0.2126 * ch(r) + 0.7152 * ch(g) + 0.0722 * ch(b)


def contrast(a, b) -> float:
    la, lb = luminance(a), luminance(b)
    hi, lo = max(la, lb), min(la, lb)
    return round((hi + 0.05) / (lo + 0.05), 2)


def blend(fg, bg) -> tuple[int, int, int]:
    a = fg[3] if len(fg) > 3 else 1
    return tuple(round(fg[i] * a + bg[i] * (1 - a)) for i in range(3))  # type: ignore[return-value]


_NAME_RGB = {n: (int(h[1:3], 16), int(h[3:5], 16), int(h[5:7], 16)) for n, h in NAMED.items()}


def nearest_name(rgb) -> str:
    best, bd = "", 1e9
    for n, c in _NAME_RGB.items():
        d = sum((rgb[i] - c[i]) ** 2 for i in range(3))
        if d < bd:
            best, bd = n, d
    return best


def _lab(rgb):
    def lin(c):
        c = c / 255
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (lin(c) for c in rgb[:3])
    x = (0.4124 * r + 0.3576 * g + 0.1805 * b) / 0.95047
    y = 0.2126 * r + 0.7152 * g + 0.0722 * b
    z = (0.0193 * r + 0.1192 * g + 0.9505 * b) / 1.08883
    f = lambda t: t ** (1 / 3) if t > 0.008856 else 7.787 * t + 16 / 116  # noqa: E731
    fx, fy, fz = f(x), f(y), f(z)
    return 116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz)


def group(colors: list[dict], threshold: float = 7.0, limit: int = 24) -> list[dict]:
    """Merge near-identical colours (Lab distance) into a cleaner palette."""
    groups: list[dict] = []
    for c in sorted(colors, key=lambda c: -c["weight"]):
        rgb = tuple(int(c["hex"][i:i + 2], 16) for i in (1, 3, 5))
        lab = _lab(rgb)
        for g in groups:
            if math.dist(lab, g["_lab"]) < threshold:
                g["weight"] += c["weight"]
                g["members"].append(c["hex"])
                break
        else:
            groups.append({"hex": c["hex"][:7], "weight": c["weight"], "members": [c["hex"]], "_lab": lab})
    total = sum(g["weight"] for g in groups) or 1
    out = []
    for g in sorted(groups, key=lambda g: -g["weight"])[:limit]:
        out.append({"hex": g["hex"], "share": round(g["weight"] / total, 4), "members": g["members"][:12]})
    return out
