"""Core types shared by every stage: findings, stage results, the run context."""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:  # pragma: no cover
    import pymupdf

    from .config import Settings
    from .extraction.schema import ExtractedInvoice
    from .invoice import Invoice
    from .pdf.textlayer import TextSpan
    from .reference import ReferenceData


class Severity(str, Enum):
    """Ordered from most to least severe. Decision precedence: REJECT > HOLD > PARTIAL > APPROVE."""
    REJECT = "REJECT"
    HOLD = "HOLD"
    PARTIAL = "PARTIAL"
    WARN = "WARN"
    INFO = "INFO"


SEVERITY_ORDER = {s: i for i, s in enumerate(Severity)}


class Queue(str, Enum):
    """Who owns a held invoice. Listed in priority order (highest first)."""
    FRAUD_REVIEW = "FRAUD_REVIEW"
    MANAGER_APPROVAL = "MANAGER_APPROVAL"
    PROCUREMENT = "PROCUREMENT"
    VENDOR_FOLLOWUP = "VENDOR_FOLLOWUP"
    AP_REVIEW = "AP_REVIEW"


class StageStatus(str, Enum):
    PASSED = "passed"
    WARNING = "warning"
    FAILED = "failed"
    SKIPPED = "skipped"
    ERROR = "error"


@dataclass
class Finding:
    rule: str
    severity: Severity
    stage: str
    message: str
    evidence: dict[str, Any] = field(default_factory=dict)
    queue: Queue | None = None

    def to_dict(self) -> dict:
        return {"rule": self.rule, "severity": self.severity.value, "stage": self.stage,
                "message": self.message, "evidence": self.evidence,
                "queue": self.queue.value if self.queue else None}


@dataclass
class StageResult:
    key: str
    name: str
    status: StageStatus
    started_at: str
    duration_ms: int
    findings: list[Finding] = field(default_factory=list)
    summary: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {"key": self.key, "name": self.name, "status": self.status.value,
                "started_at": self.started_at, "duration_ms": self.duration_ms,
                "findings": [f.to_dict() for f in self.findings], "summary": self.summary}


@dataclass
class PageInfo:
    number: int                 # 1-based
    width: float
    height: float
    visible_chars: int
    image_coverage: float       # share of the page covered by images (0-1)
    kind: str                   # "native" | "scanned"


@dataclass
class RunContext:
    run_id: str
    filename: str
    data: bytes
    settings: "Settings"
    reference: "ReferenceData"
    path: Path | None = None
    sha256: str = ""
    doc: "pymupdf.Document | None" = None
    pages: list[PageInfo] = field(default_factory=list)
    spans: list["TextSpan"] = field(default_factory=list)
    extraction: "ExtractedInvoice | None" = None
    extraction_meta: dict[str, Any] = field(default_factory=dict)
    abort_reason: str | None = None      # set when later stages cannot run (e.g. unreadable file)
    chain: Any = None                    # per-run extraction chain override (else the pipeline's)
    # filled by S4-S10
    invoice: "Invoice | None" = None     # normalised + grounded invoice (S4)
    # S6: the vendor-master row. If vendor_confirmed is False it is only a NAME candidate (P8):
    # PO and duplicate checks still run against it so the reviewer sees everything, but S6 has
    # already held the invoice.
    vendor: dict | None = None
    vendor_confirmed: bool = False
    po: dict | None = None               # matched purchase order (S7)
    po_inferred: bool = False
    held: dict[str, Any] = field(default_factory=dict)      # S9: amount held from a partial
    side_effects: list[dict] = field(default_factory=list)  # e.g. payment block on an earlier invoice
    findings_so_far: list[Finding] = field(default_factory=list)   # runner fills; S10 decides on it
    decision: dict | None = None         # S10
    ledger_entry: dict | None = None     # S11

    @property
    def is_scanned(self) -> bool:
        return bool(self.pages) and all(p.kind == "scanned" for p in self.pages)


@dataclass
class RunResult:
    run_id: str
    filename: str
    sha256: str
    started_at: str
    finished_at: str
    rules_version: str
    stages: list[StageResult]
    extraction: dict | None
    extraction_meta: dict
    decision: dict = field(default_factory=dict)
    invoice: dict | None = None

    @property
    def findings(self) -> list[Finding]:
        return [f for s in self.stages for f in s.findings]

    def fired(self) -> set[str]:
        """Rules that produced a finding at WARN or worse (INFO notes do not count)."""
        return {f.rule for f in self.findings if f.severity != Severity.INFO}

    def to_dict(self) -> dict:
        return {"run_id": self.run_id, "filename": self.filename, "sha256": self.sha256,
                "started_at": self.started_at, "finished_at": self.finished_at,
                "rules_version": self.rules_version, "decision": self.decision,
                "stages": [s.to_dict() for s in self.stages],
                "findings": [f.to_dict() for f in self.findings],
                "invoice": self.invoice,
                "extraction": self.extraction, "extraction_meta": self.extraction_meta}


def now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="milliseconds")


def status_from_findings(findings: list[Finding]) -> StageStatus:
    if any(f.severity in (Severity.REJECT, Severity.HOLD) for f in findings):
        return StageStatus.FAILED
    if any(f.severity in (Severity.PARTIAL, Severity.WARN) for f in findings):
        return StageStatus.WARNING
    return StageStatus.PASSED
