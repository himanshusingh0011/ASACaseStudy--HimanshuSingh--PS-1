"""Runner guarantees: events, skipped stages, crashes become holds, every run ends in a decision."""
from app.models import Severity, StageStatus
from app.pipeline.runner import Pipeline
from conftest import scenario

KEYS = ["S1", "S2", "S3", "S4", "S5", "S6", "S7", "S8", "S9", "S10", "S11"]


def test_full_run_emits_events_in_order(settings, fresh_reference):
    events = []
    result = Pipeline(settings, fresh_reference, mode="replay").run_file(scenario("HP"), events.append)
    types = [e["type"] for e in events]
    assert types[0] == "run_started" and types[-1] == "run_finished"
    assert types.count("stage_started") == types.count("stage_finished") == len(result.stages)
    assert [s.key for s in result.stages] == KEYS
    assert result.extraction["invoice_number"]["value"] == "INV-AIS-1072"
    assert result.decision["decision"] == "APPROVED"
    assert events[-1]["result"]["decision"]["decision"] == "APPROVED"


def test_unreadable_file_skips_checks_but_still_decides(settings, fresh_reference):
    result = Pipeline(settings, fresh_reference, mode="replay").run_bytes(b"not a pdf", "x.pdf")
    status = {s.key: s.status for s in result.stages}
    assert status["S1"] == StageStatus.FAILED
    assert all(status[k] == StageStatus.SKIPPED for k in KEYS[1:9])
    assert result.stages[1].summary["reason"] == "not a PDF"
    assert status["S10"] == StageStatus.FAILED and status["S11"] == StageStatus.PASSED
    assert result.decision["decision"] == "ON_HOLD" and result.decision["owner_queue"] == "AP_REVIEW"
    assert result.stages[-1].summary["ledger"].startswith("not recorded")


def test_stage_crash_becomes_a_hold_and_stops_the_checks(settings, fresh_reference):
    p = Pipeline(settings, fresh_reference, mode="replay")

    def boom(ctx):
        raise RuntimeError("bug")

    p.stages[1] = ("S2", "Integrity", boom, None, False)
    result = p.run_file(scenario("HP"))
    s2 = result.stages[1]
    assert s2.status == StageStatus.ERROR
    assert [(f.rule, f.severity) for f in s2.findings] == [("SYS", Severity.HOLD)]
    assert result.stages[2].status == StageStatus.SKIPPED
    assert result.decision["decision"] == "ON_HOLD"          # a bug never approves


def test_decide_crash_still_fails_safe(settings, fresh_reference):
    p = Pipeline(settings, fresh_reference, mode="replay")

    def boom(ctx):
        raise RuntimeError("bug")

    p.stages[9] = ("S10", "Decide", boom, "always", True)
    result = p.run_file(scenario("HP"))
    assert result.decision["decision"] == "ON_HOLD"
