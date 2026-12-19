"""Quick SEO / accessibility / performance / best-practice checks over the scan result."""
from __future__ import annotations


def _c(group, title, status, detail=""):
    return {"group": group, "title": title, "status": status, "detail": detail}


def run(r: dict) -> dict:
    m, h, L, I, S, D = r["meta"], r["headings"], r["links"], r["images"], r["scripts"], r["dom"]["stats"]
    checks = []
    t = m.get("title") or ""
    checks.append(_c("SEO", "Title", "pass" if 10 <= len(t) <= 60 else "warn" if t else "fail",
                     f"{len(t)} characters" if t else "Missing"))
    d = m.get("description") or ""
    checks.append(_c("SEO", "Meta description", "pass" if 50 <= len(d) <= 160 else "warn" if d else "fail",
                     f"{len(d)} characters" if d else "Missing"))
    h1 = h["counts"]["h1"]
    checks.append(_c("SEO", "One h1", "pass" if h1 == 1 else "warn" if h1 > 1 else "fail", f"{h1} found"))
    checks.append(_c("SEO", "Canonical URL", "pass" if m.get("canonical") else "warn", m.get("canonical") or "Missing"))
    robots = (m.get("robots") or "").lower()
    checks.append(_c("SEO", "Indexable", "fail" if "noindex" in robots else "pass", robots or "No robots meta"))
    checks.append(_c("SEO", "Open Graph tags", "pass" if m["og"].get("og:title") and m["og"].get("og:image") else
                     "warn" if m["og"] else "fail", f"{len(m['og'])} og: tags"))
    sd = r.get("structured", {}).get("counts", {})
    checks.append(_c("SEO", "Structured data", "pass" if sum(sd.values()) else "warn",
                     ", ".join(f"{k} {v}" for k, v in sd.items() if v) or "None"))
    site = r.get("site") or {}
    checks.append(_c("SEO", "robots.txt", "pass" if site.get("robots") else "warn", "Found" if site.get("robots") else "Not found"))
    checks.append(_c("SEO", "Sitemap", "pass" if site.get("sitemap") else "warn",
                     f"{(site.get('sitemap') or {}).get('total', 0)} entries" if site.get("sitemap") else "Not found"))
    checks.append(_c("SEO", "Mobile viewport", "pass" if m.get("viewport") else "fail", m.get("viewport") or "Missing"))

    checks.append(_c("Accessibility", "Page language", "pass" if m.get("lang") else "fail", m.get("lang") or "No lang attribute"))
    checks.append(_c("Accessibility", "Image alt text", "pass" if I["missing_alt"] == 0 else "warn" if I["missing_alt"] < 5 else "fail",
                     f"{I['missing_alt']} of {I['total']} missing"))
    checks.append(_c("Accessibility", "Link text", "pass" if L["empty_text"] == 0 else "warn",
                     f"{L['empty_text']} links without text"))
    unlabeled = sum(1 for f in r["forms"]["items"] for x in f["fields"]
                    if x["tag"] in ("input", "select", "textarea") and x.get("type") not in ("hidden", "submit", "button", "reset", "image")
                    and not x.get("label") and not x.get("placeholder"))
    checks.append(_c("Accessibility", "Form labels", "pass" if unlabeled == 0 else "warn", f"{unlabeled} unlabeled fields"))
    checks.append(_c("Accessibility", "Unique IDs", "pass" if D["duplicate_ids"] == 0 else "warn", f"{D['duplicate_ids']} duplicated"))
    skips = [i for i in h["issues"] if i.startswith("Skips")]
    checks.append(_c("Accessibility", "Heading order", "pass" if not skips else "warn", f"{len(skips)} skipped levels"))
    contrast = (r.get("render") or {}).get("contrast") or []
    if contrast:
        bad = [p for p in contrast if not p["aa"]]
        checks.append(_c("Accessibility", "Text contrast (AA)", "pass" if not bad else "warn" if len(bad) < 4 else "fail",
                         f"{len(bad)} of {len(contrast)} colour pairs below AA"))

    kb = r["response"]["bytes"] / 1024
    checks.append(_c("Performance", "HTML size", "pass" if kb < 200 else "warn" if kb < 800 else "fail", f"{kb:.0f} KB"))
    checks.append(_c("Performance", "DOM size", "pass" if D["elements"] < 1500 else "warn" if D["elements"] < 4000 else "fail",
                     f"{D['elements']} elements, depth {D['max_depth']}"))
    blocking = sum(1 for s in S["external"] if s["in_head"] and not (s["async"] or s["defer"] or s["module"]))
    checks.append(_c("Performance", "Render-blocking scripts", "pass" if blocking == 0 else "warn" if blocking < 4 else "fail",
                     f"{blocking} in <head>"))
    checks.append(_c("Performance", "Image dimensions", "pass" if I["no_dimensions"] == 0 else "warn",
                     f"{I['no_dimensions']} without width/height"))
    lazy_ratio = I["lazy"] / I["total"] if I["total"] else 1
    checks.append(_c("Performance", "Lazy-loaded images", "pass" if I["total"] < 6 or lazy_ratio > 0.4 else "warn",
                     f"{I['lazy']} of {I['total']}"))
    ttfb = r["response"].get("ttfb_ms") or 0
    checks.append(_c("Performance", "Server response", "pass" if ttfb < 600 else "warn" if ttfb < 1800 else "fail", f"{ttfb:.0f} ms"))
    comp = r["response"].get("compression")
    checks.append(_c("Performance", "Compression", "pass" if comp else "warn", comp or "None"))

    sec = r["security"]
    checks.append(_c("Best practice", "HTTPS", "pass" if sec["https"] else "fail", "Yes" if sec["https"] else "Plain HTTP"))
    checks.append(_c("Best practice", "HSTS", "pass" if sec["headers"][0]["ok"] else "warn", sec["headers"][0]["value"] or "Missing"))
    checks.append(_c("Best practice", "Content-Security-Policy", "pass" if sec["headers"][1]["ok"] else "warn", "Set" if sec["headers"][1]["ok"] else "Missing"))
    checks.append(_c("Best practice", "Mixed content", "pass" if not sec["mixed"] else "fail", f"{len(sec['mixed'])} http:// resources"))
    checks.append(_c("Best practice", "Doctype", "pass" if r["dom"].get("doctype") else "warn", r["dom"].get("doctype") or "Missing"))
    checks.append(_c("Best practice", "Charset declared", "pass" if m.get("charset") else "warn", m.get("charset") or "Missing"))
    checks.append(_c("Best practice", "Deprecated tags", "pass" if D["deprecated"] == 0 else "warn", f"{D['deprecated']} found"))
    checks.append(_c("Best practice", "Third-party script integrity", "pass" if not sec["sri_missing"] else "warn",
                     f"{len(sec['sri_missing'])} without SRI"))
    errs = (r.get("parse_errors") or {}).get("total", 0)
    checks.append(_c("Best practice", "HTML parse errors", "pass" if errs == 0 else "warn" if errs < 30 else "fail", f"{errs} errors"))

    groups = {}
    for c in checks:
        g = groups.setdefault(c["group"], {"pass": 0, "warn": 0, "fail": 0})
        g[c["status"]] += 1
    scores = {g: round(100 * (v["pass"] + 0.5 * v["warn"]) / max(1, sum(v.values()))) for g, v in groups.items()}
    return {"checks": checks, "groups": groups, "scores": scores,
            "overall": round(sum(scores.values()) / max(1, len(scores)))}
