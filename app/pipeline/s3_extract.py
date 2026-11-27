"""S3 · Extract: turn the document into structured fields. The model reads; it decides nothing.

What the model gets: the VISIBLE text layer (hidden and covered text was set aside in S1/S2)
plus page images. What comes back is validated against ExtractedInvoice before anything uses it.

Rules: R13 (no source could extract the invoice -> HOLD, a person keys it in).
"""
from __future__ import annotations

import time

from ..config import REPLAY_RECORDED_DIR, REPLAY_SIMULATED_DIR, Settings
from ..extraction.chain import ExtractionChain
from ..extraction.prompt import SYSTEM_PROMPT, user_prompt
from ..extraction.providers.base import ExtractionRequest
from ..extraction.providers.gemini import GeminiProvider
from ..extraction.providers.groq import GroqProvider
from ..extraction.schema import NUMBER_FIELDS, TEXT_FIELDS
from ..extraction.store import ExtractionCache, ReplayStore
from ..models import Finding, Queue, RunContext, Severity
from ..pdf.textlayer import visible_text

STAGE = "S3"


def make_chain(settings: Settings, mode: str | None = None) -> ExtractionChain:
    timeout = settings.rules.get("extraction", {}).get("timeout_s", 60)
    providers = [
        GeminiProvider(settings.gemini_api_key, settings.gemini_model_text,
                       settings.gemini_model_vision, timeout_s=timeout,
                       model_fallback=settings.gemini_model_fallback),
        GroqProvider(settings.groq_api_key, settings.groq_model, timeout_s=timeout),
    ]
    return ExtractionChain(providers, ExtractionCache(settings.cache_dir),
                           ReplayStore(REPLAY_RECORDED_DIR, REPLAY_SIMULATED_DIR),
                           mode=mode or settings.extraction_mode)


def render_pages(ctx: RunContext) -> list[bytes]:
    cfg = ctx.settings.rules.get("extraction", {})
    dpi, quality = cfg.get("render_dpi", 150), cfg.get("jpeg_quality", 80)
    return [page.get_pixmap(dpi=dpi).tobytes(output="jpg", jpg_quality=quality) for page in ctx.doc]


def build_request(ctx: RunContext) -> ExtractionRequest:
    text = visible_text(ctx.spans)
    return ExtractionRequest(
        system_prompt=SYSTEM_PROMPT,
        user_prompt=user_prompt(text, len(ctx.pages), ctx.is_scanned),
        images_jpeg=render_pages(ctx),
        scanned=ctx.is_scanned,
    )


def run(ctx: RunContext, chain: ExtractionChain | None = None) -> tuple[list[Finding], dict]:
    chain = chain or make_chain(ctx.settings)
    t0 = time.perf_counter()
    request = build_request(ctx)
    excluded = sum(len(s.text.strip()) for s in ctx.spans if not s.visible and not s.ocr_layer)
    result = chain.run(ctx.sha256, request)

    summary: dict = {
        "mode": chain.mode,
        "source": result.source,
        "model": result.model,
        "attempts": result.attempts,
        "input": {"visible_chars": len(visible_text(ctx.spans)), "images": len(request.images_jpeg),
                  "image_kb": round(sum(map(len, request.images_jpeg)) / 1024, 1),
                  "hidden_chars_not_sent": excluded, "scanned": request.scanned},
        "ms": int((time.perf_counter() - t0) * 1000),
    }
    ctx.extraction_meta = {"source": result.source, "model": result.model, "attempts": result.attempts}

    if result.extraction is None:
        tried = ", ".join(f"{a['source']}: {a.get('error', 'failed')}" for a in result.attempts) or "nothing"
        return [Finding("R13", Severity.HOLD, STAGE,
                        "The invoice could not be read automatically. A person needs to key it in.",
                        {"attempts": result.attempts, "tried": tried}, Queue.AP_REVIEW)], summary

    inv = result.extraction
    ctx.extraction = inv
    fields = {name: getattr(inv, name) for name in (*TEXT_FIELDS, *NUMBER_FIELDS)}
    found = {k: f for k, f in fields.items() if f.value is not None}
    summary.update({
        "fields_found": len(found),
        "fields_total": len(fields),
        "line_items": len(inv.line_items),
        "lowest_confidence": (min(((k, f.confidence) for k, f in found.items()), key=lambda kv: kv[1])
                              if found else None),
    })

    findings: list[Finding] = []
    if result.source == "replay:simulated":
        why = ("Replay mode (no network)" if chain.mode == "replay"
               else "No live AI provider answered")
        findings.append(Finding(
            "R13", Severity.INFO, STAGE,
            f"{why}: a simulated extraction built from the test data was used. "
            "Every later check still runs on it.",
            {"attempts": result.attempts}))
    return findings, summary
