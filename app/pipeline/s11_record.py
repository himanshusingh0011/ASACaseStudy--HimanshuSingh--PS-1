"""S11 · Record: write the outcome to the ledger so every later invoice is checked against it (P6).

- Only APPROVED quantities use up PO balance; a partial records the approved quantity per line,
  a hold records 0 but still counts for duplicate detection (A8).
- Side effects requested by S9 (payment block on an earlier invoice) are applied here.
- Nothing is recorded in the ledger for an unreadable file or an exact file re-send (R02): there
  is no new invoice to remember. The run itself is always saved (by the runner).
"""
from __future__ import annotations

from ..models import RunContext, now_iso
from ..normalize import norm_invoice_no

STAGE = "S11"


def build_entry(ctx: RunContext) -> dict:
    inv, d = ctx.invoice, ctx.decision
    fits = {o["line"]: o["approvable_qty"] for o in (ctx.held or {}).get("lines", [])}
    lines = []
    for ln in inv.lines:
        if d["decision"] == "APPROVED":
            approved_qty = ln.qty
        elif d["decision"] == "PARTIALLY_APPROVED":
            approved_qty = fits.get(ln.index, ln.qty)
        else:
            approved_qty = 0
        lines.append({"sku": ln.po_line["sku"] if ln.po_line else ln.sku, "description": ln.description,
                      "qty": ln.qty, "unit_price": ln.unit_price, "amount": ln.amount,
                      "approved_qty": approved_qty})
    return {
        "run_id": ctx.run_id, "invoice_no": inv.get("invoice_number"),
        "invoice_no_normalised": norm_invoice_no(inv.get("invoice_number")),
        "vendor_id": (ctx.vendor or {}).get("vendor_id"), "vendor_confirmed": ctx.vendor_confirmed,
        "po_number": ctx.po["po_number"] if ctx.po else None,
        "invoice_date": inv.get("invoice_date"), "due_date": inv.get("due_date"),
        "delivery_ref": inv.get("delivery_reference"), "delivery_date": inv.get("delivery_date"),
        "service_period": inv.get("service_period"), "currency": inv.get("currency"),
        "lines": lines, "subtotal": inv.get("subtotal"), "tax_rate": inv.get("tax_rate"),
        "tax": inv.get("tax_amount"), "total": inv.get("total"),
        "decision": d["decision"], "approved_amount": d["approved_amount"], "held_amount": d["held_amount"],
        "owner_queue": d["owner_queue"], "paid_date": None, "payment_block": False,
        "source_file": ctx.filename, "file_sha256": ctx.sha256, "recorded_at": now_iso(),
    }


def run(ctx: RunContext, db=None) -> tuple[list, dict]:
    summary: dict = {"persisted": db is not None}
    if ctx.invoice is None or ctx.decision is None:
        summary["ledger"] = "not recorded: no readable invoice"
        return [], summary
    if any(f.rule == "R02" for f in ctx.findings_so_far):
        summary["ledger"] = "not recorded: exact re-send of a file already in the ledger"
        return [], summary

    entry = build_entry(ctx)
    ctx.reference.add_ledger_entry(entry)
    if db is not None:
        db.add_entry(entry)
    ctx.ledger_entry = entry

    applied = []
    for eff in ctx.side_effects:
        if "payment_block" in eff:
            target = next((e for e in reversed(ctx.reference.ledger)
                           if e.get("invoice_no") == eff["payment_block"]
                           and e.get("vendor_id") == entry["vendor_id"]), None)
            if target is not None:
                target["payment_block"] = True
                target["payment_block_reason"] = f"{eff.get('reason')} on run {ctx.run_id}"
                if db is not None:
                    db.update_entry(entry["vendor_id"], eff["payment_block"],
                                    {"payment_block": True, "payment_block_reason": target["payment_block_reason"]})
                applied.append(eff["payment_block"])
    summary.update({"ledger": f"recorded {entry['invoice_no']} as {entry['decision']}",
                    "po_balance_used": [{"sku": ln["sku"], "qty": ln["approved_qty"]} for ln in entry["lines"]
                                        if ln["approved_qty"]],
                    "payment_blocks_applied": applied})
    return [], summary
