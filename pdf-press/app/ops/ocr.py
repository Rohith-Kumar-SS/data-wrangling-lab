"""19. OCR: OpenCV cleans the scan, Tesseract reads print, TrOCR reads handwriting."""
from __future__ import annotations

import io
import os
import shutil

from ..core import Job, ShelfFile, UserError, fmt_pages, parse_pages
from .common import mu_open, stats, table

TESS_DEFAULT = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
TROCR_NAME = "microsoft/trocr-base-handwritten"
MAX_PAGES = 20
AUTO_HAND_BELOW = 90  # Tesseract scores clean print 93-97%; handwriting lands lower
_TROCR = None


def tesseract_path() -> str | None:
    import pytesseract

    path = shutil.which("tesseract") or (TESS_DEFAULT if os.path.exists(TESS_DEFAULT) else None)
    if path:
        pytesseract.pytesseract.tesseract_cmd = path
    return path


def trocr_cached() -> bool:
    from ..core import MODELS

    return (MODELS / "hub" / ("models--" + TROCR_NAME.replace("/", "--"))).exists()


def _trocr(job: Job):
    global _TROCR
    try:
        from transformers.utils import logging as hf_logging

        hf_logging.set_verbosity_error()
        hf_logging.disable_progress_bar()
    except Exception:
        pass
    if _TROCR is None:
        with job.t.step("transformers", f"ViTImageProcessor + VisionEncoderDecoderModel.from_pretrained('{TROCR_NAME}')",
                        "Load Microsoft's handwriting model once (stays in memory for later runs)") as s:
            import torch
            from huggingface_hub import snapshot_download
            from tokenizers import ByteLevelBPETokenizer
            from transformers import PreTrainedTokenizerFast, ViTImageProcessor, VisionEncoderDecoderModel

            from ..core import MODELS

            # explicit cache dir: a global HF_HOME may point somewhere else
            snap = snapshot_download(TROCR_NAME, cache_dir=str(MODELS / "hub"), local_files_only=trocr_cached(),
                                     allow_patterns=["*.json", "*.txt", "*.safetensors"])
            imgp = ViTImageProcessor.from_pretrained(snap)
            # transformers 5's RobertaTokenizer can't rebuild this vocab; the tokenizers library can
            bpe = ByteLevelBPETokenizer(f"{snap}/vocab.json", f"{snap}/merges.txt")
            tok = PreTrainedTokenizerFast(tokenizer_object=bpe._tokenizer, bos_token="<s>", eos_token="</s>", unk_token="<unk>",
                                          pad_token="<pad>", sep_token="</s>", cls_token="<s>", mask_token="<mask>")
            model = VisionEncoderDecoderModel.from_pretrained(snap)
            dev = "cuda" if torch.cuda.is_available() else "cpu"
            model.to(dev)
            if dev == "cuda":
                model.half()
            model.eval()
            _TROCR = (imgp, tok, model, dev)
            s["detail"] = f"on {torch.cuda.get_device_name(0) if dev == 'cuda' else 'CPU'}"
    else:
        job.t.add("transformers", "TrOCR model (already in memory)", "Reuse the loaded handwriting model", _TROCR[3])
    return _TROCR


# ---------------------------------------------------------------- OpenCV helpers

