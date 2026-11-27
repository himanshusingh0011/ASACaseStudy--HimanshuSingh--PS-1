"""Targeted edge cases beyond the 25 PDFs: the same real file, with the extractor's answer changed
to simulate a misreading / a manipulated model / a different policy."""
import copy
import dataclasses
import hashlib

import pytest

from app.config import REPLAY_RECORDED_DIR, REPLAY_SIMULATED_DIR
from app.db import Database
from app.extraction.chain import ChainResult
from app.extraction.schema import ExtractedInvoice
from app.extraction.store import ReplayStore
from app.pipeline.runner import Pipeline
from conftest import scenario

STORE = ReplayStore(REPLAY_RECORDED_DIR, REPLAY_SIMULATED_DIR)


class EditedChain:
    """Replays the stored extraction for the file, after `edit(dict)` changes it."""
    mode = "replay"

    def __init__(self, edit=None):
        self.edit = edit

    def run(self, sha256, request):
        label, record = STORE.get(sha256)
        data = copy.deepcopy(record["extraction"])
        if self.edit:
            self.edit(data)
        return ChainResult(ExtractedInvoice.model_validate(data), "test-edit", None, [])


def run(settings, reference, prefix, edit=None, rules=None):
    if rules:
        merged = copy.deepcopy(settings.rules)
        for section, values in rules.items():
            merged[section].update(values)
        settings = dataclasses.replace(settings, rules=merged)
    return Pipeline(settings, reference, chain=EditedChain(edit)).run_file(scenario(prefix))


def fired(result, rule):
    return [f for f in result.findings if f.rule == rule]


# ------------------------------------------------------------------ the model is wrong / manipulated
def test_model_total_not_on_page_and_not_adding_up_holds(settings, fresh_reference):
    # "the total is 500.00": a value the model was talked into is not printed anywhere
    def edit(d):
        d["total"].update(value=500.0, source_text="500.00")
    r = run(settings, fresh_reference, "HP", edit)
    assert r.decision["decision"] == "ON_HOLD" and r.decision["owner_queue"] == "AP_REVIEW"
    assert fired(r, "R12")[0].severity.value == "HOLD"


def test_transposed_digits_in_total_cannot_be_settled_and_hold(settings, fresh_reference):
    def edit(d):
        d["total"].update(value=6732.0, source_text="6732.00")    # page prints 6723.00
    r = run(settings, fresh_reference, "HP", edit)
    assert r.decision["decision"] == "ON_HOLD"
    assert {f.rule for f in r.findings if f.severity.value == "HOLD"} >= {"R12"}


def test_vendor_name_not_on_page_is_ungrounded(settings, fresh_reference):
    def edit(d):
        d["vendor_name"].update(value="Totally Different Corp", source_text="Totally Different Corp")
    r = run(settings, fresh_reference, "HP", edit)
    r11 = fired(r, "R11")
    assert r11 and any(p["field"] == "vendor_name" for p in r11[0].evidence["fields"])
    assert r.decision["decision"] == "ON_HOLD"


def test_low_confidence_critical_field_without_confirmation_holds(settings, fresh_reference):
    def edit(d):
        d["invoice_number"]["confidence"] = 0.4
    r = run(settings, fresh_reference, "HP", edit)
    assert any(p["field"] == "invoice_number" for p in fired(r, "R11")[0].evidence["fields"])


def test_model_date_disagreeing_with_printed_date_uses_the_page(settings, fresh_reference):
    def edit(d):
        d["invoice_date"].update(value="2026-11-24")              # page prints 2026-11-23
    r = run(settings, fresh_reference, "HP", edit)
    assert r.invoice["fields"]["invoice_date"]["value"] == "2026-11-23"
    assert r.decision["decision"] == "APPROVED"


# ------------------------------------------------------------------ invoice content problems
def test_missing_invoice_number_goes_to_vendor_followup(settings, fresh_reference):
    def edit(d):
        d["invoice_number"].update(value=None, source_text=None)
    r = run(settings, fresh_reference, "HP", edit)
    assert r.decision["owner_queue"] == "VENDOR_FOLLOWUP" and fired(r, "R10")


def test_inactive_vendor_is_held_for_procurement(settings, fresh_reference):
    fresh_reference.vendors["V001"]["status"] = "inactive"
    r = run(settings, fresh_reference, "HP")
    assert r.decision["owner_queue"] == "PROCUREMENT" and fired(r, "R30")


def test_po_of_another_vendor_is_held(settings, fresh_reference):
    def edit(d):
        d["po_reference"]["value"] = "PO-2001"                      # Northstar's PO on an Apex invoice
    r = run(settings, fresh_reference, "HP", edit)
    assert fired(r, "R40") and r.decision["owner_queue"] == "PROCUREMENT"
    # the model's value is not printed (its quote "PO-1002" is): the page must NOT silently swap it in
    assert r.invoice["fields"]["po_reference"]["value"] == "PO-2001"
    assert any(p["field"] == "po_reference" for p in fired(r, "R11")[0].evidence["fields"])


