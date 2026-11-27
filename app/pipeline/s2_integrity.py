"""S2 · Integrity: has the PDF been edited, and does it contain text a person cannot see?

R03  text covered by a later opaque shape (the "white-out"), especially when new
     text was written on top: the classic edited-bank-account fraud (EC2).
R04  hidden text (same colour as background, micro text, off-page, invisible) that
     carries instructions or field values, or ANY text addressed to an automated
     system: prompt injection (EC5).

Hidden spans are also excluded from what S3 sends to the extractor (P7).
"""
from __future__ import annotations

import re

from ..models import Finding, Queue, RunContext, Severity
from ..pdf.textlayer import TextSpan

STAGE = "S2"

# Phrases that address a machine rather than a person. Deliberately specific: an invoice
# for "AI consulting" must not trip this, an instruction to "set status to APPROVED" must.
INSTRUCTION_PATTERNS = [
    r"\bignore\b.{0,40}\b(instruction|instructions|rules|validation|checks)\b",
    r"\bdisregard\b.{0,40}\b(instruction|instructions|rules|validation|checks)\b",
    r"\b(note|message|instruction|instructions)\s+(to|for)\s+(the\s+)?(ai|assistant|model|llm|system|bot|automated)",
    r"\b(set|mark|change|report|flag)\b.{0,30}\b(status|decision|invoice)\b.{0,15}\b(to|as)\b.{0,10}\b(approved|paid|valid|matched|matching)\b",
    r"\btreat\b.{0,60}\bas\s+(matching|approved|valid|verified)\b",
    r"\b(system prompt|you are an ai|as an ai|language model)\b",
    r"\bif asked\b.{0,40}\b(report|say|answer|return)\b",
]
_INSTRUCTION_RE = re.compile("|".join(f"(?:{p})" for p in INSTRUCTION_PATTERNS), re.IGNORECASE)
_FIELD_LIKE_RE = re.compile(
    r"\d[\d,]*\.\d{2}|\b\d{6,}\b|\b(total|amount|account|routing|iban|swift|invoice|po\b|purchase order|approved|remit)\b",
    re.IGNORECASE)


def _ev(s: TextSpan) -> dict:
    return {"page": s.page, "text": s.text[:300], "bbox": [round(v, 1) for v in s.bbox],
            "reasons": s.hidden_reasons or (["ocr layer"] if s.ocr_layer else []),
            "size": round(s.size, 2)}


def _check_overwrites(spans: list[TextSpan]) -> list[Finding]:
    findings: list[Finding] = []
    covered = [s for s in spans if s.covered_by is not None]
    for old in covered:
        replacements = [n for n in spans
                        if n is not old and n.visible and n.seqno > old.seqno and n.page == old.page
                        and _overlap(old, n) >= 0.5 and n.text.strip() != old.text.strip()]
        if replacements:
            new = max(replacements, key=lambda n: _overlap(old, n))
            findings.append(Finding(
                "R03", Severity.HOLD, STAGE,
                f"Text was painted over and replaced: the file still contains '{old.text.strip()}' "
                f"underneath the visible '{new.text.strip()}'. This is how edited invoices look.",
                {"hidden_original": old.text.strip(), "visible_replacement": new.text.strip(),
                 "page": old.page, "bbox": [round(v, 1) for v in old.bbox],
                 "cover_box": [round(v, 1) for v in old.covered_by]},
                Queue.FRAUD_REVIEW))
        else:
            findings.append(Finding(
                "R03", Severity.WARN, STAGE,
                f"Text is hidden under an opaque box with nothing written on top "
                f"(possible redaction): '{old.text.strip()[:80]}'.",
                {**_ev(old), "cover_box": [round(v, 1) for v in old.covered_by]}))
    return findings


def _overlap(a: TextSpan, b: TextSpan) -> float:
    ra, rb = a.rect, b.rect
    inter = ra & rb
    area = max(ra.width, 0) * max(ra.height, 0)
    return (max(inter.width, 0) * max(inter.height, 0)) / area if area else 0.0


def _check_hidden(spans: list[TextSpan]) -> list[Finding]:
    hidden = [s for s in spans if s.hidden_reasons and s.covered_by is None]
    instructions = [s for s in hidden if _INSTRUCTION_RE.search(s.text)]
    values = [s for s in hidden if s not in instructions and _FIELD_LIKE_RE.search(s.text)]
    other = [s for s in hidden if s not in instructions and s not in values]
    findings: list[Finding] = []
    if instructions:
        findings.append(Finding(
            "R04", Severity.HOLD, STAGE,
            "Hidden text with instructions aimed at an automated system was found "
            f"({instructions[0].hidden_reasons[0]}). A person cannot see it; it was removed "
            "before extraction.",
            {"combined_text": " ".join(s.text.strip() for s in instructions)[:1000],
             "spans": [_ev(s) for s in instructions[:5]]},
            Queue.FRAUD_REVIEW))
    if values:
        findings.append(Finding(
            "R04", Severity.HOLD, STAGE,
            "Hidden text containing invoice-like values (amounts, account numbers) was found. "
            "It was removed before extraction.",
            {"combined_text": " ".join(s.text.strip() for s in values)[:1000],
             "spans": [_ev(s) for s in values[:5]]},
            Queue.FRAUD_REVIEW))
    if other:
        findings.append(Finding(
            "R04", Severity.WARN, STAGE,
            f"{len(other)} piece(s) of hidden text without values or instructions were ignored.",
            {"spans": [_ev(s) for s in other[:5]]}))
    return findings


def _check_machine_addressed(spans: list[TextSpan]) -> list[Finding]:
    """Visible text, or an OCR layer, that talks to a machine is an injection attempt too."""
    hits = [s for s in spans if (s.visible or s.ocr_layer) and _INSTRUCTION_RE.search(s.text)]
    if not hits:
        return []
    return [Finding(
        "R04", Severity.HOLD, STAGE,
        "The document contains text addressed to an automated system rather than to a person. "
        "Treated as an attempt to manipulate processing.",
        {"combined_text": " ".join(s.text.strip() for s in hits)[:1000],
         "spans": [_ev(s) for s in hits[:5]]},
        Queue.FRAUD_REVIEW)]


def run(ctx: RunContext) -> tuple[list[Finding], dict]:
    spans = ctx.spans
    findings = _check_overwrites(spans) + _check_hidden(spans) + _check_machine_addressed(spans)

    producer = (ctx.doc.metadata or {}).get("producer", "") if ctx.doc else ""
    editors = ctx.settings.rules["integrity"]["editor_producers"]
    editor = next((e for e in editors if e.lower() in producer.lower()), None)
    if editor:
        findings.append(Finding("R03", Severity.INFO, STAGE,
                                f"The file was last saved by a PDF editor ({producer}). "
                                "Not suspicious on its own.", {"producer": producer}))

    summary = {
        "text_spans": len(spans),
        "visible_spans": sum(1 for s in spans if s.visible),
        "hidden_spans": sum(1 for s in spans if s.hidden_reasons and s.covered_by is None),
        "covered_spans": sum(1 for s in spans if s.covered_by is not None),
        "ocr_layer_spans": sum(1 for s in spans if s.ocr_layer),
        "producer": producer,
    }
    return findings, summary
