"""OCR for scanned pages (RapidOCR, runs locally, free).

Used for GROUNDING and as an independent second reading of amounts (S4), never as the main
extractor: the vision model reads the fields, OCR checks that what it read is really printed.

Results are cached by file hash (data/runtime/ocr_cache/) because OCR takes a few seconds per
page and the same file is often run more than once. If RapidOCR is not installed, scans simply
have nothing to ground against and S4 holds them for a person (safe failure).

Memory: by default RapidOCR runs text detection on the full page image, which peaks near 870 MB
for a 200 dpi letter page and crashes a 512 MB free host. `det_max_side` scales the page down for
DETECTION only (where the text is); each line is still read from the full-size image, so the text
found is the same. OCR_THREADS (env, optional) limits ONNX threads, for a container with a fraction
of a CPU.
"""
from __future__ import annotations

import json
import os
import threading
from pathlib import Path

from .pagetext import Segment

_engines: dict = {}
_lock = threading.Lock()


def available() -> bool:
    try:
        import rapidocr_onnxruntime  # noqa: F401
        return True
    except Exception:
        return False


def _limit_threads(n: int) -> None:
    """RapidOCR builds its ONNX sessions with default options; give them n threads instead."""
    import rapidocr_onnxruntime.utils as ru
    base = ru.SessionOptions
    if getattr(base, "_threads", None) == n:
        return

    class _Options(base):
        _threads = n

        def __init__(self):
            super().__init__()
            self.intra_op_num_threads = n
            self.inter_op_num_threads = 1

    ru.SessionOptions = _Options


def _get_engine(det_max_side: int | None = None):
    if det_max_side not in _engines:
        from rapidocr_onnxruntime import RapidOCR
        threads = int(os.environ.get("OCR_THREADS") or 0)
        if threads > 0:
            _limit_threads(threads)
        kw = dict(det_limit_side_len=det_max_side, det_limit_type="max", det_model_path=None) if det_max_side else {}
        _engines[det_max_side] = RapidOCR(**kw)
    return _engines[det_max_side]


def ocr_page(page, dpi: int = 200, det_max_side: int | None = None) -> list[Segment]:
    import numpy as np

    pix = page.get_pixmap(dpi=dpi)
    img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.h, pix.w, pix.n)[:, :, :3]
    with _lock:                                   # the ONNX session is shared between threads
        result, _ = _get_engine(det_max_side)(img)
    scale = 72.0 / dpi
    out = []
    for box, text, score in result or []:
        xs = [p[0] for p in box]
        ys = [p[1] for p in box]
        out.append(Segment(page.number + 1, str(text),
                           (min(xs) * scale, min(ys) * scale, max(xs) * scale, max(ys) * scale),
                           "ocr", round(float(score), 3)))
    return out


def ocr_pages(doc, page_numbers: list[int], sha256: str, cache_dir: Path | None,
              dpi: int = 200, det_max_side: int | None = None) -> tuple[list[Segment], dict]:
    """OCR the given 1-based pages. Returns (segments, info)."""
    if not page_numbers:
        return [], {"used": False}
    key = f"{sha256}_{dpi}" + (f"_d{det_max_side}" if det_max_side else "")
    cache = cache_dir / f"{key}.json" if cache_dir else None
    if cache and cache.exists():
        try:
            data = json.loads(cache.read_text(encoding="utf-8"))
            segs = [Segment(d["page"], d["text"], tuple(d["bbox"]), "ocr", d.get("score", 1.0))
                    for d in data["segments"] if d["page"] in page_numbers]
            return segs, {"used": True, "cached": True, "boxes": len(segs), "engine": data.get("engine")}
        except Exception:
            pass
    if not available():
        return [], {"used": False, "error": "RapidOCR is not installed"}
    segs: list[Segment] = []
    for n in page_numbers:
        segs.extend(ocr_page(doc[n - 1], dpi, det_max_side))
    if cache:
        cache.parent.mkdir(parents=True, exist_ok=True)
        tmp = cache.with_suffix(".tmp")
        tmp.write_text(json.dumps({"engine": "rapidocr_onnxruntime", "dpi": dpi, "det_max_side": det_max_side, "segments": [
            {"page": s.page, "text": s.text, "bbox": [round(v, 2) for v in s.bbox], "score": s.score}
            for s in segs]}, ensure_ascii=False), encoding="utf-8")
        tmp.replace(cache)
    return segs, {"used": True, "cached": False, "boxes": len(segs), "engine": "rapidocr_onnxruntime"}
