"""S1 · Ingest: can we read this file at all, have we seen these exact bytes before,
and is each page native (text layer) or scanned (image only)?

Rules: R01 (unreadable / out of limits), R02 (exact file duplicate).
"""
from __future__ import annotations

import pymupdf

from ..models import Finding, PageInfo, Queue, RunContext, Severity
from ..pdf.textlayer import analyse_document, image_coverage
from ..reference import sha256_bytes

STAGE = "S1"


def _r01(message: str, **evidence) -> Finding:
    return Finding("R01", Severity.HOLD, STAGE, message, evidence, Queue.AP_REVIEW)


def run(ctx: RunContext) -> tuple[list[Finding], dict]:
    cfg = ctx.settings.rules["ingest"]
    findings: list[Finding] = []
    size_mb = len(ctx.data) / (1024 * 1024)
    ctx.sha256 = sha256_bytes(ctx.data)
    summary: dict = {"sha256": ctx.sha256, "size_kb": round(len(ctx.data) / 1024, 1)}

    if not ctx.data:
        ctx.abort_reason = "empty file"
        return [_r01("The file is empty. Ask the vendor to resend it.")], summary
    if size_mb > cfg["max_upload_mb"]:
        ctx.abort_reason = "file too large"
        return [_r01(f"The file is {size_mb:.1f} MB, above the {cfg['max_upload_mb']} MB limit.",
                     size_mb=round(size_mb, 1))], summary
    if not ctx.data.lstrip()[:5].startswith(b"%PDF"):
        ctx.abort_reason = "not a PDF"
        return [_r01("This is not a PDF file. Ask the vendor for the invoice as a PDF.",
                     first_bytes=ctx.data[:8].hex())], summary

    try:
        doc = pymupdf.open(stream=ctx.data, filetype="pdf")
    except Exception as exc:  # corrupt / truncated
        ctx.abort_reason = "unreadable PDF"
        return [_r01("The PDF is damaged and cannot be opened. Ask the vendor to resend it.",
                     error=str(exc)[:200])], summary
    if doc.needs_pass:
        ctx.abort_reason = "password protected"
        return [_r01("The PDF is password-protected. Ask the vendor for an unprotected copy.")], summary
    if doc.page_count == 0:
        ctx.abort_reason = "no pages"
        return [_r01("The PDF has no pages.")], summary
    if doc.page_count > cfg["max_pages"]:
        ctx.abort_reason = "too many pages"
        return [_r01(f"The PDF has {doc.page_count} pages, above the {cfg['max_pages']}-page limit. "
                     "It may contain several documents.", pages=doc.page_count)], summary

    ctx.doc = doc
    ctx.spans = analyse_document(doc, ctx.settings.rules)

    for page in doc:
        n = page.number + 1
        visible = sum(len(s.text.strip()) for s in ctx.spans if s.page == n and s.visible)
        coverage = image_coverage(page)
        kind = "native" if visible >= cfg["native_min_chars"] else "scanned"
        ctx.pages.append(PageInfo(number=n, width=page.rect.width, height=page.rect.height,
                                  visible_chars=visible, image_coverage=round(coverage, 2), kind=kind))

    kinds = {p.kind for p in ctx.pages}
    summary.update({
        "pages": doc.page_count,
        "kind": kinds.pop() if len(kinds) == 1 else "mixed",
        "page_detail": [{"page": p.number, "kind": p.kind, "visible_chars": p.visible_chars,
                         "image_coverage": p.image_coverage} for p in ctx.pages],
        "producer": (doc.metadata or {}).get("producer", ""),
    })

    seen = ctx.reference.ledger_by_sha256(ctx.sha256)
    if seen:
        findings.append(Finding(
            "R02", Severity.REJECT, STAGE,
            f"This exact file was already processed as {seen['invoice_no']} "
            f"({seen.get('decision', 'unknown')}"
            + (f", paid {seen['paid_date']}" if seen.get("paid_date") else "") + ")."
            + (f" The original is still waiting in {seen['owner_queue'].replace('_', ' ').title()}; this "
               "copy adds nothing." if seen.get("decision") == "ON_HOLD" and seen.get("owner_queue") else ""),
            {"previous_run": seen.get("run_id"), "invoice_no": seen.get("invoice_no"),
             "sha256": ctx.sha256}))
    return findings, summary
