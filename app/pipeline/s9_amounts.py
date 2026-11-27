"""S9 · Amount checks against the PO and against recent history.

R23  tax rate = the PO's expected rate (tests the "tax already included" explanation first)
R44  cumulative: approved quantity so far + this invoice <= PO quantity, per line. The excess is
     handled by policy `amounts.overbilling` (partial = pay what fits and hold the rest).
R60  total above the auto-approve ceiling -> manager approval
R61  same vendor, several invoices just under the ceiling within a few days that together exceed
     it (a bill split to avoid approval) -> manager approval + payment block on earlier unpaid ones
"""
from __future__ import annotations

import datetime as dt

from ..ledger import po_usage, vendor_entries
from ..models import Finding, Queue, RunContext, Severity
from ..normalize import close, money

STAGE = "S9"


def _tax(ctx: RunContext, findings: list[Finding], cfg: dict) -> float:
    """Returns the effective tax rate of this invoice (used to tax the held excess)."""
    inv, po = ctx.invoice, ctx.po
    sub, tax = inv.get("subtotal"), inv.get("tax_amount") or 0.0
    effective = (tax / sub) if sub else 0.0
    if po is None or sub is None:
        return effective
    expected = po["tax_rate"]
    if abs(effective - expected) <= cfg.get("tax_rate_tolerance", 0.001):
        return effective
    if tax == 0 and expected > 0:
        at_po = sum((ln.qty or 0) * ln.po_line["unit_price"] for ln in inv.lines if ln.po_line)
        if at_po and close(sub, at_po * (1 + expected), max(1.0, 0.002 * sub)):
            findings.append(Finding("R23", Severity.WARN, STAGE,
                                    f"No tax line, but the prices equal the PO prices plus {expected:.0%}: tax "
                                    "appears to be included in the prices.", {"expected_rate": expected}))
            return effective
        findings.append(Finding("R23", Severity.HOLD, STAGE,
                                f"No tax charged, but {po['po_number']} expects {expected:.1%} tax.",
                                {"expected_rate": expected, "invoice_rate": 0}, Queue.AP_REVIEW))
        return effective
    findings.append(Finding("R23", Severity.HOLD, STAGE,
                            f"Tax is {effective:.2%} of the subtotal ({money(tax)}), but {po['po_number']} expects "
                            f"{expected:.1%} ({money(round(sub * expected, 2))}).",
                            {"expected_rate": expected, "invoice_rate": round(effective, 5), "tax": tax},
                            Queue.AP_REVIEW))
    return effective


def _cumulative(ctx: RunContext, findings: list[Finding], cfg: dict, rate: float) -> None:
    inv, po = ctx.invoice, ctx.po
    if po is None:
        return
    used = po_usage(ctx.reference.ledger, po["po_number"])
    taken: dict[str, float] = {}
    over_lines = []
    for ln in inv.lines:
        if not ln.po_line or ln.qty is None:
            continue
        sku = ln.po_line["sku"]
        prior = used.get(sku, {}).get("qty", 0.0) + taken.get(sku, 0.0)
        open_qty = max(ln.po_line["qty"] - prior, 0.0)
        fits = min(ln.qty, open_qty)
        taken[sku] = taken.get(sku, 0.0) + fits
        if ln.qty > open_qty + 1e-9:
            excess = ln.qty - open_qty
            price = ln.unit_price if ln.unit_price is not None else ln.po_line["unit_price"]
            over_lines.append({
                "line": ln.index, "sku": sku, "po_qty": ln.po_line["qty"], "approved_before": prior,
                "prior_invoices": used.get(sku, {}).get("invoices", []), "this_invoice": ln.qty,
                "open_qty": open_qty, "approvable_qty": fits, "excess_qty": excess,
                "excess_value": round(excess * price, 2)})
    if not over_lines:
        return
    excess_pre_tax = round(sum(o["excess_value"] for o in over_lines), 2)
    held = round(excess_pre_tax * (1 + rate), 2)
    total = ctx.invoice.get("total") or 0.0
    parts = [f"{o['sku']}: {o['approved_before']:g} already approved + {o['this_invoice']:g} on this invoice vs "
             f"{o['po_qty']:g} on the PO, {o['excess_qty']:g} too many ({money(o['excess_value'])})"
             for o in over_lines]
    ev = {"po": po["po_number"], "lines": over_lines, "excess_pre_tax": excess_pre_tax,
          "tax_rate": round(rate, 5), "held_amount": held, "approvable_amount": round(total - held, 2)}
    policy = cfg.get("overbilling", "partial")
    ev["policy"] = policy
    msg = f"Cumulative billing on {po['po_number']} exceeds the PO. " + "; ".join(parts) + "."
    if policy == "reject_and_request_new_invoice":
        findings.append(Finding("R44", Severity.REJECT, STAGE,
                                msg + f" Policy: reject and ask the vendor for a corrected invoice "
                                f"(excess {money(held)} incl. tax).", ev))
    elif policy == "hold_all":
        findings.append(Finding("R44", Severity.HOLD, STAGE, msg + " Policy holds the whole invoice.", ev,
                                Queue.PROCUREMENT))
    else:
        # Stays PARTIAL even when nothing fits (approvable = 0): S10 then holds it for Procurement,
        # unless a more specific HOLD (e.g. "same delivery billed twice") already owns the invoice.
        held = min(held, total)
        ev.update(held_amount=held, approvable_amount=round(total - held, 2))
        ctx.held = {"amount": held, "lines": over_lines, "reason": "R44"}
        tail = (f" Approve {money(round(total - held, 2))}; hold {money(held)} ({money(excess_pre_tax)} + tax) "
                "for Procurement." if total - held > 0.005 else " Nothing on this invoice fits the PO.")
        findings.append(Finding("R44", Severity.PARTIAL, STAGE, msg + tail, ev, Queue.PROCUREMENT))


