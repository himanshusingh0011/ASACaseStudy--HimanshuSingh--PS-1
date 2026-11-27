"""S8 · Duplicate check: "is this invoice billing a delivery we have already been billed for?"

Similar amount / items / PO is NOT evidence: a legitimate second batch looks exactly like a
duplicate on those fields. Evidence is the invoice number (R50) and the delivery itself:
delivery note / BOL / load / service ticket number, or the service period (R51). A look-alike
(same vendor, same total, same items) is only a trigger to check whether the PO has room for
another batch (R52) and whether either invoice names its delivery (R53).

Compared with every earlier invoice from the same vendor, including ones on hold (A8).
"""
from __future__ import annotations

import re
from collections import Counter

from ..ledger import po_remaining, vendor_entries
from ..models import Finding, Queue, RunContext, Severity
from ..normalize import close, compact, money, norm_invoice_no, norm_ref

STAGE = "S8"
RESEND = re.compile(r"second notice|reminder|overdue|copy|duplicate|re-?sent|past due", re.I)


def _line_key(lines: list[dict]) -> Counter:
    return Counter((compact(ln.get("sku")) or compact(ln.get("description")), float(ln.get("qty") or 0))
                   for ln in lines)


def _evidence(delivery_ref, service_period) -> tuple[str | None, str | None]:
    return norm_ref(delivery_ref), (compact(service_period) or None)


def run(ctx: RunContext) -> tuple[list[Finding], dict]:
    inv = ctx.invoice
    vendor = ctx.vendor
    cfg = ctx.settings.rules.get("duplicates", {})
    findings: list[Finding] = []
    if vendor is None:
        return [Finding("R50", Severity.INFO, STAGE,
                        "Vendor unknown, so the invoice cannot be compared with the vendor's history.", {})], \
            {"compared_with": 0}

    history = [e for e in vendor_entries(ctx.reference.ledger, vendor["vendor_id"])
               if e.get("file_sha256") != ctx.sha256]
    number = norm_invoice_no(inv.get("invoice_number"))
    total, date = inv.get("total"), inv.get("invoice_date")
    ref, period = _evidence(inv.get("delivery_reference"), inv.get("service_period"))
    my_lines = [{"sku": ln.po_line["sku"] if ln.po_line else ln.sku, "description": ln.description,
                 "qty": ln.qty} for ln in inv.lines]
    my_key = _line_key(my_lines)
    summary: dict = {"compared_with": len(history), "normalised_number": number,
                     "delivery_evidence": {"reference": inv.get("delivery_reference"),
                                           "service_period": inv.get("service_period")}}

    note = inv.get("notes_text") or ""
    if RESEND.search(note):
        findings.append(Finding("R50", Severity.INFO, STAGE,
                                f"The invoice is marked '{RESEND.search(note).group(0)}'. Re-sent copies are "
                                "a common source of double payment, so the history check matters here.",
                                {"note": note}))

    for e in history:
        e_ref, e_period = _evidence(e.get("delivery_ref"), e.get("service_period"))
        label = f"{e['invoice_no']} ({e.get('invoice_date')}, {money(e.get('total'))}, {e.get('decision')}" + \
                (f", paid {e['paid_date']}" if e.get("paid_date") else "") + ")"
        ev = {"earlier_invoice": e["invoice_no"], "earlier_run": e.get("run_id"),
              "earlier_date": e.get("invoice_date"), "earlier_total": e.get("total"),
              "earlier_decision": e.get("decision"), "earlier_paid": e.get("paid_date")}

        # R50 same invoice number --------------------------------------------------------------
        if number and norm_invoice_no(e["invoice_no"]) == number:
            same_amount = close(total, e.get("total"), 0.01)
            same_date = date == e.get("invoice_date")
            if same_amount and same_date:
                findings.append(Finding("R50", Severity.REJECT, STAGE,
                                        f"Invoice {inv.get('invoice_number')} is the same invoice as {label}: same "
                                        "number (after normalising), same amount, same date. It must not be paid twice.",
                                        dict(ev, invoice_number=inv.get("invoice_number"), normalised=number)))
            else:
                diffs = [w for w, same in (("amount", same_amount), ("invoice date", same_date)) if not same]
                findings.append(Finding("R50", Severity.HOLD, STAGE,
                                        f"Invoice number {inv.get('invoice_number')} was already used on {label}, but "
                                        f"the {' and '.join(diffs)} {'differ' if len(diffs) > 1 else 'differs'}. Either a corrected invoice or a vendor "
                                        "whose numbering restarts; a person must link or separate the two.",
                                        dict(ev, differs=diffs), Queue.AP_REVIEW))

        # R51 same delivery ---------------------------------------------------------------------
        same_ref = bool(ref and e_ref and ref == e_ref)
        same_period = bool(period and e_period and period == e_period)
        if same_ref or same_period:
            what = (f"delivery reference {inv.get('delivery_reference')}" if same_ref
                    else f"service period '{inv.get('service_period')}'")
            findings.append(Finding("R51", Severity.HOLD, STAGE,
                                    f"The same {what} was already billed on {label}. This looks like the same "
                                    "delivery billed twice.", dict(ev, matched_on="delivery reference" if same_ref
                                                                    else "service period"), Queue.AP_REVIEW))

        # look-alike: same total + same items -------------------------------------------------------
        lookalike = close(total, e.get("total"), cfg.get("lookalike_total_tolerance", 1.0)) and \
            _line_key(e.get("lines", [])) == my_key
        if not lookalike:
            continue
        room = True
        if ctx.po and e.get("po_number") and norm_ref(e["po_number"]) == norm_ref(ctx.po["po_number"]):
            rem = po_remaining(ctx.po, ctx.reference.ledger)
            room = all(rem.get(ln["sku"], 0) >= (ln["qty"] or 0) for ln in my_lines if ln["sku"])
        mine_has = bool(ref or period)
        theirs_has = bool(e_ref or e_period)
        if not room:
            findings.append(Finding("R52", Severity.HOLD, STAGE,
                                    f"Looks identical to {label} (same total and items), and "
                                    f"{ctx.po['po_number']} has no quantity left for another batch. A genuine "
                                    "extra batch would need a PO amendment first.", dict(ev, po=ctx.po["po_number"]),
                                    Queue.AP_REVIEW))
        elif not mine_has and not theirs_has:
            findings.append(Finding("R53", Severity.HOLD, STAGE,
                                    f"Looks identical to {label}, and neither invoice names its delivery. Confirm "
                                    "with receiving that this is a separate delivery (one click).", ev, Queue.AP_REVIEW))
        elif not (same_ref or same_period):
            mine = inv.get("delivery_reference") or inv.get("service_period")
            findings.append(Finding("R53", Severity.INFO, STAGE,
                                    f"Similar to {e['invoice_no']} (same total and items), but it is for a different "
                                    f"delivery ({mine}) and the PO has room, so it is treated as a separate batch.",
                                    dict(ev, this_delivery=mine)))
    return findings, summary
