"""Runner guarantees: events, skipped stages, crashes become holds."""
from app.models import Severity, StageStatus
from app.pipeline.runner import Pipeline
from conftest import scenario


def test_full_run_emits_events_in_order():
    events = []
    result = Pipeline(mode="replay").run_file(scenario("HP"), events.append)
    types = [e["type"] for e in events]
    assert types[0] == "run_started" and types[-1] == "run_finished"
    assert types.count("stage_started") == types.count("stage_finished") == len(result.stages)
    assert result.extraction["invoice_number"]["value"] == "INV-AIS-1072"


def test_unreadable_file_skips_later_stages():
    result = Pipeline(mode="replay").run_bytes(b"not a pdf", "x.pdf")
    assert [s.status for s in result.stages] == [StageStatus.FAILED, StageStatus.SKIPPED, StageStatus.SKIPPED]
    assert result.stages[1].summary["reason"] == "not a PDF"


def test_stage_crash_becomes_a_hold_and_stops_the_run():
    p = Pipeline(mode="replay")

    def boom(ctx):
        raise RuntimeError("bug")

    p.stages[1] = ("S2", "Integrity", boom)
    result = p.run_file(scenario("HP"))
    s2 = result.stages[1]
    assert s2.status == StageStatus.ERROR
    assert [(f.rule, f.severity) for f in s2.findings] == [("SYS", Severity.HOLD)]
    assert result.stages[2].status == StageStatus.SKIPPED