def _ceiling(ctx: RunContext, findings: list[Finding], cfg: dict) -> None:
    inv, vendor = ctx.invoice, ctx.vendor
    ceiling = cfg.get("auto_approve_ceiling", 25000)
    total = inv.get("total")
    if total is None:
        return
    if total > ceiling:
        findings.append(Finding("R60", Severity.HOLD, STAGE,
                                f"Total {money(total)} is above the {money(ceiling)} auto-approve limit.",
                                {"total": total, "ceiling": ceiling}, Queue.MANAGER_APPROVAL))
    lo, hi = cfg.get("split_band_low", 0.75) * ceiling, cfg.get("split_band_high", 1.0) * ceiling
    if vendor is None or not (lo <= total <= hi):
        return
    try:
        day = dt.date.fromisoformat(inv.get("invoice_date"))
    except (TypeError, ValueError):
        return
    window = cfg.get("split_window_days", 7)
    group = []
    for e in vendor_entries(ctx.reference.ledger, vendor["vendor_id"]):
        if e.get("decision") == "REJECTED" or e.get("file_sha256") == ctx.sha256:
            continue
        try:
            d = dt.date.fromisoformat(e["invoice_date"])
        except (KeyError, TypeError, ValueError):
            continue
        if abs((d - day).days) <= window and lo <= (e.get("total") or 0) <= hi:
            group.append(e)
    combined = round(total + sum(e["total"] for e in group), 2)
    if not group or combined <= ceiling:
        return
    blocks = [e["invoice_no"] for e in group if e.get("decision") in ("APPROVED", "PARTIALLY_APPROVED")
              and not e.get("paid_date")]
    ctx.side_effects.extend({"payment_block": n, "reason": "R61"} for n in blocks)
    names = ", ".join(f"{e['invoice_no']} ({e['invoice_date']}, {money(e['total'])})" for e in group)
    findings.append(Finding(
        "R61", Severity.HOLD, STAGE,
        f"This invoice ({money(total)}) and {names} are each just under the {money(ceiling)} limit, from the "
        f"same vendor within {window} days, and together come to {money(combined)}. That pattern is how a bill "
        "is split to avoid approval, so a manager must approve."
        + (f" Payment block requested on {', '.join(blocks)} (approved, not yet paid)." if blocks else ""),
        {"group": [{"invoice_no": e["invoice_no"], "date": e["invoice_date"], "total": e["total"],
                    "decision": e.get("decision"), "paid": e.get("paid_date")} for e in group],
         "combined": combined, "ceiling": ceiling, "band": [lo, hi], "payment_blocks": blocks},
        Queue.MANAGER_APPROVAL))


def run(ctx: RunContext) -> tuple[list[Finding], dict]:
    cfg = ctx.settings.rules.get("amounts", {})
    findings: list[Finding] = []
    rate = _tax(ctx, findings, cfg)
    _cumulative(ctx, findings, cfg, rate)
    _ceiling(ctx, findings, cfg)
    summary = {"effective_tax_rate": round(rate, 5),
               "expected_tax_rate": ctx.po["tax_rate"] if ctx.po else None,
               "held": ctx.held or None, "side_effects": ctx.side_effects,
               "overbilling_policy": cfg.get("overbilling", "partial")}
    return findings, summary
