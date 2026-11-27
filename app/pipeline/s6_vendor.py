"""S6 · Vendor match: who sent this, and do we pay them to the account on file?

Identity rule (P8): a vendor is only *linked* by a hard identifier, tax ID or bank account,
matching the vendor master exactly. A similar NAME is only a candidate: fuzzy matching is
exactly what a look-alike fraudster relies on.

Rules: R30 unknown / inactive vendor, R31 bank account differs from the master,
       R32 tax ID differs, R33 name resembles a vendor but no hard identifier matches,
       R34 vendor name mixes alphabets (Latin + Cyrillic look-alikes).
"""
from __future__ import annotations

import re

from rapidfuzz import fuzz

from ..models import Finding, Queue, RunContext, Severity
from ..normalize import mixed_script_words, norm_account, norm_company, norm_tax_id

STAGE = "S6"
BANK_CHANGE = re.compile(r"bank(ing)?\s+(details|account|information).{0,40}(chang|updat|new)|"
                         r"(new|updated|changed)\s+(bank|remit|payment)", re.I)


def _name_score(name: str, vendor: dict) -> float:
    n = norm_company(name)
    return max(fuzz.token_sort_ratio(n, norm_company(v)) for v in [vendor["legal_name"], *vendor["aliases"]])


def run(ctx: RunContext) -> tuple[list[Finding], dict]:
    inv = ctx.invoice
    vendors = list(ctx.reference.vendors.values())
    cfg = ctx.settings.rules.get("vendor", {})
    findings: list[Finding] = []
    name = inv.get("vendor_name") or ""
    tax, acct = norm_tax_id(inv.get("vendor_tax_id")), norm_account(inv.get("bank_account"))

    by_tax = next((v for v in vendors if tax and norm_tax_id(v["tax_id"]) == tax), None)
    by_bank = next((v for v in vendors if acct and norm_account(v["bank_account"]) == acct), None)
    scored = sorted(((round(_name_score(name, v)), v) for v in vendors), key=lambda t: -t[0]) if name else []
    by_name = scored[0][1] if scored and scored[0][0] >= cfg.get("name_match_min", 88) else None
    name_score = scored[0][0] if scored else 0

    # R34: alphabet mixing in the name as PRINTED (S4 kept the page's characters) -------------
    mixed = mixed_script_words(name)
    if mixed:
        chars = ", ".join(f"'{c['char']}' {c['unicode']} {c['name'].title()}" for w in mixed for c in w["foreign_chars"])
        findings.append(Finding(
            "R34", Severity.HOLD, STAGE,
            f"The vendor name '{name}' mixes alphabets: {chars}. It looks identical to a Latin name "
            "but is not; genuine company names never do this.",
            {"name": name, "words": mixed}, Queue.FRAUD_REVIEW))

    linked = by_tax or by_bank
    summary: dict = {"name_on_invoice": name, "tax_id_on_invoice": inv.get("vendor_tax_id"),
                     "bank_on_invoice": inv.get("bank_account"),
                     "matched_by": [k for k, v in (("tax ID", by_tax), ("bank account", by_bank)) if v],
                     "name_candidate": by_name["vendor_id"] if by_name else None,
                     "name_score": name_score,
                     "top_name_scores": [{"vendor_id": v["vendor_id"], "score": s} for s, v in scored[:3]]}

    if by_tax and by_bank and by_tax["vendor_id"] != by_bank["vendor_id"]:
        findings.append(Finding(
            "R31", Severity.HOLD, STAGE,
            f"The tax ID belongs to {by_tax['legal_name']} but the bank account belongs to "
            f"{by_bank['legal_name']}. Payment would go to a different vendor.",
            {"tax_id_vendor": by_tax["vendor_id"], "bank_vendor": by_bank["vendor_id"]}, Queue.FRAUD_REVIEW))

    if linked:
        v = linked
        ctx.vendor, ctx.vendor_confirmed = v, True
        summary.update({"vendor_id": v["vendor_id"], "legal_name": v["legal_name"], "confirmed": True})
        if v["status"] != "active":
            findings.append(Finding("R30", Severity.HOLD, STAGE,
                                    f"{v['legal_name']} is {v['status']} in the vendor master. Procurement "
                                    "must reactivate it before anything is paid.",
                                    {"vendor_id": v["vendor_id"], "status": v["status"]}, Queue.PROCUREMENT))
        # R31: bank account must be the one on file (A9: never updated from an invoice)
        if acct and norm_account(v["bank_account"]) != acct:
            note = inv.get("notes_text") or ""
            says_changed = bool(BANK_CHANGE.search(note))
            findings.append(Finding(
                "R31", Severity.HOLD, STAGE,
                f"Remit-to account {inv.get('bank_account')} is not the account on file for {v['legal_name']} "
                f"(ending {v['bank_account'][-4:]})."
                + (" The invoice itself says the banking details changed, which is the classic wording of "
                   "payment-redirection fraud." if says_changed else "")
                + f" Verify by calling {v['phone']} (the number on file), never a number on the invoice.",
                {"on_invoice": inv.get("bank_account"), "on_file_last4": v["bank_account"][-4:],
                 "invoice_note": note or None, "phone_on_file": v["phone"]}, Queue.FRAUD_REVIEW))
        elif not acct:
            findings.append(Finding("R31", Severity.INFO, STAGE,
                                    f"No bank account printed; payment goes to the account on file "
                                    f"(ending {v['bank_account'][-4:]}).", {}))
        # R32: tax ID must match
        if tax and norm_tax_id(v["tax_id"]) != tax:
            findings.append(Finding(
                "R32", Severity.HOLD, STAGE,
                f"Tax ID {inv.get('vendor_tax_id')} does not match {v['legal_name']}'s tax ID on file "
                f"({v['tax_id']}).", {"on_invoice": inv.get("vendor_tax_id"), "on_file": v["tax_id"]},
                Queue.FRAUD_REVIEW))
        # a hard identifier matched but the name is unrelated: worth a look, not a block
        if name and _name_score(name, v) < 60:
            findings.append(Finding("R33", Severity.WARN, STAGE,
                                    f"Linked to {v['legal_name']} by {' and '.join(summary['matched_by'])}, "
                                    f"but the printed name '{name}' does not resemble it.",
                                    {"name_score": round(_name_score(name, v))}))
        return findings, summary

    # nothing hard matched ------------------------------------------------------------------
    if by_name:
        ctx.vendor, ctx.vendor_confirmed = by_name, False
        summary.update({"vendor_id": by_name["vendor_id"], "legal_name": by_name["legal_name"], "confirmed": False})
        printed = [k for k, val in (("tax ID", tax), ("bank account", acct)) if val]
        if printed:
            findings.append(Finding(
                "R33", Severity.HOLD, STAGE,
                f"The name looks like {by_name['legal_name']} ({name_score}% similar), but the "
                f"{' and the '.join(printed)} on the invoice do not match {by_name['legal_name']}'s records "
                f"(tax ID {by_name['tax_id']}, account ending {by_name['bank_account'][-4:]}). Treat as a "
                f"possible impersonation; contact {by_name['legal_name']} on {by_name['phone']}.",
                {"candidate": by_name["vendor_id"], "name_score": name_score,
                 "tax_id_on_invoice": inv.get("vendor_tax_id"), "tax_id_on_file": by_name["tax_id"],
                 "bank_on_invoice": inv.get("bank_account"),
                 "bank_on_file_last4": by_name["bank_account"][-4:]}, Queue.FRAUD_REVIEW))
        else:
            findings.append(Finding(
                "R33", Severity.HOLD, STAGE,
                f"The name matches {by_name['legal_name']}, but the invoice shows no tax ID or bank account "
                "to confirm it really comes from them. Ask the vendor for an invoice with their tax ID.",
                {"candidate": by_name["vendor_id"], "name_score": name_score}, Queue.VENDOR_FOLLOWUP))
        return findings, summary

    findings.append(Finding(
        "R30", Severity.HOLD, STAGE,
        f"'{name or 'unknown'}' is not in the vendor master (no tax ID, bank account or name match). "
        "Procurement must onboard the vendor before anything is paid.",
        {"name": name, "tax_id": inv.get("vendor_tax_id"), "closest": summary["top_name_scores"][:1]},
        Queue.PROCUREMENT))
    summary["confirmed"] = False
    return findings, summary
