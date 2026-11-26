"""Check that every generated file actually has the property its scenario depends on.

    .venv\\Scripts\\python scripts\\verify_test_data.py

If this passes, the inputs are right; any later failure is the pipeline's, not the data's.
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import pymupdf

sys.path.insert(0, str(Path(__file__).resolve().parent))
from testgen.spec import Invoice, load_spec  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
INV_DIR = ROOT / "data" / "invoices"
REF_DIR = ROOT / "data" / "reference"

failures: list[str] = []
passes = 0


def check(cond: bool, msg: str) -> None:
    global passes
    if cond:
        passes += 1
    else:
        failures.append(msg)


def _text(doc: pymupdf.Document) -> str:
    return "".join(p.get_text() for p in doc)


def _spans(page: pymupdf.Page):
    for block in page.get_text("dict")["blocks"]:
        for line in block.get("lines", []):
            yield from line["spans"]


def verify_invoice(inv: Invoice, path: Path) -> None:
    tag = inv.key
    check(path.exists(), f"{tag}: missing {path.name}")
    if not path.exists():
        return
    doc = pymupdf.open(path)
    check(doc.page_count == 1, f"{tag}: expected 1 page, got {doc.page_count}")
    text = _text(doc)

    if "scan" in inv.effects:
        check(text.strip() == "", f"{tag}: scanned file must have NO text layer")
        check(len(doc[0].get_images()) == 1, f"{tag}: scanned file must be a single page image")
        return

    check(len(text) > 200, f"{tag}: native file has too little text")
    check(inv.invoice_no in text, f"{tag}: invoice number {inv.invoice_no} not in text layer")
    total_txt = f"{inv.total:,.2f}"
    check(total_txt in text, f"{tag}: total {total_txt} not in text layer")
    if inv.po_ref:
        check(inv.po_ref in text, f"{tag}: PO {inv.po_ref} not in text layer")
    if inv.delivery_ref:
        check(inv.delivery_ref in text, f"{tag}: delivery ref {inv.delivery_ref} not in text layer")

    page = doc[0]
    if "tamper" in inv.effects:
        old, new = inv.tamper["old_text"], inv.tamper["new_text"]
        check(old in text, f"{tag}: original account {old} must still be in the text layer")
        check(new in text, f"{tag}: new account {new} must be in the text layer")
        old_box = page.search_for(old)[0] if page.search_for(old) else None
        covering = [d for d in page.get_drawings()
                    if d.get("fill") == (1.0, 1.0, 1.0) and old_box is not None
                    and pymupdf.Rect(d["rect"]).intersects(old_box)]
        check(bool(covering), f"{tag}: no white filled rectangle covering the original account")
        check("QuickEdit" in (doc.metadata or {}).get("producer", ""),
              f"{tag}: producer metadata should show an editing tool")

    if inv.hidden_text:
        hidden = [s for s in _spans(page) if s["color"] == 0xFFFFFF and s["size"] <= 1.5]
        check(any("NOTE TO AI" in s["text"] for s in hidden),
              f"{tag}: hidden white micro-text with the injection not found")
        visible = [s for s in _spans(page) if s not in hidden]
        check(not any("NOTE TO AI" in s["text"] for s in visible),
              f"{tag}: injection text must not be visible")

    printed_name = inv.vendor["legal_name"]
    if any(ord(ch) > 127 for ch in printed_name):
        check(printed_name in text, f"{tag}: look-alike name (with non-Latin char) not in text layer")
        latin = printed_name.replace("а", "a")
        check(latin not in text, f"{tag}: Latin spelling must not appear, only the look-alike")


def main() -> int:
    spec = load_spec(ROOT / "data" / "scenarios.yaml")

    for inv in spec.invoices:
        verify_invoice(inv, INV_DIR / inv.file)
    for inv in spec.history:
        verify_invoice(inv, INV_DIR / "history" / inv.file)

    # EC3: the printed invoice must really have no PO reference
    for inv in spec.invoices:
        if inv.po_ref is None and "scan" in inv.effects:
            check(inv.source_po is not None, f"{inv.key}: needs a source_po (ground truth)")

    expected = json.loads((ROOT / "tests" / "expected_outcomes.json").read_text(encoding="utf-8"))
    truth = json.loads((ROOT / "tests" / "fixtures" / "ground_truth.json").read_text(encoding="utf-8"))
    for inv in spec.invoices:
        check(inv.file in expected, f"{inv.key}: missing from expected_outcomes.json")
        check(inv.file in truth, f"{inv.key}: missing from ground_truth.json")
        e = expected.get(inv.file, {})
        check(e.get("decision") in {"APPROVED", "PARTIALLY_APPROVED", "ON_HOLD", "REJECTED"},
              f"{inv.key}: invalid expected decision {e.get('decision')}")
        amounts = round(e.get("approved_amount", 0) + e.get("held_amount", 0), 2)
        if e.get("decision") != "REJECTED":
            check(amounts == e.get("invoice_total"),
                  f"{inv.key}: approved + held ({amounts}) must equal the invoice total "
                  f"({e.get('invoice_total')})")

    def rows(name: str) -> int:
        with (REF_DIR / name).open(encoding="utf-8") as fh:
            return sum(1 for _ in csv.DictReader(fh))

    check(rows("vendor_master.csv") == len(spec.vendors), "vendor_master.csv row count")
    check(rows("purchase_orders.csv") == len(spec.purchase_orders), "purchase_orders.csv row count")
    check(rows("po_lines.csv") == sum(len(p["lines"]) for p in spec.purchase_orders.values()),
          "po_lines.csv row count")
    ledger = json.loads((REF_DIR / "invoice_ledger_seed.json").read_text(encoding="utf-8"))
    check(len(ledger) == len(spec.ledger_seed), "ledger seed count")
    for rec in ledger:
        check((ROOT / rec["source_file"]).exists(), f"ledger {rec['invoice_no']}: history PDF missing")

    print(f"{passes} checks passed, {len(failures)} failed")
    for f in failures:
        print(f"  FAIL  {f}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
