"""Read helpers over the invoice ledger (history): what has already been billed and approved.

A8: invoices ON HOLD count for duplicate detection, but only APPROVED quantities use up PO
balance (a partial approval records the approved quantity per line).
"""
from __future__ import annotations

from .normalize import norm_ref

APPROVING = {"APPROVED", "PARTIALLY_APPROVED"}


def approved_qty(entry: dict, line: dict) -> float:
    if "approved_qty" in line and line["approved_qty"] is not None:
        return float(line["approved_qty"])
    return float(line.get("qty") or 0) if entry.get("decision") == "APPROVED" else 0.0


def po_usage(ledger: list[dict], po_number: str) -> dict[str, dict]:
    """sku -> {"qty": approved qty so far, "invoices": [invoice numbers]}."""
    out: dict[str, dict] = {}
    key = norm_ref(po_number)
    for e in ledger:
        if norm_ref(e.get("po_number")) != key or e.get("decision") not in APPROVING:
            continue
        for ln in e.get("lines", []):
            q = approved_qty(e, ln)
            if q <= 0 or not ln.get("sku"):
                continue
            slot = out.setdefault(ln["sku"], {"qty": 0.0, "invoices": []})
            slot["qty"] += q
            slot["invoices"].append(e["invoice_no"])
    return out


def po_remaining(po: dict, ledger: list[dict]) -> dict[str, float]:
    """sku -> quantity still open on the PO."""
    used = po_usage(ledger, po["po_number"])
    return {ln["sku"]: ln["qty"] - used.get(ln["sku"], {}).get("qty", 0.0) for ln in po["lines"]}


def po_remaining_value(po: dict, ledger: list[dict]) -> float:
    rem = po_remaining(po, ledger)
    return round(sum(max(rem[ln["sku"]], 0) * ln["unit_price"] for ln in po["lines"]), 2)


def vendor_entries(ledger: list[dict], vendor_id: str | None) -> list[dict]:
    return [e for e in ledger if vendor_id and e.get("vendor_id") == vendor_id]