def _deskew_angle(gray):
    import cv2
    import numpy as np

    h, w = gray.shape
    scale = 1000 / max(w, 1)
    small = cv2.resize(gray, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)
    _, th = cv2.threshold(small, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    sh, sw = th.shape
    best, best_score = 0.0, -1.0
    for coarse in (np.arange(-8, 8.01, 0.5), None):
        rng = coarse if coarse is not None else np.arange(best - 0.5, best + 0.51, 0.1)
        for a in rng:
            M = cv2.getRotationMatrix2D((sw / 2, sh / 2), float(a), 1.0)
            rot = cv2.warpAffine(th, M, (sw, sh), flags=cv2.INTER_NEAREST, borderValue=0)
            score = float(np.var(rot.sum(axis=1, dtype=np.float64)))
            if score > best_score:
                best, best_score = float(a), score
    return round(best, 2)


def _rotate(img, angle):
    import cv2

    if abs(angle) < 0.05:
        return img
    h, w = img.shape[:2]
    M = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    border = 255 if img.ndim == 2 else (255, 255, 255)
    return cv2.warpAffine(img, M, (w, h), flags=cv2.INTER_CUBIC, borderValue=border)


def _segment_lines(gray):
    """Find handwritten text lines: strip ruled lines, then cut on the horizontal ink profile."""
    import cv2
    import numpy as np

    h, w = gray.shape
    th = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, 41, 15)
    horiz = cv2.morphologyEx(th, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (max(40, w // 8), 1)))
    vert = cv2.morphologyEx(th, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (1, max(40, h // 8))))
    ink = cv2.subtract(cv2.subtract(th, horiz), vert)
    ink = cv2.morphologyEx(ink, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
    prof = (ink > 0).sum(axis=1).astype(float)
    k = max(3, h // 300)
    prof = np.convolve(prof, np.ones(k) / k, mode="same")
    thr = max(prof.max() * 0.08, w * 0.004)
    on = prof > thr
    bands, start = [], None
    for y, v in enumerate(on):
        if v and start is None:
            start = y
        elif not v and start is not None:
            bands.append([start, y])
            start = None
    if start is not None:
        bands.append([start, h])
    merged = []
    gap = max(4, int(h * 0.004))
    for b in bands:
        if merged and b[0] - merged[-1][1] <= gap:
            merged[-1][1] = b[1]
        else:
            merged.append(b)
    merged = [b for b in merged if b[1] - b[0] >= max(8, h * 0.008)]
    if not merged:
        return []
    med = float(np.median([b[1] - b[0] for b in merged]))
    final = []
    for a, b in merged:  # split bands that swallowed two lines
        if b - a > 1.9 * med:
            parts = max(2, round((b - a) / med))
            cuts = [a]
            for j in range(1, parts):
                lo, hi = a + int((b - a) * (j - 0.35) / parts), a + int((b - a) * (j + 0.35) / parts)
                cuts.append(lo + int(np.argmin(prof[lo:hi])))
            cuts.append(b)
            final += [[cuts[j], cuts[j + 1]] for j in range(len(cuts) - 1)]
        else:
            final.append([a, b])
    boxes = []
    for a, b in final:
        cols = np.where((ink[a:b] > 0).sum(axis=0) > 0)[0]
        if len(cols) < 10:
            continue
        pad_y = int((b - a) * 0.28)
        x0, x1 = max(0, cols[0] - 12), min(w, cols[-1] + 12)
        boxes.append((x0, max(0, a - pad_y), x1, min(h, b + pad_y)))
    return boxes


# ---------------------------------------------------------------- the tool

def ocr(job: Job, f: ShelfFile, p: dict) -> dict:
    import cv2
    import numpy as np
    from PIL import Image

    engine = p.get("engine", "auto")
    dpi = int(p.get("dpi") or 300)
    lang = p.get("lang") or "eng"
    clean = p.get("clean", True)
    straighten = p.get("deskew", True)
    want_pdf = p.get("searchable", True)
    if engine in ("auto", "printed", "both") and not tesseract_path():
        raise UserError("Tesseract isn't installed. Install it (winget install UB-Mannheim.TesseractOCR) and restart PDF Press.")
    doc = mu_open(job, f)
    idx = parse_pages(p.get("pages"), doc.page_count, unique=True)
    note = None
    if len(idx) > MAX_PAGES:
        note = f"Read the first {MAX_PAGES} of {len(idx)} pages to keep this quick. Pick a page range for the rest."
        idx = idx[:MAX_PAGES]

    import pytesseract
    from pytesseract import Output

    pages_out = []
    with job.t.step("pymupdf", f"Page.get_pixmap(dpi={dpi})", "Render each page to pixels for the OCR engines") as s:
        renders = []
        for i in idx:
            pix = doc[i].get_pixmap(dpi=dpi, alpha=False)
            arr = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width, pix.n)[:, :, :3].copy()
            renders.append((i, arr))
        s["detail"] = f"{renders[0][1].shape[1]}×{renders[0][1].shape[0]}px"
    doc.close()

    steps = ["cvtColor(RGB2GRAY)"] + (["deskew by projection profile + warpAffine"] if straighten else []) + (["fastNlMeansDenoising + Otsu threshold"] if clean else [])
    with job.t.step("opencv", " → ".join(steps), "Clean the scan: greyscale, straighten, remove speckle, binarise") as s:
        for i, rgb in renders:
            gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
            angle = _deskew_angle(gray) if straighten else 0.0
            gray = _rotate(gray, angle)
            rgb2 = _rotate(rgb, angle)
            binar = gray
            if clean:
                den = cv2.fastNlMeansDenoising(gray, None, h=12, templateWindowSize=7, searchWindowSize=15)
                _, binar = cv2.threshold(den, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
            pages_out.append({"i": i, "gray": gray, "rgb": rgb2, "bin": binar, "angle": angle})
        s["detail"] = "skew " + ", ".join(f"{po['angle']:+.1f}°" for po in pages_out[:6])

    res_print, res_hand = {}, {}
    if engine in ("auto", "printed", "both"):
        with job.t.step("pytesseract", f"image_to_data(img, lang='{lang}', config='--oem 3 --psm 3')",
                        "Read printed words with their boxes and confidence") as s:
            for po in pages_out:
                d = pytesseract.image_to_data(po["bin"], lang=lang, config="--oem 3 --psm 3", output_type=Output.DICT)
                lines, words = {}, []
                for k in range(len(d["text"])):
                    t = (d["text"][k] or "").strip()
                    conf = float(d["conf"][k])
                    if not t or conf < 0:
                        continue
                    key = (d["block_num"][k], d["par_num"][k], d["line_num"][k])
                    lines.setdefault(key, []).append(t)
                    words.append((t, conf, d["left"][k], d["top"][k], d["width"][k], d["height"][k]))
                text, prev_block = [], None
                for key in sorted(lines):
                    if prev_block is not None and key[0] != prev_block:
                        text.append("")
                    text.append(" ".join(lines[key]))
                    prev_block = key[0]
                res_print[po["i"]] = {"text": "\n".join(text), "words": words,
                                      "conf": (sum(w[1] for w in words) / len(words)) if words else 0.0}
            allw = [w for r in res_print.values() for w in r["words"]]
            s["detail"] = f"{len(allw)} words, mean confidence {sum(w[1] for w in allw) / max(1, len(allw)):.0f}%"
    mean_conf = (sum(r["conf"] * len(r["words"]) for r in res_print.values()) / max(1, sum(len(r["words"]) for r in res_print.values()))) if res_print else 0
    run_hand = engine in ("handwritten", "both") or (engine == "auto" and mean_conf < AUTO_HAND_BELOW)
    line_gallery = []
    if run_hand:
        if engine == "auto":
            job.t.add("stdlib", f"mean confidence < {AUTO_HAND_BELOW}%", "Tesseract was unsure, so the page probably isn't print: switch to the handwriting model", f"{mean_conf:.0f}%")
        with job.t.step("opencv", "adaptiveThreshold → morphologyEx(open) strips ruled lines → row ink profile",
                        "Split the page into handwritten lines for TrOCR") as s:
            for po in pages_out:
                po["lines"] = _segment_lines(po["gray"])
            s["detail"] = f"{sum(len(po['lines']) for po in pages_out)} lines"
        imgp, tok, model, dev = _trocr(job)
        import torch

        with job.t.step("transformers", "ViTImageProcessor(lines) → model.generate(pixel_values, num_beams=3) → batch_decode()",
                        f"Read each line image with TrOCR on {dev.upper()}") as s:
            n_lines = 0
            for po in pages_out:
                crops = [Image.fromarray(po["rgb"][y0:y1, x0:x1]) for (x0, y0, x1, y1) in po["lines"]]
                texts = []
                for b in range(0, len(crops), 8):
                    batch = crops[b:b + 8]
                    pv = imgp(images=batch, return_tensors="pt").pixel_values.to(dev)
                    if dev == "cuda":
                        pv = pv.half()
                    with torch.no_grad():
                        ids = model.generate(pv, max_new_tokens=64, num_beams=3)
                    texts += [t.strip() for t in tok.batch_decode(ids, skip_special_tokens=True)]
                res_hand[po["i"]] = {"text": "\n".join(texts), "lines": list(zip(po["lines"], texts))}
                n_lines += len(texts)
                for k, ((x0, y0, x1, y1), t) in enumerate(zip(po["lines"], texts)):
                    if len(line_gallery) < 24:
                        nm = f"lines/p{po['i'] + 1}_l{k + 1}.png"
                        crop = po["rgb"][y0:y1, x0:x1]
                        Image.fromarray(crop).save(job.path(nm))
                        line_gallery.append({"src": job.url(nm), "href": job.url(nm), "caption": t or "(blank)", "wide": True})
            s["detail"] = f"{n_lines} lines read"

    gallery = []
    with job.t.step("opencv", "cv2.rectangle() on each word / line box → imwrite", "Draw what the engines saw, coloured by confidence") as s:
        for po in pages_out:
            vis = cv2.cvtColor(po["rgb"], cv2.COLOR_RGB2BGR)
            if po["i"] in res_print and not run_hand:
                for t, conf, x, y, w_, h_ in res_print[po["i"]]["words"]:
                    col = (90, 170, 0) if conf >= 85 else (0, 165, 255) if conf >= 60 else (60, 20, 220)
                    cv2.rectangle(vis, (x, y), (x + w_, y + h_), col, 2)
            if po["i"] in res_hand:
                for (x0, y0, x1, y1), _ in res_hand[po["i"]]["lines"]:
                    cv2.rectangle(vis, (x0, y0), (x1, y1), (126, 0, 230), 3)
            scale = 1100 / vis.shape[1]
            vis = cv2.resize(vis, (1100, int(vis.shape[0] * scale)), interpolation=cv2.INTER_AREA)
            nm = f"boxes/page_{po['i'] + 1:03d}.png"
            cv2.imwrite(str(job.path(nm)), vis)
            gallery.append({"src": job.url(nm), "href": job.url(nm), "caption": f"Page {po['i'] + 1} · deskewed {po['angle']:+.1f}°"})
        s["detail"] = f"{len(gallery)} page images"

    main = res_hand if (run_hand and (engine == "handwritten" or engine == "auto")) else res_print
    if engine == "both":
        main = res_print
    full = "\n\n".join(f"──── Page {i + 1} ────\n{main[i]['text']}" for i in sorted(main))
    job.path(f"{f.stem}_ocr.txt").write_text(full, encoding="utf-8")
    job.output(f"{f.stem}_ocr.txt", "Recognised text (.txt)")

    if want_pdf and res_print and not (run_hand and engine != "both" and engine != "printed"):
        import pymupdf

        with job.t.step("pytesseract", f"image_to_pdf_or_hocr(img, extension='pdf', config='--dpi {dpi}')",
                        "Build a searchable PDF: the page image with an invisible text layer") as s:
            out = pymupdf.open()
            for po in pages_out:
                pdf_bytes = pytesseract.image_to_pdf_or_hocr(Image.fromarray(po["gray"]), lang=lang, extension="pdf", config=f"--dpi {dpi}")
                out.insert_pdf(pymupdf.open("pdf", pdf_bytes))
            out.save(job.path(f"{f.stem}_searchable.pdf"), garbage=3, deflate=True)
            out.close()
            s["detail"] = f"{len(pages_out)} pages"
        job.output(f"{f.stem}_searchable.pdf", f"{f.stem}_searchable.pdf", shelve=True)

    words_total = len(full.split()) - 3 * len(main)
    views = [stats(("Pages", len(idx)), ("Engine used", "TrOCR (handwriting)" if main is res_hand else "Tesseract (print)"),
                   ("Words", max(0, words_total)), ("Tesseract confidence", f"{mean_conf:.0f}%" if res_print else "—"),
                   ("Skew fixed", ", ".join(f"{po['angle']:+.1f}°" for po in pages_out[:4])))]
    if note:
        views.append({"type": "note", "tone": "warn", "text": note})
    if res_hand:
        views.append({"type": "text", "title": "Handwriting · TrOCR", "pages": [{"label": f"Page {i + 1}", "text": res_hand[i]["text"] or "(no lines found)"} for i in sorted(res_hand)]})
    if res_print:
        views.append({"type": "text", "title": "Print · Tesseract", "pages": [{"label": f"Page {i + 1}", "text": res_print[i]["text"] or "(no text found)"} for i in sorted(res_print)]})
    if line_gallery:
        views.append({"type": "gallery", "title": "Each handwritten line and what TrOCR read", "items": line_gallery, "list": True})
    views.append({"type": "gallery", "title": "What the engines saw" + ("" if run_hand else " — green ≥85%, amber ≥60%, red below"), "items": gallery})
    if res_print and not run_hand:
        low = sorted((w for r in res_print.values() for w in r["words"]), key=lambda w: w[1])[:15]
        views.append(table("Least certain words", ["Word", "Confidence"], [[w[0], f"{w[1]:.0f}%"] for w in low]))
    eng_name = "TrOCR" if main is res_hand else "Tesseract"
    return {"summary": f"Read {max(0, words_total)} words from {len(idx)} page(s) with {eng_name}" + (f" (Tesseract confidence {mean_conf:.0f}%)." if res_print else "."), "views": views}


def ocr_text(job: Job, f: ShelfFile, pages: list[int], dpi: int = 300) -> str:
    """Plain Tesseract text for other tools (receipt reader)."""
    import cv2
    import numpy as np
    import pytesseract

    if not tesseract_path():
        raise UserError("This PDF has no text layer and Tesseract isn't installed, so it can't be read.")
    doc = mu_open(job, f, "Open the scanned PDF for OCR")
    texts = []
    with job.t.step("opencv", "cvtColor → deskew → Otsu threshold", "Clean the scan before reading") as s:
        imgs = []
        for i in pages:
            pix = doc[i].get_pixmap(dpi=dpi, alpha=False)
            arr = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width, pix.n)[:, :, :3]
            gray = cv2.cvtColor(arr, cv2.COLOR_RGB2GRAY)
            ang = _deskew_angle(gray)
            gray = _rotate(gray, ang)
            _, th = cv2.threshold(cv2.GaussianBlur(gray, (3, 3), 0), 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
            imgs.append(th)
        s["detail"] = f"{len(imgs)} page(s)"
    doc.close()
    with job.t.step("pytesseract", "image_to_string(img, config='--psm 4')", "Read the receipt as single-column text") as s:
        for im in imgs:
            texts.append(pytesseract.image_to_string(im, config="--oem 3 --psm 4"))
        s["detail"] = f"{sum(len(t) for t in texts)} characters"
    return "\n".join(texts)
