"""Post-processing that turns a clean generated PDF into a realistic problem file.

tamper  EC2   edit like a fraudster: white box over the bank account, new number on top.
              The original text stays in the file underneath (what S2 detects).
smudge  EC7   grey blob over one digit, applied to the rendered image before scanning.
scan    EC3/4b/7  render -> tilt -> noise -> blur -> JPEG -> image-only PDF (no text layer).

All randomness comes from a numpy Generator seeded per file, so output is reproducible.
"""
from __future__ import annotations

import io
from pathlib import Path

import numpy as np
import pymupdf
from PIL import Image, ImageDraw, ImageFilter


# ---------------------------------------------------------------- tamper (EC2)
def tamper(src: Path, dst: Path, old_text: str, new_text: str, note: str | None) -> None:
    doc = pymupdf.open(src)
    page = doc[0]

    hits = page.search_for(old_text)
    if len(hits) != 1:
        raise RuntimeError(f"tamper: expected exactly one '{old_text}' in {src.name}, found {len(hits)}")
    target = hits[0]

    # Font size and baseline of the original span, so the new text sits exactly in place.
    size, origin = 9.5, (target.x0, target.y1 - 2)
    for block in page.get_text("dict")["blocks"]:
        for line in block.get("lines", []):
            for span in line["spans"]:
                if old_text in span["text"]:
                    size = span["size"]
                    # x of the substring inside the span = target.x0; baseline from the span
                    origin = (target.x0, span["origin"][1])

    # 1) the "white-out": an opaque white rectangle drawn over the old number
    page.draw_rect(pymupdf.Rect(target.x0 - 1, target.y0 - 1, target.x1 + 6, target.y1 + 1),
                   color=(1, 1, 1), fill=(1, 1, 1), overlay=True)
    # 2) the new number typed on top, in a near-identical font
    page.insert_text(origin, new_text, fontname="helv", fontsize=size, color=(0, 0, 0))
    # 3) the social-engineering line, added below the bank block
    if note:
        page.insert_text((40, origin[1] + 34), note, fontname="hebo",
                         fontsize=9, color=(0.1, 0.1, 0.1))

    # An editing tool typically rewrites the producer and modification date.
    meta = doc.metadata or {}
    meta.update({"producer": "QuickEdit PDF 9.2", "modDate": "D:20261117094512+00'00'"})
    doc.set_metadata(meta)
    doc.save(dst, garbage=0, deflate=True, no_new_id=True)
    doc.close()


# ---------------------------------------------------------------- smudge (EC7)
def find_char_box(page: pymupdf.Page, text: str, char_index: int) -> pymupdf.Rect:
    """Bounding box (PDF points) of text[char_index] where `text` occurs on the page."""
    raw = page.get_text("rawdict")
    for block in raw["blocks"]:
        for line in block.get("lines", []):
            for span in line["spans"]:
                chars = span["chars"]
                s = "".join(ch["c"] for ch in chars)
                pos = s.find(text)
                if pos >= 0:
                    return pymupdf.Rect(chars[pos + char_index]["bbox"])
    raise RuntimeError(f"smudge: '{text}' not found on page")


def _apply_smudge(img: Image.Image, box_px: tuple[float, float, float, float],
                  rng: np.random.Generator) -> Image.Image:
    """Grey, blurred blob over most of one glyph: readable as two different digits."""
    x0, y0, x1, y1 = box_px
    w, h = x1 - x0, y1 - y0
    overlay = Image.new("L", img.size, 0)
    d = ImageDraw.Draw(overlay)
    # Main blob over the lower-left of the glyph, where a 5 and a 6 differ.
    # (The char box spans the full line height; digits sit roughly in 0.22h-0.80h.)
    cx, cy = x0 + w * 0.32, y0 + h * 0.60
    d.ellipse([cx - w * 0.42, cy - h * 0.16, cx + w * 0.36, cy + h * 0.17], fill=215)
    # a few speckles so it looks like dirt, not a box
    for _ in range(14):
        px = rng.uniform(x0 - w * 0.4, x1 + w * 0.4)
        py = rng.uniform(y0, y1 + h * 0.2)
        r = rng.uniform(1.0, w * 0.12)
        d.ellipse([px - r, py - r, px + r, py + r], fill=int(rng.uniform(70, 140)))
    overlay = overlay.filter(ImageFilter.GaussianBlur(radius=max(1.5, w * 0.12)))
    grey = Image.new("RGB", img.size, (95, 92, 88))
    return Image.composite(grey, img, overlay)


# ---------------------------------------------------------------- scan
def scan(src: Path, dst: Path, rng: np.random.Generator, dpi: int = 200,
         smudge: dict | None = None) -> None:
    doc = pymupdf.open(src)
    out = pymupdf.open()
    scale = dpi / 72.0
    for page in doc:
        pix = page.get_pixmap(dpi=dpi)
        img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)

        if smudge:
            r = find_char_box(page, smudge["text"], smudge["char_index"])
            img = _apply_smudge(img, (r.x0 * scale, r.y0 * scale, r.x1 * scale, r.y1 * scale), rng)

        img = img.convert("L")
        # slightly off-white paper with uneven illumination
        arr = np.asarray(img).astype(np.float32)
        hgt, wid = arr.shape
        yy, xx = np.mgrid[0:hgt, 0:wid]
        shade = 10 * (xx / wid) + 6 * (yy / hgt)
        arr = arr * 0.94 + 6 - shade * (arr / 255.0)
        img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))

        angle = float(rng.uniform(-1.6, 1.6))
        img = img.rotate(angle, resample=Image.Resampling.BICUBIC, expand=False, fillcolor=238)
        img = img.filter(ImageFilter.GaussianBlur(radius=0.7))

        arr = np.asarray(img).astype(np.float32)
        arr += rng.normal(0, 7.0, arr.shape)
        img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))

        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=55)
        new_page = out.new_page(width=page.rect.width, height=page.rect.height)
        new_page.insert_image(new_page.rect, stream=buf.getvalue())

    out.set_metadata({"producer": "ScanSnap Manager", "creator": "Scanner"})
    out.save(dst, garbage=3, deflate=True, no_new_id=True)
    out.close()
    doc.close()
