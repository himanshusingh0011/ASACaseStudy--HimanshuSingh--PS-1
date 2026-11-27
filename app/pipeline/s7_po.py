"""S7 · PO match: which purchase order is this invoice billing, and does every line belong to it?

Explicit PO reference: it must exist, belong to this vendor and be open (R40).
No reference: score the vendor's open POs; accept only one clear winner (R41, assumption A7).
Then map every invoice line to a PO line, by SKU first, description second (R42), and compare
the invoice subtotal with what those lines cost at PO prices (R43). Currency must match (R25).
"""
from __future__ import annotations

import datetime as dt

from ..ledger import po_remaining, po_remaining_value
from ..models import Finding, Queue, RunContext, Severity
from ..normalize import compact, description_similarity, money, norm_po

STAGE = "S7"


def _price_fit(inv_price: float | None, po_price: float, tol: float) -> float:
    if inv_price is None or po_price <= 0:
        return 0.0
    rel = abs(inv_price - po_price) / po_price
    return 1.0 if rel <= tol else max(0.0, 1.0 - rel)


def match_line(line, po: dict, tol: float, min_sim: float) -> tuple[dict | None, dict]:
    """Best PO line for one invoice line: exact SKU, else description + price similarity."""
    if line.sku:
        for pl in po["lines"]:
            if compact(pl["sku"]) == compact(line.sku):
                return pl, {"by": "sku", "score": 1.0}
    best, best_score, best_sim = None, 0.0, 0.0
    for pl in po["lines"]:
        sim = description_similarity(line.description, pl["description"])
        score = 0.5 * sim + 0.5 * _price_fit(line.unit_price, pl["unit_price"], tol)
        if score > best_score:
            best, best_score, best_sim = pl, score, sim
    if best is not None and best_sim >= min_sim:
        return best, {"by": "description", "score": round(best_score, 3), "similarity": best_sim}
    return None, {"by": None, "score": round(best_score, 3), "similarity": best_sim}


def score_po(inv, po: dict, ledger: list[dict], weights: dict, tol: float) -> dict:
    """R41 candidate score: amount fit, line similarity, date plausibility."""
    sub = inv.get("subtotal") or sum(ln.amount or 0 for ln in inv.lines)
    remaining = po_remaining_value(po, ledger)
    amount_fit = (min(sub, remaining) / max(sub, remaining)) if sub and remaining else 0.0
    line_scores = []
    for ln in inv.lines:
        best = 0.0
        for pl in po["lines"]:
            sku_hit = bool(ln.sku) and compact(ln.sku) == compact(pl["sku"])
            s = 1.0 if sku_hit else 0.5 * description_similarity(ln.description, pl["description"]) + \
                0.5 * _price_fit(ln.unit_price, pl["unit_price"], tol)
            best = max(best, s)
        line_scores.append(best)
    line_fit = sum(line_scores) / len(line_scores) if line_scores else 0.0
    date_fit = 0.0
    try:
        days = (dt.date.fromisoformat(inv.get("invoice_date")) - dt.date.fromisoformat(po["po_date"])).days
        date_fit = 1.0 if 0 <= days <= 180 else (0.5 if 0 <= days <= 400 else 0.0)
    except (TypeError, ValueError):
        pass
    score = weights["amount"] * amount_fit + weights["lines"] * line_fit + weights["date"] * date_fit
    return {"po_number": po["po_number"], "score": round(score, 3),
            "parts": {"amount": round(amount_fit, 3), "lines": round(line_fit, 3), "date": date_fit},
            "remaining_value": remaining}


