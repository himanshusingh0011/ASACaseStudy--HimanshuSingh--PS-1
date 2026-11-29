"""Run the stages in order, time them, and stream progress events.

Guarantees:
- every stage produces a StageResult, even if it crashes (status "error" + a SYS HOLD finding,
  so a bug can never let an invoice through);
- if the file is unreadable (S1) or a stage crashes, the following checks are recorded as
  "skipped" with the reason; if nothing could extract the invoice (S3), S4-S9 are skipped;
- S10 (decide) and S11 (record) ALWAYS run, so every run ends with a decision and an audit record;
- S7-S11 run under a lock: history is read and written as one step, so two invoices on the same
  PO can never both use the last of its balance (assumption A10);
- events go to an optional callback (the live run view subscribes to these).
"""
from __future__ import annotations

import threading
import time
import traceback
import uuid
from functools import partial
from pathlib import Path
from typing import Callable

from ..config import Settings, get_settings
from ..db import Database
from ..extraction.chain import ExtractionChain
from ..models import (Finding, Queue, RunContext, RunResult, Severity, StageResult, StageStatus,
                      now_iso, status_from_findings)
from ..reference import ReferenceData, load_reference
from . import (s1_ingest, s2_integrity, s3_extract, s4_ground, s5_consistency, s6_vendor, s7_po,
               s8_duplicates, s9_amounts, s10_decide, s11_record)

Event = dict
StageFn = Callable[[RunContext], tuple[list[Finding], dict]]

# key, name, function, needs (None | "extraction" | "always"), runs under the ledger lock
DECISION_STATUS = {"APPROVED": StageStatus.PASSED, "PARTIALLY_APPROVED": StageStatus.WARNING,
                   "ON_HOLD": StageStatus.FAILED, "REJECTED": StageStatus.FAILED}


def new_run_id() -> str:
    return uuid.uuid4().hex[:12]


