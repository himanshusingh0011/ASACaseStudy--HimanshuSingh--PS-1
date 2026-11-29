"""S10 · Decide: apply the precedence model to EVERY finding from S1-S9 (P3).

    REJECT > HOLD > PARTIAL > APPROVE
    owner queue when several HOLDs fire: FRAUD_REVIEW > MANAGER_APPROVAL > PROCUREMENT >
                                          VENDOR_FOLLOWUP > AP_REVIEW

The headline and next action are built from templates over the findings, never written by the
LLM, so the explanation cannot contradict the decision.
"""
from __future__ import annotations

from ..models import SEVERITY_ORDER, Finding, Queue, RunContext, Severity
from ..normalize import money

STAGE = "S10"
QUEUE_ORDER = list(Queue)


def _invoice_total(ctx: RunContext) -> float | None:
    if ctx.invoice is not None:
        return ctx.invoice.get("total")
    if ctx.extraction is not None:
        return ctx.extraction.total.value
    return None


QUEUE_LABEL = {Queue.FRAUD_REVIEW: "Fraud Review", Queue.MANAGER_APPROVAL: "Manager Approval",
               Queue.PROCUREMENT: "Procurement", Queue.VENDOR_FOLLOWUP: "Vendor Follow-up",
               Queue.AP_REVIEW: "AP Review"}


def _who(ctx: RunContext) -> str:
    """'INV-1 from Apex Industrial Supply LLC'. A vendor not confirmed by tax ID or bank (P8) is
    named as printed, never as the master record it resembles."""
    inv = ctx.invoice
    number = inv.get("invoice_number") if inv else None
    printed = inv.get("vendor_name") if inv else None
    if ctx.vendor and ctx.vendor_confirmed:
        vendor = ctx.vendor["legal_name"]
    elif printed:
        vendor = f"'{printed}' (identity not confirmed)"
    else:
        vendor = None
    return " ".join(x for x in (number, f"from {vendor}" if vendor else None) if x) or ctx.filename


def next_action(f: Finding | None, ctx: RunContext, decision: str) -> str:
    v = ctx.vendor or {}
    phone = v.get("phone", "the number on file")
    e = f.evidence if f else {}
    if f is None:
        return "Schedule for payment on the due date." if decision == "APPROVED" else "No action."
    r = f.rule
    if r == "R02":
        return "No action: this exact file was already processed."
    if r == "R01":
        # S1's message already says what to ask for (a PDF, an unlocked copy, a fresh copy); reuse it.
        if "Ask " in f.message:
            return f.message[f.message.index("Ask "):]
        if "pages" in e:
            return ("Check whether the file holds several invoices or backup documents; upload each invoice "
                    "on its own, or ask the vendor to send them separately.")
        if "size_mb" in e:
            return "Ask the vendor for a smaller file: one invoice per PDF."
        return "Ask the vendor to resend the invoice as a PDF."
    if r in ("R13", "R11", "R12", "SYS"):
        return "Open the PDF and check the flagged values by eye, then key or confirm them."
    if r == "R03":
        return (f"Do not pay. The PDF was edited after it was made. Call {v.get('legal_name', 'the vendor')} "
                f"on {phone} (on file) to confirm the invoice and bank details.")
    if r == "R31":
        return (f"Do not pay and do not change the bank details. Call {v.get('legal_name', 'the vendor')} on "
                f"{phone} (the number on file, not one from the invoice) to verify.")
    if r == "R04":
        return ("Fraud review: the PDF contains hidden text aimed at an automated system. Check the invoice "
                "by eye against the PO and report the vendor contact.")
    if r in ("R33", "R34", "R32"):
        name = ctx.reference.vendors.get(e.get("candidate", ""), {}).get("legal_name") or v.get("legal_name", "the vendor")
        return (f"Treat as a possible impersonation of {name}. Ask {name}, on the contact details on file, "
                "whether they sent this invoice. Do not use any contact details printed on it.")
    if r == "R61":
        blocks = e.get("payment_blocks") or []
        return ("Manager approval: review the invoices in this group together"
                + (f"; the payment block on {', '.join(blocks)} stays until then." if blocks else "."))
    if r == "R60":
        return "Send to a manager for approval (above the auto-approve limit)."
    if r == "R50" and f.severity == Severity.REJECT:
        paid = e.get("earlier_paid")
        return (f"Tell the vendor this invoice was already processed as {e.get('earlier_invoice')}"
                + (f" and paid on {paid}." if paid else ".") + " No payment.")
    if r == "R50":
        return (f"Compare with {e.get('earlier_invoice')} ({e.get('earlier_date')}). If it is a new charge, "
                "release it; if it replaces the earlier one, void the earlier invoice first.")
    if r in ("R51", "R52", "R53"):
        return (f"Compare side by side with {e.get('earlier_invoice')}. Release only if receiving confirms a "
                "separate delivery.")
    if r == "R44":
        over = ", ".join(f"{o['excess_qty']:g} x {o['sku']}" for o in e.get("lines", []))
        if decision == "REJECTED":
            return f"Return to the vendor and ask for a corrected invoice without the excess ({over})."
        return (f"Ask Procurement whether to raise a PO amendment for {over}, or ask the vendor for a credit "
                "note for the held amount.")
    if r == "R41":
        cands = ", ".join(f"{c['po_number']} ({c['score']:.2f})" for c in e.get("candidates", [])[:3])
        return f"Procurement: pick the PO this invoice belongs to (candidates: {cands}) or ask the vendor for it."
    if r in ("R40", "R42", "R43", "R25"):
        return "Procurement: confirm the PO and prices with the buyer, or ask the vendor for a corrected invoice."
    if r == "R30":
        return "Procurement: onboard or reactivate the vendor before anything is paid."
    if r == "R10":
        return f"Ask the vendor for a complete invoice ({', '.join(e.get('missing', []))})."
    if r == "R26":
        return "Return the invoice to the vendor: it is addressed to another company."
    if r in ("R20", "R21", "R22", "R23", "R24"):
        return "Ask the vendor for a corrected invoice, or confirm the figures with them."
    return "Review the findings."


