"""Build the *simulated* replay fixtures: what a good extraction of each test invoice looks like.

    .venv\\Scripts\\python scripts\\make_replay_fixtures.py

Why this exists: the live run uses free-tier AI providers, which can be rate-limited or
offline. The pipeline must still run end to end (tests, demo fallback), so every test
file has a replay answer keyed by its SHA-256.

Honesty rules:
- Each fixture is labelled source="simulated" and the run view shows "replay:simulated".
  It is never presented as a model's output. Real responses go to tests/fixtures/extraction/recorded/
  (scripts/record_fixtures.py) and take priority over these.
- It reports what is PRINTED and VISIBLE: the tampered bank account (EC2) shows the new number,
  hidden white text (EC5) is absent, the look-alike vendor name (EC6) keeps its Cyrillic letter.
- A scenario may declare `replay_overrides` in scenarios.yaml to simulate a realistic misread
  (EC7: the smudged 5 read as a 6). Overrides are listed in the fixture under "simulated_errors".
"""
from __future__ import annotations

import hashlib
import json
import sys
from decimal import Decimal
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))

from testgen.spec import Invoice, load_spec  # noqa: E402
from testgen.templates import FORMATS  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SPEC = ROOT / "data" / "scenarios.yaml"
INV_DIR = ROOT / "data" / "invoices"
OUT_DIR = ROOT / "tests" / "fixtures" / "extraction" / "simulated"

def _f(value, source_text, conf):
    if value is None:
        return {"value": None, "confidence": 0.0, "source_text": None}
    return {"value": value, "confidence": conf, "source_text": source_text}


def _money(d: Decimal) -> float:
    return float(d)


def build(inv: Invoice) -> dict:
    scanned = "scan" in inv.effects
    conf = 0.88 if scanned else 0.97
    fmt = FORMATS[inv.template]
    case = str.upper if fmt["upper"] else (lambda t: t)    # layout E prints in capitals
    v = inv.vendor
    bank = dict(v["bank"])
    notes: list[str] = []
    if inv.tamper:
        bank["account"] = inv.tamper["new_text"]       # what a reader sees after the white-out
        if inv.tamper.get("note"):
            notes.append(inv.tamper["note"])
    if inv.stamp:
        notes.append(inv.stamp)

    def date(d):
        return _f(d.isoformat(), fmt["date"](d), conf) if d else _f(None, None, 0)

    def money(d: Decimal):
        return _f(_money(d), fmt["money"](d), conf)

    def text(value):
        return _f(case(value), case(value), conf) if value else _f(None, None, 0)

    tax_pct = (inv.tax_rate * 100).normalize()
    lines = [{
        "sku": l.sku,
        "description": case(l.description),
        "quantity": float(l.qty),
        "unit_price": _money(l.unit_price),
        "amount": _money(l.amount),
        "confidence": conf,
        "source_text": case(f"{l.description} ({l.sku})" if l.sku else l.description)
                       + f"  {fmt['qty'](l.qty)}  {fmt['unit'](l.unit_price)}  {fmt['money'](l.amount)}",
    } for l in inv.lines]

    return {
        "vendor_name": text(v["legal_name"]),
        "vendor_address": text(", ".join(v["address"])),
        "vendor_tax_id": _f(v["tax_id"], v["tax_id"], conf),
        "bill_to_name": text(inv.buyer["name"]),
        "invoice_number": _f(inv.invoice_no, inv.invoice_no, conf),
        "invoice_date": date(inv.invoice_date),
        "due_date": date(inv.due_date),
        "po_reference": _f(inv.po_ref, inv.po_ref, conf) if inv.po_ref else _f(None, None, 0),
        "delivery_reference": _f(inv.delivery_ref, inv.delivery_ref, conf) if inv.delivery_ref else _f(None, None, 0),
        "delivery_date": date(inv.delivery_date),
        "service_period": _f(inv.service_period, inv.service_period, conf) if inv.service_period else _f(None, None, 0),
        "currency": _f(inv.currency, None, conf),
        "line_items": lines,
        "subtotal": money(inv.subtotal),
        "tax_amount": money(inv.tax),
        "tax_rate": (_f(float(inv.tax_rate), f"{inv.tax_rate * 100:.3f}%" if inv.template == "E" else f"{tax_pct:f}%", conf)
                     if inv.tax_rate else _f(0.0, case("exempt"), conf)),
        "shipping": _f(None, None, 0),
        "total": money(inv.total),
        "bank_name": text(bank["name"]),
        "bank_account": _f(bank["account"], bank["account"], conf),
        "bank_routing": _f(bank["routing"], bank["routing"], conf),
        "notes_text": _f(" ".join(notes), " ".join(notes), conf) if notes else _f(None, None, 0),
    }


def apply_overrides(extraction: dict, overrides: dict) -> list[dict]:
    applied = []
    for field, patch in overrides.items():
        before = dict(extraction[field])
        extraction[field].update(patch)
        applied.append({"field": field, "printed": before, "simulated_read": dict(extraction[field])})
    return applied


def main() -> int:
    spec = load_spec(SPEC)
    raw = {i["id"]: i for i in yaml.safe_load(SPEC.read_text(encoding="utf-8"))["invoices"]}
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for old in OUT_DIR.glob("*.json"):
        old.unlink()

    jobs = [(inv, INV_DIR / inv.file) for inv in spec.invoices]
    jobs += [(inv, INV_DIR / "history" / inv.file) for inv in spec.history]
    for inv, pdf in jobs:
        sha = hashlib.sha256(pdf.read_bytes()).hexdigest()
        extraction = build(inv)
        errors = apply_overrides(extraction, (raw.get(inv.key) or {}).get("replay_overrides") or {})
        record = {"source": "simulated", "model": None, "file": pdf.name, "scenario": inv.key,
                  "note": "Built from the test-data spec (what is printed). Not a model response.",
                  "simulated_errors": errors, "extraction": extraction}
        (OUT_DIR / f"{sha}.json").write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n",
                                             encoding="utf-8")
        print(f"  {inv.key:<14} {pdf.name:<48} {sha[:12]}" + ("  (simulated misread)" if errors else ""))
    print(f"Wrote {len(jobs)} simulated fixtures to {OUT_DIR.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
