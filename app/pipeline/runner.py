"""Run the stages in order, time them, and stream progress events.

Guarantees:
- every stage produces a StageResult, even if it crashes (status "error" + a SYS HOLD finding,
  so a bug can never let an invoice through);
- once a stage sets ctx.abort_reason (unreadable file, crash), the remaining stages are
  recorded as "skipped" with the reason, instead of silently missing;
- events go to an optional callback (the live run view subscribes to these).
"""
from __future__ import annotations

import time
import traceback
import uuid
from functools import partial
from pathlib import Path
from typing import Callable

from ..config import Settings, get_settings
from ..extraction.chain import ExtractionChain
from ..models import (Finding, Queue, RunContext, RunResult, Severity, StageResult, StageStatus,
                      now_iso, status_from_findings)
from ..reference import ReferenceData, load_reference
from . import s1_ingest, s2_integrity, s3_extract

Event = dict
StageFn = Callable[[RunContext], tuple[list[Finding], dict]]


class Pipeline:
    def __init__(self, settings: Settings | None = None, reference: ReferenceData | None = None,
                 chain: ExtractionChain | None = None, mode: str | None = None):
        self.settings = settings or get_settings()
        self.reference = reference or load_reference()
        self.chain = chain or s3_extract.make_chain(self.settings, mode)
        self.stages: list[tuple[str, str, StageFn]] = [
            ("S1", "Ingest", s1_ingest.run),
            ("S2", "Integrity", s2_integrity.run),
            ("S3", "Extract", partial(s3_extract.run, chain=self.chain)),
        ]

    def run_file(self, path: Path, on_event: Callable[[Event], None] | None = None) -> RunResult:
        return self.run_bytes(path.read_bytes(), path.name, on_event, path=path)

    def run_bytes(self, data: bytes, filename: str, on_event: Callable[[Event], None] | None = None,
                  path: Path | None = None) -> RunResult:
        emit = on_event or (lambda e: None)
        ctx = RunContext(run_id=uuid.uuid4().hex[:12], filename=filename, data=data,
                         settings=self.settings, reference=self.reference, path=path)
        started = now_iso()
        emit({"type": "run_started", "run_id": ctx.run_id, "filename": filename, "at": started,
              "stages": [{"key": k, "name": n} for k, n, _ in self.stages]})

        results: list[StageResult] = []
        for key, name, fn in self.stages:
            if ctx.abort_reason:
                res = StageResult(key, name, StageStatus.SKIPPED, now_iso(), 0,
                                  summary={"reason": ctx.abort_reason})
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
                ctx.abort_reason = f"{name} error"
            res = StageResult(key, name, status, at, int((time.perf_counter() - t0) * 1000),
                              findings, summary)
            results.append(res)
            emit({"type": "stage_finished", "run_id": ctx.run_id, "stage": res.to_dict()})

        if ctx.doc is not None:
            ctx.doc.close()
        result = RunResult(
            run_id=ctx.run_id, filename=filename, sha256=ctx.sha256, started_at=started,
            finished_at=now_iso(), rules_version=self.settings.rules_version, stages=results,
            extraction=ctx.extraction.model_dump() if ctx.extraction else None,
            extraction_meta=ctx.extraction_meta)
        emit({"type": "run_finished", "run_id": ctx.run_id, "result": result.to_dict()})
        return result
