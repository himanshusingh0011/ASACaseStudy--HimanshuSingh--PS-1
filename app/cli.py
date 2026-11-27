"""Command line: run the pipeline on one invoice or on every test invoice.

    .venv\\Scripts\\python -m app.cli run data\\invoices\\EC2_northstar_INV-NSL-3310.pdf
    .venv\\Scripts\\python -m app.cli run <pdf> --mode replay --json
    .venv\\Scripts\\python -m app.cli run-all --mode replay
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .config import DATA_DIR
from .models import SEVERITY_ORDER, RunResult
from .pipeline.runner import Pipeline

ICON = {"passed": "OK  ", "warning": "WARN", "failed": "FAIL", "skipped": "SKIP", "error": "ERR "}


def _worst(result: RunResult) -> str:
    fs = [f for f in result.findings if f.severity.value in {"REJECT", "HOLD", "PARTIAL", "WARN"}]
    return min(fs, key=lambda f: SEVERITY_ORDER[f.severity]).severity.value if fs else "CLEAN"


def print_result(result: RunResult) -> None:
    print(f"\n{result.filename}   run {result.run_id}   rules {result.rules_version}")
    for s in result.stages:
        extra = ""
        if s.key == "S3" and s.summary.get("source"):
            extra = f"  via {s.summary['source']}" + (f" ({s.summary['model']})" if s.summary.get("model") else "")
        if s.status.value == "skipped":
            extra = f"  ({s.summary.get('reason')})"
        print(f"  [{ICON[s.status.value]}] {s.key} {s.name:<10} {s.duration_ms:>5} ms{extra}")
        for f in s.findings:
            q = f"  -> {f.queue.value}" if f.queue else ""
            print(f"         {f.rule} {f.severity.value:<6} {f.message}{q}")
    print(f"  so far: {_worst(result)}")


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(prog="app.cli")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="run one PDF")
    r.add_argument("pdf", type=Path)
    a = sub.add_parser("run-all", help="run every PDF in data/invoices")
    for p in (r, a):
        p.add_argument("--mode", choices=["auto", "live", "replay"], default=None)
        p.add_argument("--json", action="store_true", help="print the full result as JSON")
    args = ap.parse_args(argv)

    pipeline = Pipeline(mode=args.mode)
    files = [args.pdf] if args.cmd == "run" else sorted((DATA_DIR / "invoices").glob("*.pdf"))
    results = [pipeline.run_file(f) for f in files]
    if args.json:
        out = [r.to_dict() for r in results]
        print(json.dumps(out[0] if args.cmd == "run" else out, indent=2, ensure_ascii=False, default=str))
    else:
        for res in results:
            print_result(res)
    return 0


if __name__ == "__main__":
    sys.exit(main())
