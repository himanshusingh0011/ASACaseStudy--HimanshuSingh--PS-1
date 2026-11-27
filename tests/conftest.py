from __future__ import annotations

import dataclasses
import io
import sys
from pathlib import Path

import pymupdf
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.config import get_settings  # noqa: E402
from app.models import RunContext  # noqa: E402
from app.pipeline import s1_ingest  # noqa: E402
from app.reference import load_reference  # noqa: E402

INVOICES = ROOT / "data" / "invoices"
SCENARIO_FILES = sorted(INVOICES.glob("*.pdf"))


AS_OF = "2026-11-28"       # date rules (R24) are judged as of the day the test data was made


@pytest.fixture(scope="session")
def settings():
    return dataclasses.replace(get_settings(), as_of_date=AS_OF)


@pytest.fixture(scope="session")
def reference():
    return load_reference()


@pytest.fixture
def fresh_reference():
    """Reference data with the seed ledger only; runs that record history get their own copy."""
    return load_reference()


@pytest.fixture
def make_ctx(settings, reference):
    """Build a RunContext from a path or raw bytes and run S1 on it."""
    def _make(src, name: str = "test.pdf", ingest: bool = True):
        data = src.read_bytes() if isinstance(src, Path) else src
        ctx = RunContext(run_id="test", filename=getattr(src, "name", name), data=data,
                         settings=settings, reference=reference)
        if ingest:
            ctx.s1 = s1_ingest.run(ctx)
        return ctx
    return _make


def scenario(prefix: str) -> Path:
    matches = [p for p in SCENARIO_FILES if p.name.startswith(prefix + "_")]
    assert len(matches) == 1, prefix
    return matches[0]


def pdf_bytes(build) -> bytes:
    """Create a one-page PDF with PyMuPDF; `build(page)` draws on it."""
    doc = pymupdf.open()
    page = doc.new_page(width=612, height=792)
    build(page)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def invoice_like(page, extra=None):
    """Enough ordinary visible text to count as a native page."""
    y = 72
    for line in ["ACME TEST SUPPLY CO.", "Invoice INV-T-1   Date 2026-11-20",
                 "Widget  10  $5.00  $50.00", "Total $54.00"]:
        page.insert_text((72, y), line, fontsize=11)
        y += 18
    if extra:
        extra(page)