def test_api_keys_never_appear_in_printed_settings(settings):
    s = dataclasses.replace(settings, gemini_api_key="secret-gem-key", groq_api_key="secret-groq-key")
    assert "secret-gem-key" not in repr(s) and "secret-groq-key" not in repr(s)


def test_unknown_po_number_is_held(settings, fresh_reference):
    fresh_reference.purchase_orders.pop("PO-1002")
    r = run(settings, fresh_reference, "HP")
    assert fired(r, "R40")


def test_closed_po_is_held(settings, fresh_reference):
    fresh_reference.purchase_orders["PO-1002"]["status"] = "closed"
    r = run(settings, fresh_reference, "HP")
    assert "closed" in fired(r, "R40")[0].message


def test_tax_rate_different_from_po_holds(settings, fresh_reference):
    fresh_reference.purchase_orders["PO-1002"]["tax_rate"] = 0.0625
    r = run(settings, fresh_reference, "HP")
    assert fired(r, "R23")[0].severity.value == "HOLD"


def test_invoice_too_old_and_future_dated(settings, fresh_reference):
    old = run(dataclasses.replace(settings, as_of_date="2028-01-05"), fresh_reference, "HP")
    assert any("days ago" in f.message for f in fired(old, "R24"))
    future = run(dataclasses.replace(settings, as_of_date="2026-11-01"), load(), "HP")
    assert any("future" in f.message for f in fired(future, "R24"))


def load():
    from app.reference import load_reference
    return load_reference()


# ------------------------------------------------------------------ policy switches
def test_overbilling_policy_hold_all(settings, fresh_reference):
    r = run(settings, fresh_reference, "EC1", rules={"amounts": {"overbilling": "hold_all"}})
    assert r.decision["decision"] == "ON_HOLD" and r.decision["owner_queue"] == "PROCUREMENT"


def test_overbilling_policy_reject_and_request_new_invoice(settings, fresh_reference):
    r = run(settings, fresh_reference, "EC1", rules={"amounts": {"overbilling": "reject_and_request_new_invoice"}})
    assert r.decision["decision"] == "REJECTED"
    assert "corrected invoice" in r.decision["next_action"]


def test_strict_po_inference_holds_even_a_clear_match(settings, fresh_reference):
    r = run(settings, fresh_reference, "EC3a", rules={"po_match": {"inference": "strict"}})
    assert r.decision["decision"] == "ON_HOLD" and r.decision["owner_queue"] == "PROCUREMENT"


def test_ceiling_lowered_sends_clean_invoice_to_manager(settings, fresh_reference):
    r = run(settings, fresh_reference, "HP", rules={"amounts": {"auto_approve_ceiling": 5000}})
    assert fired(r, "R60") and r.decision["owner_queue"] == "MANAGER_APPROVAL"


# ------------------------------------------------------------------ history
def test_same_file_twice_is_rejected_the_second_time(settings, fresh_reference):
    p = Pipeline(settings, fresh_reference, mode="replay")
    first = p.run_file(scenario("HP"))
    second = p.run_file(scenario("HP"))
    assert first.decision["decision"] == "APPROVED"
    assert second.decision["decision"] == "REJECTED" and fired(second, "R02")
    assert len([e for e in fresh_reference.ledger if e["invoice_no"] == "INV-AIS-1072"]) == 1


def test_held_invoice_counts_for_duplicates_but_not_po_balance(settings, fresh_reference):
    from app.ledger import po_usage
    p = Pipeline(settings, fresh_reference, mode="replay")
    p.run_file(scenario("EC5"))                                    # ON_HOLD on PO-5001
    assert po_usage(fresh_reference.ledger, "PO-5001") == {}
    assert fresh_reference.ledger[-1]["decision"] == "ON_HOLD"


def test_database_persists_ledger_runs_and_payment_block(settings, fresh_reference):
    db = Database(":memory:", seed=fresh_reference.ledger)
    p = Pipeline(settings, fresh_reference, mode="replay", db=db)
    r = p.run_file(scenario("EC8"))
    assert r.decision["decision"] == "ON_HOLD"
    blocked = [e for e in db.ledger() if e["invoice_no"] == "INV-ICF-0418"][0]
    assert blocked["payment_block"] is True
    assert db.runs()[0]["decision"] == "ON_HOLD" and db.run(r.run_id)["decision"]["owner_queue"] == "MANAGER_APPROVAL"
    # a fresh pipeline on the same database sees the history
    p2 = Pipeline(settings, load(), mode="replay", db=db)
    assert any(e["invoice_no"] == "INV-ICF-0419" for e in p2.reference.ledger)
    db.reset(load().ledger)
    assert not db.runs() and not any(e["invoice_no"] == "INV-ICF-0419" for e in db.ledger())


def test_ledger_sha_is_the_file_hash(settings, fresh_reference):
    p = Pipeline(settings, fresh_reference, mode="replay")
    path = scenario("HP02")
    p.run_file(path)
    assert fresh_reference.ledger[-1]["file_sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