class Pipeline:
    def __init__(self, settings: Settings | None = None, reference: ReferenceData | None = None,
                 chain: ExtractionChain | None = None, mode: str | None = None,
                 db: Database | None = None):
        self.settings = settings or get_settings()
        self.reference = reference or load_reference()
        self.db = db
        if db is not None:
            self.reference.ledger = db.ledger()
        self.chain = chain or s3_extract.make_chain(self.settings, mode)
        self._chains: dict[str, ExtractionChain] = {self.chain.mode: self.chain}
        self._ledger_lock = threading.Lock()
        self.stages: list[tuple[str, str, StageFn, str | None, bool]] = [
            ("S1", "Ingest", s1_ingest.run, None, False),
            ("S2", "Integrity", s2_integrity.run, None, False),
            ("S3", "Extract", lambda ctx: s3_extract.run(ctx, ctx.chain or self.chain), None, False),
            ("S4", "Ground", s4_ground.run, "extraction", False),
            ("S5", "Consistency", s5_consistency.run, "extraction", False),
            ("S6", "Vendor", s6_vendor.run, "extraction", False),
            ("S7", "PO match", s7_po.run, "extraction", True),
            ("S8", "Duplicates", s8_duplicates.run, "extraction", True),
            ("S9", "Amounts", s9_amounts.run, "extraction", True),
            ("S10", "Decide", s10_decide.run, "always", True),
            ("S11", "Record", partial(s11_record.run, db=db), "always", True),
        ]

    def chain_for(self, mode: str) -> ExtractionChain:
        if mode not in self._chains:
            self._chains[mode] = s3_extract.make_chain(self.settings, mode)
        return self._chains[mode]

    def run_file(self, path: Path, on_event: Callable[[Event], None] | None = None) -> RunResult:
        return self.run_bytes(path.read_bytes(), path.name, on_event, path=path)

    def run_bytes(self, data: bytes, filename: str, on_event: Callable[[Event], None] | None = None,
                  path: Path | None = None, run_id: str | None = None,
                  mode: str | None = None) -> RunResult:
        """`mode` overrides the extraction mode for this run only (auto / live / replay)."""
        emit = on_event or (lambda e: None)
        ctx = RunContext(run_id=run_id or new_run_id(), filename=filename, data=data,
                         settings=self.settings, reference=self.reference, path=path)
        if mode:
            ctx.chain = self.chain_for(mode)
        started = now_iso()
        emit({"type": "run_started", "run_id": ctx.run_id, "filename": filename, "at": started,
              "stages": [{"key": s[0], "name": s[1]} for s in self.stages]})

        results: list[StageResult] = []
        self._run_stages(ctx, [s for s in self.stages if not s[4]], results, emit)
        with self._ledger_lock:            # history read + decision + write as one step (A10)
            self._run_stages(ctx, [s for s in self.stages if s[4]], results, emit)
            return self._finish(ctx, results, started, filename, emit)

    def _run_stages(self, ctx: RunContext, stages: list, results: list[StageResult], emit) -> None:
        for key, name, fn, needs, _locked in stages:
            skip = None
            if needs != "always":
                if ctx.abort_reason:
                    skip = ctx.abort_reason
                elif needs == "extraction" and ctx.extraction is None:
                    skip = "nothing could be extracted from the invoice"
            if skip:
                res = StageResult(key, name, StageStatus.SKIPPED, now_iso(), 0, summary={"reason": skip})
                results.append(res)
                emit({"type": "stage_finished", "run_id": ctx.run_id, "stage": res.to_dict()})
                continue

            emit({"type": "stage_started", "run_id": ctx.run_id, "key": key, "name": name})
            at, t0 = now_iso(), time.perf_counter()
            try:
                findings, summary = fn(ctx)
                status = status_from_findings(findings)
            except Exception as exc:  # a crash must never approve anything
                findings = [Finding("SYS", Severity.HOLD, key,
                                    f"{name} failed with an internal error; the invoice needs manual review.",
                                    {"error": f"{type(exc).__name__}: {exc}",
                                     "trace": traceback.format_exc(limit=4)[-1500:]},
                                    Queue.AP_REVIEW)]
                summary, status = {}, StageStatus.ERROR
                if key not in ("S10", "S11"):
                    ctx.abort_reason = f"{name} error"
            ctx.findings_so_far.extend(findings)
            if key == "S10" and ctx.decision:
                status = DECISION_STATUS[ctx.decision["decision"]]
            res = StageResult(key, name, status, at, int((time.perf_counter() - t0) * 1000),
                              findings, summary)
            results.append(res)
            emit({"type": "stage_finished", "run_id": ctx.run_id, "stage": res.to_dict()})

    def _finish(self, ctx: RunContext, results: list[StageResult], started: str, filename: str,
                emit) -> RunResult:
        if ctx.decision is None:      # S10 itself crashed: fail safe
            ctx.decision = {"decision": "ON_HOLD", "headline": "Hold: the decision step failed.",
                            "invoice_total": None, "approved_amount": 0.0, "held_amount": 0.0,
                            "owner_queue": Queue.AP_REVIEW.value, "other_queues": [], "reasons": [],
                            "next_action": "Review manually.", "side_effects": [], "rules_fired": ["SYS"]}
        if ctx.doc is not None:
            ctx.doc.close()
        result = RunResult(
            run_id=ctx.run_id, filename=filename, sha256=ctx.sha256, started_at=started,
            finished_at=now_iso(), rules_version=self.settings.rules_version, stages=results,
            extraction=ctx.extraction.model_dump() if ctx.extraction else None,
            extraction_meta=ctx.extraction_meta, decision=ctx.decision,
            invoice=ctx.invoice.to_dict() if ctx.invoice else None)
        if self.db is not None:
            self.db.save_run(result.to_dict())
        emit({"type": "run_finished", "run_id": ctx.run_id, "result": result.to_dict()})
        return result
