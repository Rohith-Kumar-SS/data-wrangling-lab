"""Readable text: visible text, main article (trafilatura / readability), language, readability, keywords."""
from __future__ import annotations

import re

import textstat
import trafilatura
from langdetect import DetectorFactory, detect_langs
from selectolax.lexbor import LexborHTMLParser

from .extract import bigrams, clean, word_freq

DetectorFactory.seed = 0
LANG_NAMES = {"en": "English", "hi": "Hindi", "ta": "Tamil", "ml": "Malayalam", "te": "Telugu", "kn": "Kannada",
              "bn": "Bengali", "mr": "Marathi", "gu": "Gujarati", "pa": "Punjabi", "ur": "Urdu", "fr": "French",
              "de": "German", "es": "Spanish", "pt": "Portuguese", "it": "Italian", "nl": "Dutch", "ru": "Russian",
              "ja": "Japanese", "ko": "Korean", "zh-cn": "Chinese", "zh-tw": "Chinese (Trad.)", "ar": "Arabic",
              "tr": "Turkish", "pl": "Polish", "sv": "Swedish", "id": "Indonesian", "vi": "Vietnamese", "th": "Thai"}


def visible_text(html: str) -> str:
    tree = LexborHTMLParser(html)
    for sel in ("script", "style", "noscript", "template", "svg", "iframe", "object", "canvas"):
        for n in tree.css(sel):
            n.decompose()
    body = tree.body or tree.root
    if body is None:
        return ""
    txt = body.text(separator="\n", strip=True)
    return re.sub(r"\n{3,}", "\n\n", txt)


def paragraphs(soup) -> list[dict]:
    out, seen = [], set()
    for p in soup.find_all("p"):
        t = clean(p.get_text(" "))
        if len(t) < 2 or t in seen:
            continue
        seen.add(t)
        out.append({"text": t[:4000], "words": len(t.split())})
    return out


def main_content(html: str, url: str) -> dict:
    res: dict = {"engine": None, "markdown": "", "text": "", "meta": {}}
    try:
        doc = trafilatura.bare_extraction(html, url=url, with_metadata=True, include_tables=True,
                                          include_links=False, include_images=False, include_comments=False,
                                          favor_recall=True)
        if doc is not None:
            d = doc.as_dict() if hasattr(doc, "as_dict") else dict(doc)
            res["meta"] = {k: d.get(k) for k in ("title", "author", "date", "sitename", "hostname", "description",
                                                  "categories", "tags", "license", "pagetype", "image", "language")
                           if d.get(k)}
            res["text"] = d.get("text") or ""
            res["engine"] = "trafilatura"
        md = trafilatura.extract(html, url=url, output_format="markdown", include_tables=True, include_links=True,
                                 include_images=True, include_formatting=True, favor_recall=True)
        if md:
            res["markdown"] = md
    except Exception as e:  # noqa: BLE001
        res["error"] = str(e)[:200]
    if not res["text"]:
        try:
            from readability import Document
            d = Document(html)
            summary = d.summary(html_partial=True)
            t = LexborHTMLParser(summary).text(separator="\n", strip=True)
            if t:
                res.update(text=t, engine="readability-lxml", markdown=res["markdown"] or t)
                res["meta"].setdefault("title", d.short_title())
        except Exception:  # noqa: BLE001
            pass
    for k, v in list(res["meta"].items()):
        if isinstance(v, (list, tuple)):
            res["meta"][k] = ", ".join(map(str, v))
    return res


def analyze_text(all_text: str, main_text: str) -> dict:
    basis = (main_text if len(main_text.split()) > 80 else all_text)[:40000]
    words = re.findall(r"\w+", all_text)
    out: dict = {
        "words": len(words), "chars": len(all_text), "chars_no_space": len(re.sub(r"\s", "", all_text)),
        "main_words": len(re.findall(r"\w+", main_text)),
        "sentences": textstat.sentence_count(basis) if basis else 0,
        "reading_min": round(len(re.findall(r"\w+", basis)) / 230, 1),
        "speaking_min": round(len(re.findall(r"\w+", basis)) / 140, 1),
        "unique_words": len({w.lower() for w in words}),
    }
    out["lexical_density"] = round(out["unique_words"] / max(out["words"], 1), 3)
    lang = None
    try:
        sample = basis[:20000]
        if len(sample.split()) >= 5:
            cands = detect_langs(sample)
            out["languages"] = [{"code": c.lang, "name": LANG_NAMES.get(c.lang, c.lang), "p": round(c.prob, 3)} for c in cands[:3]]
            lang = cands[0].lang
    except Exception:  # noqa: BLE001
        out["languages"] = []
    out["lang"] = lang
    if basis and len(basis.split()) > 30 and (lang in (None, "en")):
        try:
            out["readability"] = {
                "Flesch reading ease": textstat.flesch_reading_ease(basis),
                "Flesch–Kincaid grade": textstat.flesch_kincaid_grade(basis),
                "Gunning fog": textstat.gunning_fog(basis),
                "SMOG": textstat.smog_index(basis),
                "Coleman–Liau": textstat.coleman_liau_index(basis),
                "Automated readability": textstat.automated_readability_index(basis),
                "Dale–Chall": textstat.dale_chall_readability_score(basis),
                "Grade (consensus)": textstat.text_standard(basis, float_output=False),
            }
            out["syllables"] = textstat.syllable_count(basis)
            out["difficult_words"] = textstat.difficult_words(basis)
        except Exception:  # noqa: BLE001
            pass
    try:
        import yake
        kw = yake.KeywordExtractor(lan=(lang or "en")[:2], n=3, top=30, dedupLim=0.8)
        out["keywords"] = [[k, round(s, 4)] for k, s in kw.extract_keywords(basis[:60000])]
    except Exception:  # noqa: BLE001
        out["keywords"] = []
    out["top_words"] = word_freq(basis)
    out["top_phrases"] = bigrams(basis)
    return out


def warm() -> None:
    """Load langdetect profiles and the hyphenation dictionary once, off the request path."""
    try:
        sample = "The quick brown fox jumps over the lazy dog. Scraping pages is a careful craft. " * 4
        detect_langs(sample)
        textstat.flesch_reading_ease(sample)
    except Exception:  # noqa: BLE001
        pass
