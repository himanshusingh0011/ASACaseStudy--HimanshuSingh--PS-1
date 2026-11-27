"""S5 · Internal consistency: does the invoice agree with ITSELF, before we compare it with
anything else?

Rules: R10 required fields, R20 lines -> subtotal, R21 qty x price -> line amount,
       R22 subtotal + tax + shipping -> total, R24 dates, R26 bill-to is us.
(R23 tax rate and R25 currency need the PO, so they run in S9 / S7.)
"""
from __future__ import annotations

import datetime as dt

from rapidfuzz import fuzz

from ..models import Finding, Queue, RunContext, Severity
from ..normalize import money, norm_company

STAGE = "S5"
REQUIRED = {"vendor_name": "vendor name", "invoice_number": "invoice number",
            "invoice_date": "invoice date", "total": "total"}


def _date(v) -> dt.date | None:
    try:
        return dt.date.fromisoformat(v) if v else None
    except ValueError:
        return None


def run(ctx: RunContext) -> tuple[list[Finding], dict]:
    inv = ctx.invoice
    cfg = ctx.settings.rules.get("consistency", {})
    company = ctx.settings.rules.get("company", {})
    findings: list[Finding] = []
    checks: dict[str, str] = {}

    # R10 required fields --------------------------------------------------------------
    missing = [label for k, label in REQUIRED.items() if inv.get(k) in (None, "")]
    if not inv.lines and inv.get("subtotal") is None:
        missing.append("line items or a subtotal")
    if missing:
        findings.append(Finding("R10", Severity.HOLD, STAGE,
                                f"The invoice is missing: {', '.join(missing)}. Ask the vendor for a "
                                "complete invoice.", {"missing": missing}, Queue.VENDOR_FOLLOWUP))
    checks["R10"] = "missing " + ", ".join(missing) if missing else "all required fields present"

    # R21 line arithmetic ---------------------------------------------------------------
    bad_lines = []
    for ln in inv.lines:
        if None in (ln.qty, ln.unit_price, ln.amount):
            continue
        diff = round(ln.qty * ln.unit_price - ln.amount, 2)
        if abs(diff) > cfg.get("line_tolerance", 0.01):
            bad_lines.append({"line": ln.index, "qty": ln.qty, "unit_price": ln.unit_price,
                              "amount": ln.amount, "expected": round(ln.qty * ln.unit_price, 2), "diff": diff})
    for b in bad_lines:
        hold = abs(b["diff"]) > cfg.get("line_hold_over", 1.0)
        findings.append(Finding(
            "R21", Severity.HOLD if hold else Severity.WARN, STAGE,
            f"Line {b['line']}: {b['qty']:g} x {money(b['unit_price'])} = {money(b['expected'])}, "
            f"but the line says {money(b['amount'])} ({money(b['diff'])} off).", b,
            Queue.AP_REVIEW if hold else None))
    checks["R21"] = f"{len(inv.lines) - len(bad_lines)}/{len(inv.lines)} lines add up"

    # R20 lines -> subtotal ---------------------------------------------------------------
    sub = inv.get("subtotal")
    amounts = [ln.amount for ln in inv.lines]
    if inv.lines and sub is not None and None not in amounts:
        line_sum = round(sum(amounts), 2)
        tol = cfg.get("subtotal_tolerance_per_line", 0.05) * len(amounts)
        if abs(line_sum - sub) > tol:
            findings.append(Finding("R20", Severity.HOLD, STAGE,
                                    f"The lines add up to {money(line_sum)} but the subtotal says {money(sub)}.",
                                    {"line_sum": line_sum, "subtotal": sub}, Queue.AP_REVIEW))
        checks["R20"] = f"lines {money(line_sum)} vs subtotal {money(sub)}"
    elif sub is None and None not in amounts and inv.lines:
        sub = round(sum(amounts), 2)
        checks["R20"] = f"no subtotal printed; lines add up to {money(sub)}"

    # R22 subtotal + tax + shipping -> total ------------------------------------------------
    total, tax, ship = inv.get("total"), inv.get("tax_amount") or 0.0, inv.get("shipping") or 0.0
    if total is not None and sub is not None:
        expected = round(sub + tax + ship, 2)
        diff = round(total - expected, 2)
        if abs(diff) > cfg.get("total_tolerance", 1.0):
            findings.append(Finding("R22", Severity.HOLD, STAGE,
                                    f"Subtotal {money(sub)} + tax {money(tax)} + shipping {money(ship)} = "
                                    f"{money(expected)}, but the total says {money(total)}.",
                                    {"expected": expected, "total": total, "diff": diff}, Queue.AP_REVIEW))
        elif abs(diff) > 0.01:
            findings.append(Finding("R22", Severity.INFO, STAGE,
                                    f"Total differs from subtotal + tax by {money(diff)} (rounding).",
                                    {"expected": expected, "total": total, "diff": diff}))
        checks["R22"] = f"{money(sub)} + {money(tax)} + {money(ship)} = {money(expected)} vs total {money(total)}"

    # R24 dates ------------------------------------------------------------------------------
    today = ctx.settings.today
    inv_date, due = _date(inv.get("invoice_date")), _date(inv.get("due_date"))
    if inv_date:
        age = (today - inv_date).days
        if inv_date > today + dt.timedelta(days=1):
            findings.append(Finding("R24", Severity.HOLD, STAGE,
                                    f"The invoice is dated {inv_date}, which is in the future.",
                                    {"invoice_date": str(inv_date), "today": str(today)}, Queue.AP_REVIEW))
        elif age > cfg.get("max_invoice_age_days", 365):
            findings.append(Finding("R24", Severity.HOLD, STAGE,
                                    f"The invoice is dated {inv_date}, {age} days ago (limit "
                                    f"{cfg.get('max_invoice_age_days', 365)}). Old invoices are a common "
                                    "duplicate and fraud pattern.", {"age_days": age}, Queue.AP_REVIEW))
        if due and due < inv_date:
            findings.append(Finding("R24", Severity.HOLD, STAGE,
                                    f"The due date {due} is before the invoice date {inv_date}.",
                                    {"invoice_date": str(inv_date), "due_date": str(due)}, Queue.AP_REVIEW))
        checks["R24"] = f"dated {inv_date} ({age} days ago)" + (f", due {due}" if due else "")

    # R26 bill-to ----------------------------------------------------------------------------
    bill_to = inv.get("bill_to_name")
    ours = [company.get("name", "")] + company.get("aliases", [])
    if bill_to:
        score = max(fuzz.token_sort_ratio(norm_company(bill_to), norm_company(n)) for n in ours)
        if score >= 90:
            checks["R26"] = f"billed to {bill_to} (ours, {score:.0f}%)"
        elif score < cfg.get("bill_to_reject_below", 60):
            findings.append(Finding("R26", Severity.REJECT, STAGE,
                                    f"The invoice is addressed to '{bill_to}', not to {company.get('name')}. "
                                    "We cannot pay another company's invoice.",
                                    {"bill_to": bill_to, "similarity": round(score)}))
        else:
            findings.append(Finding("R26", Severity.HOLD, STAGE,
                                    f"Bill-to '{bill_to}' only partly matches {company.get('name')} "
                                    f"({score:.0f}%). Confirm it is addressed to us.",
                                    {"bill_to": bill_to, "similarity": round(score)}, Queue.AP_REVIEW))
    else:
        findings.append(Finding("R26", Severity.HOLD, STAGE,
                                "No bill-to name was found, so we cannot confirm the invoice is addressed to us.",
                                {}, Queue.AP_REVIEW))
    return findings, {"checks": checks}
