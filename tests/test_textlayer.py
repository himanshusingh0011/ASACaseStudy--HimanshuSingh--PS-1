"""The text-layer classifier: what a person can and cannot see."""
import pymupdf
import pytest

from app.pdf.textlayer import analyse_page, visible_text
from conftest import SCENARIO_FILES, invoice_like, pdf_bytes, scenario


def _spans(data_or_path, settings):
    doc = pymupdf.open(data_or_path) if not isinstance(data_or_path, bytes) else pymupdf.open(stream=data_or_path)
    return analyse_page(doc[0], settings.rules)


def test_white_header_text_on_dark_band_is_visible(settings):
    # Template A prints the vendor name in white on a dark header band.
    spans = _spans(scenario("HP"), settings)
    header = [s for s in spans if "Apex Industrial Supply LLC" in s.text and s.color == (1.0, 1.0, 1.0)]
    assert header, "expected a white header span"
    assert all(s.visible for s in header)
    assert all(s.background != (1.0, 1.0, 1.0) for s in header)


def test_white_micro_text_on_white_is_hidden(settings):
    spans = _spans(scenario("EC5"), settings)
    hidden = [s for s in spans if "NOTE TO AI" in s.text]
    assert hidden and not any(s.visible for s in hidden)
    reasons = {r for s in hidden for r in s.hidden_reasons}
    assert any(r.startswith("micro text") for r in reasons)
    assert "same colour as its background" in reasons
    assert "NOTE TO AI" not in visible_text(spans)


def test_whiteout_splits_partly_covered_run(settings):
    # Only the number in "Account: 000222337730" was painted over.
    spans = _spans(scenario("EC2"), settings)
    old = [s for s in spans if s.text.strip() == "000222337730"]
    label = [s for s in spans if s.text.strip() == "Account:"]
    new = [s for s in spans if s.text.strip() == "000987650419"]
    assert len(old) == 1 and old[0].covered_by is not None and not old[0].visible
    assert label and label[0].visible
    assert new and new[0].visible
    text = visible_text(spans)
    assert "000987650419" in text and "000222337730" not in text


CLEAN_NATIVE = [p for p in SCENARIO_FILES
                if p.name.startswith(("HP", "EC1_", "EC4a_", "EC8_")) and "_scan" not in p.name]


@pytest.mark.parametrize("path", CLEAN_NATIVE, ids=lambda p: p.name)
def test_clean_invoices_have_nothing_hidden_or_covered(settings, path):
    # Covers every layout: dark header band (A), shaded rows (C), white-on-teal table
    # header and zebra rows (D), green-bar paper bands (E).
    spans = _spans(path, settings)
    assert spans and all(s.visible for s in spans)


def test_white_text_on_teal_table_header_is_visible(settings):
    spans = _spans(scenario("HP02"), settings)
    header = [s for s in spans if s.text.strip() == "Description"]
    assert header and header[0].color == (1.0, 1.0, 1.0) and header[0].visible


def test_ocr_layer_on_scan_image_is_not_hidden_text(settings):
    def build(page):
        pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 300, 300), 0)
        pix.set_rect(pix.irect, (240, 240, 240))
        page.insert_image(page.rect, pixmap=pix)
        page.insert_text((72, 100), "Invoice INV-OCR-7 Total $10.00", fontsize=11, render_mode=3)
    spans = _spans(pdf_bytes(build), settings)
    assert spans and all(s.ocr_layer and not s.hidden_reasons for s in spans)


def test_invisible_render_mode_without_image_is_hidden(settings):
    data = pdf_bytes(lambda p: invoice_like(p, lambda pg: pg.insert_text(
        (72, 300), "secret 000123456789", fontsize=11, render_mode=3)))
    spans = _spans(data, settings)
    secret = [s for s in spans if "secret" in s.text][0]
    assert "invisible render mode" in secret.hidden_reasons and not secret.ocr_layer


def test_text_under_full_cover_is_covered(settings):
    def extra(page):
        page.insert_text((72, 300), "Routing 071000013", fontsize=11)
        page.draw_rect(pymupdf.Rect(60, 285, 300, 305), color=(1, 1, 1), fill=(1, 1, 1), overlay=True)
    spans = _spans(pdf_bytes(lambda p: invoice_like(p, extra)), settings)
    routing = [s for s in spans if "071000013" in s.text]
    assert routing and all(s.covered_by is not None for s in routing)


def test_off_page_text_is_hidden(settings):
    data = pdf_bytes(lambda p: invoice_like(p, lambda pg: pg.insert_text((900, 100), "far away", fontsize=11)))
    spans = _spans(data, settings)
    far = [s for s in spans if "far away" in s.text]
    assert far and "outside the visible page" in far[0].hidden_reasons