def run(ctx: RunContext) -> tuple[list[Finding], dict]:
    fs = ctx.findings_so_far
    blocking = [f for f in fs if f.severity in (Severity.REJECT, Severity.HOLD, Severity.PARTIAL)]
    blocking.sort(key=lambda f: (SEVERITY_ORDER[f.severity],
                                 QUEUE_ORDER.index(f.queue) if f.queue else len(QUEUE_ORDER)))
    total = _invoice_total(ctx)
    holds = [f for f in fs if f.severity == Severity.HOLD]
    partials = [f for f in fs if f.severity == Severity.PARTIAL]
    rejects = [f for f in fs if f.severity == Severity.REJECT]
    who = _who(ctx)
    owner_finding: Finding | None = None
    approved = held = 0.0

    if rejects:
        decision, owner = "REJECTED", None
        owner_finding = rejects[0]
        headline = f"Reject {who}: {rejects[0].message}"
    elif holds:
        decision = "ON_HOLD"
        owner = min((f.queue for f in holds if f.queue), key=QUEUE_ORDER.index, default=Queue.AP_REVIEW)
        owner_finding = next(f for f in holds if f.queue == owner) if any(f.queue == owner for f in holds) else holds[0]
        held = total or 0.0
        n = len(holds)
        amount = f" ({money(total)})" if total is not None else ""   # no amount when nothing was read
        headline = (f"Hold {who}{amount} for {QUEUE_LABEL[owner]}: "
                    f"{owner_finding.message}" + (f" (+{n - 1} more issue{'s' if n > 2 else ''})" if n > 1 else ""))
    elif partials:
        held = round(min(ctx.held.get("amount", 0.0), total or 0.0), 2)
        approved = round((total or 0.0) - held, 2)
        owner_finding = partials[0]
        owner = owner_finding.queue or Queue.PROCUREMENT
        if approved <= 0.005:
            decision, approved, held = "ON_HOLD", 0.0, total or 0.0
            headline = f"Hold {who} ({money(total)}) for Procurement: {owner_finding.message}"
        else:
            decision = "PARTIALLY_APPROVED"
            headline = (f"Approve {money(approved)} of {money(total)} for {who}. The remaining {money(held)} "
                        f"exceeds {ctx.po['po_number'] if ctx.po else 'the PO'} and is held for Procurement.")
    else:
        decision, owner, approved = "APPROVED", None, total or 0.0
        warns = [f for f in fs if f.severity == Severity.WARN]
        headline = f"Approve {who} for {money(total)}. All checks passed" + (
            f" ({len(warns)} warning{'s' if len(warns) > 1 else ''} noted)." if warns else ".")

    other_queues = sorted({f.queue.value for f in holds + partials if f.queue and f.queue != owner},
                          key=lambda q: QUEUE_ORDER.index(Queue(q)))
    record = {
        "decision": decision,
        "headline": headline,
        "invoice_total": total,
        "approved_amount": round(approved, 2),
        "held_amount": round(held, 2) if decision != "REJECTED" else 0.0,
        "owner_queue": owner.value if owner else None,
        "other_queues": other_queues,
        "reasons": [{"rule": f.rule, "severity": f.severity.value, "stage": f.stage, "message": f.message,
                     "queue": f.queue.value if f.queue else None} for f in blocking],
        "next_action": next_action(owner_finding, ctx, decision),
        "side_effects": ctx.side_effects,
        "counts": {s.value: sum(f.severity == s for f in fs) for s in Severity},
        "rules_fired": sorted({f.rule for f in fs if f.severity != Severity.INFO}),
        "vendor_id": (ctx.vendor or {}).get("vendor_id"),
        "vendor_confirmed": ctx.vendor_confirmed,
        "po_number": ctx.po["po_number"] if ctx.po else None,
        "po_inferred": ctx.po_inferred,
    }
    ctx.decision = record
    return [], {k: record[k] for k in ("decision", "approved_amount", "held_amount", "owner_queue",
                                       "other_queues", "next_action")}
