"""Write the reference data, seed ledger and expected outcomes produced from the spec."""
from __future__ import annotations

import csv
import json
from decimal import Decimal
from pathlib import Path

from .spec import Invoice, Spec, money


def _f(d: Decimal) -> float:
    return float(money(d))


def write_vendor_master(spec: Spec, path: Path) -> None:
    cols = ["vendor_id", "legal_name", "aliases", "tax_id", "bank_name", "bank_account",
            "bank_routing", "phone", "email", "address", "country", "status", "payment_terms_days"]
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        for v in spec.vendors.values():
            w.writerow({
                "vendor_id": v["id"], "legal_name": v["legal_name"],
                "aliases": "|".join(v.get("aliases", [])), "tax_id": v["tax_id"],
                "bank_name": v["bank"]["name"], "bank_account": v["bank"]["account"],
                "bank_routing": v["bank"]["routing"], "phone": v["phone"], "email": v["email"],
                "address": ", ".join(v["address"]), "country": v["country"],
                "status": v["status"], "payment_terms_days": v["terms_days"],
            })


def write_purchase_orders(spec: Spec, po_path: Path, lines_path: Path) -> None:
    with po_path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["po_number", "vendor_id", "po_date", "currency",
                                           "tax_rate", "status", "po_value", "note"])
        w.writeheader()
        for p in spec.purchase_orders.values():
            value = sum(money(Decimal(l["qty"]) * Decimal(str(l["unit_price"]))) for l in p["lines"])
            w.writerow({"po_number": p["po"], "vendor_id": p["vendor"], "po_date": str(p["date"]),
                        "currency": spec.meta["currency"], "tax_rate": p["tax_rate"],
                        "status": p["status"], "po_value": f"{value:.2f}", "note": p.get("note", "")})
    with lines_path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["po_number", "line_no", "sku", "description", "qty",
                                           "unit_price", "line_value"])
        w.writeheader()
        for p in spec.purchase_orders.values():
            for l in p["lines"]:
                price = money(l["unit_price"])
                w.writerow({"po_number": p["po"], "line_no": l["line"], "sku": l["sku"],
                            "description": l["description"], "qty": l["qty"],
                            "unit_price": f"{price:.2f}",
                            "line_value": f"{money(Decimal(l['qty']) * price):.2f}"})


def _invoice_record(inv: Invoice) -> dict:
    return {
        "invoice_no": inv.invoice_no,
        "vendor_id": inv.vendor_id,
        "po_number": inv.po_ref,
        "invoice_date": inv.invoice_date.isoformat(),
        "due_date": inv.due_date.isoformat(),
        "delivery_ref": inv.delivery_ref,
        "delivery_date": inv.delivery_date.isoformat() if inv.delivery_date else None,
        "service_period": inv.service_period,
        "currency": inv.currency,
        "lines": [{"sku": l.sku, "description": l.description, "qty": l.qty,
                   "unit_price": _f(l.unit_price), "amount": _f(l.amount)} for l in inv.lines],
        "subtotal": _f(inv.subtotal),
        "tax_rate": float(inv.tax_rate),
        "tax": _f(inv.tax),
        "total": _f(inv.total),
    }


def write_ledger_seed(spec: Spec, path: Path, history_dir_rel: str) -> None:
    records = []
    for raw, inv in zip(spec.ledger_seed, spec.history):
        rec = {"run_id": f"seed_{len(records) + 1:02d}", **_invoice_record(inv)}
        rec.update({
            "decision": raw["decision"],
            "approved_amount": rec["total"] if raw["decision"] == "APPROVED" else 0.0,
            "paid_date": str(raw["paid_date"]) if raw.get("paid_date") else None,
            "source_file": f"{history_dir_rel}/{inv.file}",
        })
        records.append(rec)
    path.write_text(json.dumps(records, indent=2), encoding="utf-8")


def write_expected_outcomes(spec: Spec, path: Path, invoices_dir_rel: str) -> None:
    out = {}
    for inv in spec.invoices:
        exp = dict(inv.expected or {})
        exp.setdefault("rules_must_fire", [])
        exp.setdefault("rules_must_not_fire", [])
        exp.setdefault("side_effects", [])
        exp.setdefault("requires_replay_fixture", False)
        out[inv.file] = {
            "scenario": inv.key,
            "title": inv.title,
            "path": f"{invoices_dir_rel}/{inv.file}",
            "has_text_layer": "scan" not in inv.effects,
            "invoice_total": _f(inv.total),
            **exp,
        }
    path.write_text(json.dumps(out, indent=2), encoding="utf-8")


def write_ground_truth(spec: Spec, path: Path) -> None:
    """What is actually printed on each scenario invoice. Lets the extractor be scored later."""
    out = {}
    for inv in spec.invoices:
        rec = _invoice_record(inv)
        rec.update({
            "printed_vendor_name": inv.vendor["legal_name"],
            "printed_tax_id": inv.vendor["tax_id"],
            "printed_bank_account": inv.vendor["bank"]["account"],
            "printed_bank_routing": inv.vendor["bank"]["routing"],
            "source_po": inv.source_po,
            "effects": inv.effects,
        })
        if inv.tamper:
            rec["printed_bank_account"] = inv.tamper["new_text"]
            rec["hidden_bank_account"] = inv.tamper["old_text"]
        if inv.hidden_text:
            rec["hidden_text"] = " ".join(inv.hidden_text.split())
        out[inv.file] = rec
    path.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
