"""Command line: run the pipeline on one invoice or on every test invoice.

    .venv\\Scripts\\python -m app.cli run data\\invoices\\EC2_northstar_INV-NSL-3310.pdf
    .venv\\Scripts\\python -m app.cli run <pdf> --mode replay --json
    .venv\\Scripts\\python -m app.cli run-all --mode replay --check     # compare with expected outcomes
    .venv\\Scripts\\python -m app.cli run-all --db                      # also persist to data/runtime/invoices.db
    .venv\\Scripts\\python -m app.cli reset-db                          # back to the seed history

Without --db every command starts from the seed history in memory, so results are reproducible.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .config import DATA_DIR, ROOT, get_settings
from .db import Database
from .models import RunResult
from .normalize import money
from .pipeline.runner import Pipeline
from .reference import load_reference

ICON = {"passed": "OK  ", "warning": "WARN", "failed": "FAIL", "skipped": "SKIP", "error": "ERR "}
EXPECTED = ROOT / "tests" / "expected_outcomes.json"


def print_result(result: RunResult, verbose: bool = True) -> None:
    d = result.decision
    print(f"\n{result.filename}   run {result.run_id}   rules {result.rules_version}")
    if verbose:
        for s in result.stages:
            extra = ""
            if s.key == "S3" and s.summary.get("source"):
                extra = f"  via {s.summary['source']}" + (f" ({s.summary['model']})" if s.summary.get("model") else "")
            if s.key == "S4" and s.summary.get("critical_grounded"):
                extra = f"  grounded {s.summary['critical_grounded']} fields, {s.summary['lines_grounded']} lines" \
                        f" ({s.summary['text_source']})"
            if s.status.value == "skipped":
                extra = f"  ({s.summary.get('reason')})"
            print(f"  [{ICON[s.status.value]}] {s.key:<3} {s.name:<11} {s.duration_ms:>5} ms{extra}")
            for f in s.findings:
                q = f"  -> {f.queue.value}" if f.queue else ""
                print(f"         {f.rule} {f.severity.value:<7} {f.message}{q}")
    print(f"  => {d['decision']}: {d['headline']}")
    print(f"     next: {d['next_action']}")
    if d.get("side_effects"):
        print(f"     side effects: {d['side_effects']}")


def check(results: list[RunResult]) -> int:
    expected = json.loads(EXPECTED.read_text(encoding="utf-8"))
    print(f"\n{'invoice':<46} {'decision':<19} {'approved':>11} {'held':>11} {'queue':<17} check")
    bad = 0
    for r in results:
        d, exp = r.decision, expected.get(r.filename)
        if exp is None:
            continue
        fired = r.fired()
        problems = []
        if d["decision"] != exp["decision"]:
            problems.append(f"decision {d['decision']} != {exp['decision']}")
        if abs(d["approved_amount"] - exp["approved_amount"]) > 0.01:
            problems.append(f"approved {d['approved_amount']} != {exp['approved_amount']}")
        if abs(d["held_amount"] - exp["held_amount"]) > 0.01:
            problems.append(f"held {d['held_amount']} != {exp['held_amount']}")
        if d["owner_queue"] != exp["owner_queue"]:
            problems.append(f"queue {d['owner_queue']} != {exp['owner_queue']}")
        miss = [x for x in exp["rules_must_fire"] if x not in fired]
        extra = [x for x in exp.get("rules_must_not_fire", []) if x in fired]
        if miss:
            problems.append(f"did not fire {miss}")
        if extra:
            problems.append(f"must not fire {extra}")
        for eff in exp.get("side_effects", []):
            if not any(s.get("payment_block") == eff.get("payment_block") for s in d.get("side_effects", [])):
                problems.append(f"missing side effect {eff}")
        bad += bool(problems)
        print(f"{r.filename[:46]:<46} {d['decision']:<19} {money(d['approved_amount']):>11} "
              f"{money(d['held_amount']):>11} {str(d['owner_queue'] or '-'):<17} "
              + ("ok" if not problems else "MISMATCH: " + "; ".join(problems)))
    print(f"\n{len(results) - bad}/{len(results)} match the hand-written expected outcome.")
    return 1 if bad else 0


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(prog="app.cli")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="run one PDF")
    r.add_argument("pdf", type=Path)
    a = sub.add_parser("run-all", help="run every PDF in data/invoices")
    a.add_argument("--check", action="store_true", help="compare with tests/expected_outcomes.json")
    a.add_argument("--brief", action="store_true", help="decision lines only")
    for p in (r, a):
        p.add_argument("--mode", choices=["auto", "live", "replay"], default=None)
        p.add_argument("--json", action="store_true", help="print the full result as JSON")
        p.add_argument("--db", action="store_true", help="read/write the SQLite ledger instead of memory")
    sub.add_parser("reset-db", help="reset data/runtime/invoices.db to the seed history")
    args = ap.parse_args(argv)

    settings = get_settings()
    if args.cmd == "reset-db":
        db = Database(settings.db_path)
        db.reset(load_reference().ledger)
        print(f"Reset {settings.db_path} to the seed history ({len(db.ledger())} invoices).")
        return 0

    reference = load_reference()
    db = Database(settings.db_path, seed=reference.ledger) if args.db else None
    pipeline = Pipeline(settings=settings, reference=reference, mode=args.mode, db=db)
    files = [args.pdf] if args.cmd == "run" else sorted((DATA_DIR / "invoices").glob("*.pdf"))
    results = [pipeline.run_file(f) for f in files]
    if args.json:
        out = [res.to_dict() for res in results]
        print(json.dumps(out[0] if args.cmd == "run" else out, indent=2, ensure_ascii=False, default=str))
        return 0
    for res in results:
        print_result(res, verbose=not getattr(args, "brief", False))
    if args.cmd == "run-all" and args.check:
        return check(results)
    return 0


if __name__ == "__main__":
    sys.exit(main())
