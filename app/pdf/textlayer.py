"""Classify every piece of text in a PDF as visible, hidden or covered.

Shared by S1 (is the page native or scanned?), S2 (tampering / hidden instructions),
S3 (only *visible* text is sent to the extractor) and S4 (grounding).

The key fact: PyMuPDF numbers text, vector shapes and images with one shared
drawing-order counter (`seqno`, equal to the index in `page.get_bboxlog()`).
That lets us answer two questions a pixel-level view cannot:
  * what is BEHIND this text?  -> white text on a dark header band is fine,
                                   white text on a white page is hidden
  * what was drawn ON TOP later? -> a white box painted over a bank account
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field, replace

import pymupdf

PAGE_WHITE = (1.0, 1.0, 1.0)


@dataclass
class TextSpan:
    page: int                         # 1-based
    text: str
    bbox: tuple[float, float, float, float]
    size: float
    color: tuple[float, float, float]
    opacity: float
    render_mode: int                  # 0 fill, 1 stroke, 2 fill+stroke, 3 invisible
    seqno: int
    font: str
    background: tuple[float, float, float] | str = PAGE_WHITE   # colour, or "image"
    hidden_reasons: list[str] = field(default_factory=list)
    covered_by: tuple[float, float, float, float] | None = None
    ocr_layer: bool = False           # invisible text sitting on a scanned image (normal for OCR'd scans)

    @property
    def visible(self) -> bool:
        return not self.hidden_reasons and self.covered_by is None and not self.ocr_layer

    @property
    def rect(self) -> pymupdf.Rect:
        return pymupdf.Rect(self.bbox)

    def to_dict(self) -> dict:
        return {"page": self.page, "text": self.text, "bbox": [round(v, 1) for v in self.bbox],
                "size": round(self.size, 2), "color": [round(c, 3) for c in self.color],
                "background": self.background if isinstance(self.background, str)
                else [round(c, 3) for c in self.background],
                "hidden_reasons": self.hidden_reasons,
                "covered_by": [round(v, 1) for v in self.covered_by] if self.covered_by else None,
                "ocr_layer": self.ocr_layer}


def _colour(value) -> tuple[float, float, float]:
    """Normalise PyMuPDF colours (gray / RGB / CMYK tuples) to RGB 0-1."""
    if value is None:
        return PAGE_WHITE
    v = tuple(float(x) for x in value)
    if len(v) == 1:
        return (v[0], v[0], v[0])
    if len(v) == 4:  # CMYK -> RGB
        c, m, y, k = v
        return ((1 - c) * (1 - k), (1 - m) * (1 - k), (1 - y) * (1 - k))
    return v[:3]  # type: ignore[return-value]


def colour_distance(a: tuple[float, float, float], b: tuple[float, float, float]) -> float:
    return math.dist(a, b)


def _area(r: pymupdf.Rect) -> float:
    return max(r.width, 0) * max(r.height, 0)


def _overlap_ratio(inner: pymupdf.Rect, outer: pymupdf.Rect) -> float:
    a = _area(inner)
    return _area(inner & outer) / a if a > 0 else 0.0


def analyse_page(page: pymupdf.Page, rules: dict) -> list[TextSpan]:
    cfg = rules["integrity"]
    page_no = page.number + 1
    page_rect = page.rect

    # Opaque filled shapes, with drawing order.
    fills = []
    for d in page.get_drawings():
        if d.get("fill") is None or "f" not in (d.get("type") or ""):
            continue
        opacity = d.get("fill_opacity")
        fills.append((d["seqno"], pymupdf.Rect(d["rect"]), _colour(d["fill"]),
                      1.0 if opacity is None else float(opacity)))
    # Images, with drawing order (index in the bbox log == seqno).
    images = [(i, pymupdf.Rect(bbox)) for i, (kind, bbox) in enumerate(page.get_bboxlog())
              if kind == "fill-image"]

    spans: list[TextSpan] = []
    for s in page.get_texttrace():
        text = "".join(chr(c[0]) for c in s["chars"])
        if not text.strip():
            continue
        span = TextSpan(page=page_no, text=text, bbox=tuple(s["bbox"]), size=float(s["size"]),
                        color=_colour(s["color"]), opacity=float(s.get("opacity", 1.0)),
                        render_mode=int(s["type"]), seqno=int(s["seqno"]), font=s.get("font", ""))
        r = span.rect
        centre = pymupdf.Point((r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2)

        # What is behind it? The most recent shape/image drawn before it that contains its centre.
        behind = [(seq, rect, col) for seq, rect, col, op in fills
                  if seq < span.seqno and op >= 0.9 and rect.contains(centre)]
        behind += [(seq, rect, "image") for seq, rect in images
                   if seq < span.seqno and rect.contains(centre)]
        if behind:
            span.background = max(behind, key=lambda t: t[0])[2]

        # Why might a person not see it?
        if span.render_mode == 3:
            if span.background == "image":
                span.ocr_layer = True          # normal for OCR'd scans; judged on content in S2
            else:
                span.hidden_reasons.append("invisible render mode")
        if span.opacity < cfg["min_opacity"]:
            span.hidden_reasons.append("transparent text")
        if span.size < cfg["micro_text_pt"]:
            span.hidden_reasons.append(f"micro text ({span.size:.1f} pt)")
        if _overlap_ratio(r, page_rect) < 0.5:
            span.hidden_reasons.append("outside the visible page")
        if (span.render_mode != 3 and isinstance(span.background, tuple)
                and colour_distance(span.color, span.background) < cfg["min_colour_distance"]):
            span.hidden_reasons.append("same colour as its background")

        # Was something opaque drawn over it later? Judged per character, because a white-out
        # usually hides only part of a text run ("Account: 000222337730" -> only the number).
        covers = [(seq, rect) for seq, rect, col, op in fills if seq > span.seqno and op >= 0.9]
        covers += [(seq, rect) for seq, rect in images if seq > span.seqno]
        spans.extend(_split_by_cover(span, s["chars"], covers, cfg["covered_ratio"]) if covers else [span])
    return spans


def _split_by_cover(span: TextSpan, chars, covers, ratio: float) -> list[TextSpan]:
    """Return the span unchanged, fully covered, or cut into visible and covered pieces."""
    flags: list[tuple[float, float, float, float] | None] = []
    for c in chars:
        box = pymupdf.Rect(c[3])
        if box.is_empty:   # zero-width glyph boxes: test the line height at the origin
            box = pymupdf.Rect(c[2][0], span.bbox[1], c[2][0] + 0.5, span.bbox[3])
        hit = [(seq, rect) for seq, rect in covers if _overlap_ratio(box, rect) >= ratio]
        flags.append(tuple(min(hit, key=lambda t: t[0])[1]) if hit else None)

    if not any(flags):
        return [span]
    pieces: list[TextSpan] = []
    start = 0
    for i in range(1, len(chars) + 1):
        if i == len(chars) or (flags[i] is None) != (flags[start] is None):
            text = "".join(chr(c[0]) for c in chars[start:i])
            if text.strip():
                box = pymupdf.Rect(chars[start][3])
                for c in chars[start + 1:i]:
                    box |= pymupdf.Rect(c[3])
                piece = replace(span, text=text, hidden_reasons=list(span.hidden_reasons),
                                bbox=(box.x0, span.bbox[1], box.x1, span.bbox[3]),
                                covered_by=flags[start])
                pieces.append(piece)
            start = i
    return pieces


def analyse_document(doc: pymupdf.Document, rules: dict) -> list[TextSpan]:
    out: list[TextSpan] = []
    for page in doc:
        out.extend(analyse_page(page, rules))
    return out


def image_coverage(page: pymupdf.Page) -> float:
    """Share of the page area covered by images (capped at 1)."""
    page_area = _area(page.rect)
    covered = sum(_area(pymupdf.Rect(b) & page.rect)
                  for kind, b in page.get_bboxlog() if kind == "fill-image")
    return min(covered / page_area, 1.0) if page_area else 0.0


def visible_text(spans: list[TextSpan], page: int | None = None) -> str:
    """Visible text in reading order: lines top-to-bottom, spans left-to-right."""
    chosen = [s for s in spans if s.visible and (page is None or s.page == page)]
    chosen.sort(key=lambda s: (s.page, round(((s.bbox[1] + s.bbox[3]) / 2) / 3), s.bbox[0]))
    lines: list[str] = []
    current_key, current = None, []
    for s in chosen:
        key = (s.page, round(((s.bbox[1] + s.bbox[3]) / 2) / 3))
        if key != current_key and current:
            lines.append("   ".join(current))
            current = []
        current_key = key
        current.append(s.text.strip())
    if current:
        lines.append("   ".join(current))
    return "\n".join(lines)