def run(ctx: RunContext) -> tuple[list[Finding], dict]:
    inv = ctx.invoice
    cfg = ctx.settings.rules.get("po_match", {})
    tol = cfg.get("price_tolerance", 0.01)
    pos = ctx.reference.purchase_orders
    ledger = ctx.reference.ledger
    vendor = ctx.vendor
    findings: list[Finding] = []
    summary: dict = {}

    ref = inv.get("po_reference")
    po = None
    if ref:
        key = norm_po(ref)
        po = next((p for p in pos.values() if norm_po(p["po_number"]) == key), None)
        summary["reference"] = ref
        if po is None:
            findings.append(Finding("R40", Severity.HOLD, STAGE,
                                    f"PO {ref} does not exist in the purchasing system.",
                                    {"po_reference": ref}, Queue.PROCUREMENT))
        elif vendor and po["vendor_id"] != vendor["vendor_id"]:
            owner = ctx.reference.vendors.get(po["vendor_id"], {}).get("legal_name", po["vendor_id"])
            findings.append(Finding("R40", Severity.HOLD, STAGE,
                                    f"PO {po['po_number']} belongs to {owner}, not to {vendor['legal_name']}.",
                                    {"po": po["po_number"], "po_vendor": po["vendor_id"],
                                     "invoice_vendor": vendor["vendor_id"]}, Queue.PROCUREMENT))
            po = None
        elif po["status"] != "open":
            findings.append(Finding("R40", Severity.HOLD, STAGE,
                                    f"PO {po['po_number']} is {po['status']}; nothing more can be billed on it.",
                                    {"po": po["po_number"], "status": po["status"]}, Queue.PROCUREMENT))
    elif vendor is None:
        summary["reference"] = None
        findings.append(Finding("R41", Severity.HOLD, STAGE,
                                "No PO reference and the vendor is unknown, so no PO can be inferred.",
                                {}, Queue.PROCUREMENT))
    else:
        summary["reference"] = None
        open_pos = [p for p in pos.values() if p["vendor_id"] == vendor["vendor_id"] and p["status"] == "open"]
        cands = sorted((score_po(inv, p, ledger, cfg.get("weights"), tol) for p in open_pos),
                       key=lambda c: -c["score"])
        summary["candidates"] = cands[:5]
        top = cands[0] if cands else None
        margin = round(top["score"] - (cands[1]["score"] if len(cands) > 1 else 0.0), 3) if top else 0
        clear = top and top["score"] >= cfg.get("infer_min_score", 0.85) and margin >= cfg.get("infer_min_margin", 0.15)
        ranked = ", ".join(f"{c['po_number']} {c['score']:.2f}" for c in cands[:3]) or "none"
        if clear and cfg.get("inference", "auto") == "auto":
            po = pos[top["po_number"]]
            ctx.po_inferred = True
            findings.append(Finding("R41", Severity.INFO, STAGE,
                                    f"No PO printed. Inferred {po['po_number']} (score {top['score']:.2f}, "
                                    f"next best {top['score'] - margin:.2f}): the only open PO whose lines and "
                                    "amount fit.", {"candidates": cands[:3], "margin": margin}))
        elif clear:
            findings.append(Finding("R41", Severity.HOLD, STAGE,
                                    f"No PO printed. {top['po_number']} fits clearly (score {top['score']:.2f}), "
                                    "but strict mode requires a person to confirm inferred POs.",
                                    {"candidates": cands[:3]}, Queue.PROCUREMENT))
        else:
            findings.append(Finding("R41", Severity.HOLD, STAGE,
                                    f"No PO printed and no single PO fits clearly (ranked: {ranked}). "
                                    "Procurement must pick the PO, or ask the vendor for it.",
                                    {"candidates": cands[:5], "margin": margin}, Queue.PROCUREMENT))

    ctx.po = po
    if po is None:
        return findings, summary
    summary.update({"po_number": po["po_number"], "inferred": ctx.po_inferred, "po_date": po["po_date"],
                    "po_value": po["po_value"], "tax_rate": po["tax_rate"]})

    # R25 currency ------------------------------------------------------------------------
    cur = inv.get("currency")
    if cur and cur != po["currency"]:
        findings.append(Finding("R25", Severity.HOLD, STAGE,
                                f"Invoice is in {cur} but {po['po_number']} is in {po['currency']}.",
                                {"invoice": cur, "po": po["currency"]}, Queue.PROCUREMENT))

    # R42 line mapping + price --------------------------------------------------------------
    remaining = po_remaining(po, ledger)
    matched_value, mapping = 0.0, []
    for ln in inv.lines:
        pl, how = match_line(ln, po, tol, cfg.get("line_match_min", 0.5))
        ln.match = how
        if pl is None:
            findings.append(Finding("R42", Severity.HOLD, STAGE,
                                    f"Line {ln.index} '{ln.description}' does not match any line on {po['po_number']}.",
                                    {"line": ln.index, "description": ln.description, "best_score": how["score"]},
                                    Queue.PROCUREMENT))
            mapping.append({"line": ln.index, "po_line": None})
            continue
        ln.po_line = dict(pl, po_number=po["po_number"])
        if ln.qty is not None:
            matched_value += ln.qty * pl["unit_price"]
        entry = {"line": ln.index, "po_line": pl["line_no"], "sku": pl["sku"], "by": how["by"],
                 "invoice_price": ln.unit_price, "po_price": pl["unit_price"],
                 "qty": ln.qty, "po_qty": pl["qty"], "open_qty": remaining.get(pl["sku"])}
        mapping.append(entry)
        if ln.unit_price is not None and abs(ln.unit_price - pl["unit_price"]) / pl["unit_price"] > tol:
            pct = (ln.unit_price - pl["unit_price"]) / pl["unit_price"] * 100
            findings.append(Finding("R42", Severity.HOLD, STAGE,
                                    f"{ln.label}: billed at {money(ln.unit_price)} per unit, PO price is "
                                    f"{money(pl['unit_price'])} ({pct:+.1f}%, tolerance ±{tol * 100:.0f}%).",
                                    {"line": ln.index, "sku": pl["sku"], "invoice_price": ln.unit_price,
                                     "po_price": pl["unit_price"], "pct": round(pct, 2)}, Queue.PROCUREMENT))
    summary["lines"] = mapping

    # R43 subtotal vs matched PO value ---------------------------------------------------------
    sub = inv.get("subtotal")
    if sub is not None and matched_value and all(m["po_line"] for m in mapping):
        matched_value = round(matched_value, 2)
        diff = round(sub - matched_value, 2)
        allowed = round(min(cfg.get("total_tolerance_pct", 0.02) * matched_value, cfg.get("total_tolerance_abs", 250)), 2)
        summary["subtotal_vs_po"] = {"invoice": sub, "at_po_prices": matched_value, "diff": diff, "allowed": allowed}
        if abs(diff) > allowed:
            findings.append(Finding("R43", Severity.HOLD, STAGE,
                                    f"Subtotal {money(sub)} vs {money(matched_value)} for the same quantities at "
                                    f"PO prices: {money(diff)} over the allowed {money(allowed)}.",
                                    summary["subtotal_vs_po"], Queue.PROCUREMENT))
        elif abs(diff) > 0.01:
            findings.append(Finding("R43", Severity.WARN, STAGE,
                                    f"Subtotal is {money(diff)} away from PO prices, within the allowed {money(allowed)}.",
                                    summary["subtotal_vs_po"]))
    return findings, summary
