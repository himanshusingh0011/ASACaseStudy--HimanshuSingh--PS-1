"""End to end: every test invoice gets the decision a person wrote down BEFORE the pipeline existed
(tests/expected_outcomes.json, generated from data/scenarios.yaml). Each runs against the seed
history only, so one scenario can never change another's result."""
import json
from pathlib import Path

import pytest

from app.pipeline.runner import Pipeline
from conftest import ROOT, SCENARIO_FILES

EXPECTED = json.loads((ROOT / "tests" / "expected_outcomes.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def results(settings):
    from app.reference import load_reference
    out = {}
    for path in SCENARIO_FILES:
        out[path.name] = Pipeline(settings, load_reference(), mode="replay").run_file(path)
    return out


def test_every_scenario_has_an_expected_outcome():
    assert {p.name for p in SCENARIO_FILES} == set(EXPECTED)


@pytest.mark.parametrize("name", sorted(EXPECTED), ids=lambda n: n.split("_")[0])
def test_decision_matches_expected(results, name):
    exp, r = EXPECTED[name], results[name]
    d = r.decision
    assert d["decision"] == exp["decision"], d["headline"]
    assert d["approved_amount"] == pytest.approx(exp["approved_amount"], abs=0.01)
    assert d["held_amount"] == pytest.approx(exp["held_amount"], abs=0.01)
    assert d["owner_queue"] == exp["owner_queue"]
    fired = r.fired()
    assert set(exp["rules_must_fire"]) <= fired, f"fired: {sorted(fired)}"
    assert not (set(exp.get("rules_must_not_fire", [])) & fired), f"fired: {sorted(fired)}"
    for eff in exp.get("side_effects", []):
        assert any(s.get("payment_block") == eff["payment_block"] for s in d["side_effects"])


@pytest.mark.parametrize("name", sorted(n for n, e in EXPECTED.items() if e["decision"] == "APPROVED"),
                         ids=lambda n: n.split("_")[0])
def test_clean_invoices_raise_no_warning_or_worse_except_expected(results, name):
    allowed = set(EXPECTED[name]["rules_must_fire"])
    assert results[name].fired() <= allowed, sorted(results[name].fired())


def test_every_critical_value_is_grounded_on_clean_invoices(results):
    for name, r in results.items():
        if EXPECTED[name]["decision"] != "APPROVED":
            continue
        s4 = next(s for s in r.stages if s.key == "S4")
        got, total = s4.summary["critical_grounded"].split("/")
        assert got == total, (name, s4.summary)


def test_explanations_are_specific(results):
    ec1 = results["EC1_apex_INV-AIS-1069.pdf"].decision
    assert "$5,346.00" in ec1["headline"] and "$1,782.00" in ec1["headline"]
    assert "50 x SB-200" in ec1["next_action"] and "100 x BK-M8" in ec1["next_action"]
    ec6 = results["EC6_apex-lookalike_INV-AIS-1080.pdf"].decision
    assert "identity not confirmed" in ec6["headline"] and "U+0430" in ec6["headline"]
    ec2 = results["EC2_northstar_INV-NSL-3310.pdf"].decision
    assert "+1 773 555 0188" in ec2["next_action"]          # the number ON FILE, not from the invoice
    ec7 = results["EC7_meridian_MOS-5560_scan.pdf"]
    r12 = next(f for f in ec7.findings if f.rule == "R12")
    assert r12.evidence["accepted"] == 2851.20 and set(r12.evidence["agreeing"]) == {"ocr", "arithmetic"}


def test_partial_records_only_the_approved_quantity(settings, fresh_reference):
    from app.ledger import po_usage
    p = Pipeline(settings, fresh_reference, mode="replay")
    p.run_file(next(x for x in SCENARIO_FILES if x.name.startswith("EC1_")))
    used = po_usage(fresh_reference.ledger, "PO-1001")
    assert used["SB-200"]["qty"] == 600 and used["BK-M8"]["qty"] == 1000      # PO now exactly full
    entry = fresh_reference.ledger[-1]
    assert entry["decision"] == "PARTIALLY_APPROVED"
    assert [ln["approved_qty"] for ln in entry["lines"]] == [150, 300]
