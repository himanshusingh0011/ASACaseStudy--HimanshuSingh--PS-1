"""S4 · Ground & normalise: is every value the model returned really printed on the page?

For each field: look for it in the VISIBLE text layer (native pages) or in OCR boxes (scanned
pages). Found -> grounded, with page + box, and the page's own characters replace the model's
string (the model silently "fixed" EC6's Cyrillic letter; the page did not). Then normalise:
dates, amounts, currency, bill-to first line, SKU out of the description.

Amounts get up to three independent readings: the model, the page (text layer or OCR) at the
spot the model read, and the invoice's own arithmetic. If they disagree, a value is accepted
only when at least two agree (EC7: the model read a smudged 5 as 6; OCR and subtotal + tax
both say 2,851.20).

Rules: R11 (critical field ungrounded / low confidence and unconfirmed -> HOLD),
       R12 (conflicting readings of an amount: settled -> WARN, unsettled -> HOLD).
"""
from __future__ import annotations

import datetime as dt

from ..invoice import FieldValue, Invoice, InvoiceLine
from ..models import Finding, Queue, RunContext, Severity
from ..normalize import (close, compact, first_line, money, norm_currency, norm_invoice_no,
                         normalise_rate, parse_date, split_sku)
from ..pdf import ocr
from ..pdf.pagetext import Match, PageText, Segment

STAGE = "S4"

# field -> (critical, kind). critical: True | "if_present" | False
TEXT_SPEC: dict[str, tuple[object, str]] = {
    "vendor_name": (True, "name"),
    "bill_to_name": (True, "name"),
    "invoice_number": (True, "id"),
    "invoice_date": (True, "date"),
    "po_reference": ("if_present", "id"),
    "delivery_reference": ("if_present", "id"),
    "bank_account": ("if_present", "hard_id"),
    "vendor_tax_id": (False, "hard_id"),
    "bank_routing": (False, "hard_id"),
    "due_date": (False, "date"),
    "delivery_date": (False, "date"),
    "service_period": (False, "text"),
    "vendor_address": (False, "text"),
    "bank_name": (False, "text"),
    "notes_text": (False, "text"),
    "currency": (False, "currency"),
}
LABEL = {"vendor_name": "Vendor name", "bill_to_name": "Bill-to", "invoice_number": "Invoice number",
         "invoice_date": "Invoice date", "po_reference": "PO reference",
         "delivery_reference": "Delivery reference", "bank_account": "Bank account",
         "subtotal": "Subtotal", "tax_amount": "Tax", "shipping": "Shipping", "total": "Total"}


# ----------------------------------------------------------------------------- page text
def build_page_text(ctx: RunContext) -> tuple[PageText, dict]:
    cfg = ctx.settings.rules.get("grounding", {})
    segs: list[Segment] = []
    for p in ctx.pages:
        for s in ctx.spans:
            if s.page != p.number or not s.text.strip():
                continue
            if p.kind == "native" and s.visible:
                segs.append(Segment(p.number, s.text, s.bbox, "text layer"))
            elif s.ocr_layer:
                segs.append(Segment(p.number, s.text, s.bbox, "pdf ocr layer"))
    scanned = [p.number for p in ctx.pages if p.kind == "scanned"]
    ocr_segs, info = ocr.ocr_pages(ctx.doc, scanned, ctx.sha256, ctx.settings.ocr_cache_dir,
                                   cfg.get("ocr_dpi", 200), cfg.get("ocr_det_max_side"))
    segs.extend(ocr_segs)
    # reading order: page, then line (rounded vertical centre), then left to right
    segs.sort(key=lambda s: (s.page, round((s.bbox[1] + s.bbox[3]) / 2 / 4), s.bbox[0]))
    return PageText(segs), info


# ----------------------------------------------------------------------------- text fields
def _plain(s: str | None) -> str:
    """Letters/digits, case folded, WITHOUT look-alike mapping (so 'а' != 'a')."""
    return "".join(c.casefold() for c in (s or "") if c.isalnum())


def _ground(pt: PageText, candidates: list[str | None], fuzzy: bool, fuzzy_min: float) -> Match | None:
    for c in candidates:
        m = pt.find(c)
        if m:
            return m
    if fuzzy:
        for c in candidates:
            m = pt.find_fuzzy(c, fuzzy_min)
            if m and m.source == "ocr":
                return m
    return None


def _date_candidates(d: dt.date) -> list[str]:
    return [d.isoformat(), d.strftime("%B %d, %Y"), f"{d.strftime('%B')} {d.day}, {d.year}",
            f"{d.day} {d.strftime('%B')} {d.year}", d.strftime("%m/%d/%Y"),
            d.strftime("%d-%b-%Y").upper(), d.strftime("%b %d, %Y")]


def text_field(name: str, raw, pt: PageText, day_first: bool, fuzzy_min: float) -> FieldValue:
    crit, kind = TEXT_SPEC[name]
    fv = FieldValue(name, model_value=raw.value, source_text=raw.source_text,
                    confidence=raw.confidence)
    value = raw.value.strip() if isinstance(raw.value, str) else raw.value
    if kind == "name":
        value = first_line(value)
        if value != raw.value:
            fv.notes.append("kept the first line only (the extractor included address lines)")
    fv.critical = crit is True or (crit == "if_present" and value is not None)
    if value is None:
        return fv

    if kind == "currency":
        fv.value = norm_currency(value)
        if fv.value and fv.value != value:
            fv.notes.append(f"'{value}' read as {fv.value}")
        return fv

    if kind == "date":
        model_date, _ = parse_date(value, day_first)
        cands = [raw.source_text, value] + (_date_candidates(model_date) if model_date else [])
        m = _ground(pt, cands, fuzzy=False, fuzzy_min=fuzzy_min)
        page_date, ambiguous = parse_date(m.text if m else raw.source_text, day_first)
        chosen = page_date or model_date
        fv.value = chosen.isoformat() if chosen else None
        if m:
            fv.grounded, fv.where, fv.page_text = True, m.where(), m.text
        if page_date and model_date and page_date != model_date:
            fv.notes.append(f"extractor said {model_date}, the printed '{m.text if m else raw.source_text}' "
                            f"is {page_date}; the printed date is used")
        if ambiguous:
            fv.notes.append(f"'{m.text if m else raw.source_text}' could be read day-first or month-first; "
                            f"read as {'DD/MM' if day_first else 'MM/DD'} (vendor locale)")
        return fv

    # The model's quoted text only helps if it contains the value ("EIN 84-1234567"); a quote of
    # something else must not ground a value that is not printed.
    cands = [value] + ([raw.source_text] if raw.source_text and compact(value) in compact(raw.source_text) else [])
    m = _ground(pt, cands, fuzzy=kind in ("name", "text"), fuzzy_min=fuzzy_min)
    if m and m.exact and compact(m.text) != compact(value) and compact(value) not in compact(m.text):
        m = None
    fv.value = value
    if raw.source_text and compact(value) not in compact(raw.source_text) and compact(raw.source_text) not in compact(value):
        fv.notes.append(f"extractor returned '{value}' but quoted '{raw.source_text}'")
    if m:
        fv.grounded, fv.where, fv.page_text = True, m.where(), m.text
        # Same letters apart from spacing / punctuation / case (OCR drops spaces): keep the
        # model's tidy string. Different characters that only LOOK the same (a Cyrillic 'а'):
        # the page's characters win, so S6 sees what is really printed.
        if m.exact and compact(m.text) == compact(value) and _plain(m.text) != _plain(value):
            fv.value = m.text.strip(" .,:;")
            fv.notes.append(f"extractor returned '{value}', the page prints '{m.text}' "
                            "(different characters that look alike); the page's characters are used")
    if name == "invoice_number":
        fv.extra["normalised"] = norm_invoice_no(fv.value)
    return fv


# ----------------------------------------------------------------------------- amounts
def amount_field(name: str, raw, pt: PageText, arithmetic: float | None,
                 critical: bool) -> tuple[FieldValue, Finding | None]:
    fv = FieldValue(name, model_value=raw.value, source_text=raw.source_text,
                    confidence=raw.confidence, critical=critical and raw.value is not None)
    model_v = raw.value
    if model_v is None:
        return fv, None
    page_v, m = pt.number_reading(model_v, raw.source_text)
    page_src = m.source if m else ("ocr" if any(s.source == "ocr" for s in pt.segments) else "text layer")
    fv.readings = {"model": model_v, "page": page_v, "arithmetic": arithmetic, "page_source": page_src}

    if close(page_v, model_v):
        fv.value, fv.grounded, fv.where, fv.page_text = model_v, True, m.where(), m.text
        fv.confirmed_by.append(page_src)
        if close(arithmetic, model_v, 0.011):
            fv.confirmed_by.append("arithmetic")
        return fv, None

    if page_v is None and (arithmetic is None or close(arithmetic, model_v, 0.011)):
        fv.value = model_v                                   # not on the page: R11 decides
        if arithmetic is not None:
            fv.confirmed_by.append("arithmetic")
        return fv, None

    votes: dict[float, list[str]] = {}
    for src, v in (("model", model_v), (page_src, page_v), ("arithmetic", arithmetic)):
        if v is not None:
            votes.setdefault(round(v, 2), []).append(src)
    winners = [(v, srcs) for v, srcs in votes.items() if len(srcs) >= 2]
    label = LABEL.get(name, name)
    readings_txt = (f"the AI read {money(model_v)}, the page ({page_src}) shows {money(page_v)}, "
                    f"the invoice's own arithmetic gives {money(arithmetic)}")
    if winners:
        value, srcs = winners[0]
        fv.value = value
        fv.confirmed_by = [s for s in srcs if s != "model"]
        if page_v is not None and close(page_v, value):
            fv.grounded, fv.where, fv.page_text = True, m.where(), m.text
        fv.notes.append(f"settled at {money(value)} by {' + '.join(srcs)}")
        return fv, Finding(
            "R12", Severity.WARN, STAGE,
            f"{label}: {readings_txt}. Two independent readings agree on {money(value)}, so that "
            "value is used.",
            {"field": name, "readings": fv.readings, "accepted": value, "agreeing": srcs})
    fv.value = model_v
    return fv, Finding(
        "R12", Severity.HOLD, STAGE,
        f"{label}: {readings_txt}. No two readings agree, so the amount cannot be trusted. "
        "Check it against the PDF by eye.",
        {"field": name, "readings": fv.readings}, Queue.AP_REVIEW)


# ----------------------------------------------------------------------------- lines
def build_lines(ex, pt: PageText) -> list[InvoiceLine]:
    lines = []
    for i, li in enumerate(ex.line_items, start=1):
        desc, sku_in_desc = split_sku(li.description)
        sku = li.sku.strip() if li.sku else None
        notes = []
        if sku_in_desc and not sku:
            sku = sku_in_desc
            notes.append(f"SKU {sku} taken from the description")
        elif sku_in_desc and sku and compact(sku_in_desc) != compact(sku):
            desc = li.description                       # parenthesis was not this SKU: keep it
        amount = li.amount
        if amount is None and li.quantity is not None and li.unit_price is not None:
            amount = round(li.quantity * li.unit_price, 2)
            notes.append("amount not printed; computed as quantity x unit price")
        line = InvoiceLine(i, sku, desc, li.quantity, li.unit_price, amount, li.confidence, notes=notes)
        m = pt.has_number(li.amount) if li.amount is not None else None
        if m:
            line.grounded, line.where = True, m.where()
        lines.append(line)
    return lines


# ----------------------------------------------------------------------------- stage
def run(ctx: RunContext) -> tuple[list[Finding], dict]:
    ex = ctx.extraction
    rules = ctx.settings.rules
    gcfg = rules.get("grounding", {})
    min_conf = gcfg.get("min_confidence", 0.8)
    fuzzy_min = gcfg.get("ocr_fuzzy_min", 90)
    day_first = rules.get("company", {}).get("vendor_locale_day_first", False)

    pt, ocr_info = build_page_text(ctx)
    findings: list[Finding] = []
    fields = {name: text_field(name, getattr(ex, name), pt, day_first, fuzzy_min) for name in TEXT_SPEC}

    cur = fields["currency"]
    if cur.value is None:
        printed_dollar = any("$" in s.text for s in pt.segments)
        cur.value = rules.get("company", {}).get("currency", "USD")
        cur.notes.append("currency not stated; " + ("'$' printed with a US vendor address, " if printed_dollar
                         else "") + f"assumed {cur.value} (assumption A1)")

    lines = build_lines(ex, pt)
    line_sum = round(sum(ln.amount for ln in lines), 2) if lines and all(
        ln.amount is not None for ln in lines) else None

    rate = normalise_rate(ex.tax_rate.value)
    sub, f1 = amount_field("subtotal", ex.subtotal, pt, line_sum, critical=True)
    tax_arith = round(sub.value * rate, 2) if (sub.value is not None and rate is not None) else None
    tax, f2 = amount_field("tax_amount", ex.tax_amount, pt, tax_arith,
                           critical=bool(ex.tax_amount.value))
    ship, f3 = amount_field("shipping", ex.shipping, pt, None, critical=bool(ex.shipping.value))
    base = sub.value if sub.value is not None else line_sum
    total_arith = round(base + (tax.value or 0) + (ship.value or 0), 2) if base is not None else None
    total, f4 = amount_field("total", ex.total, pt, total_arith, critical=True)
    findings += [f for f in (f1, f2, f3, f4) if f]
    fields.update({"subtotal": sub, "tax_amount": tax, "shipping": ship, "total": total})
    fields["tax_rate"] = FieldValue("tax_rate", value=rate, model_value=ex.tax_rate.value,
                                    source_text=ex.tax_rate.source_text, confidence=ex.tax_rate.confidence)

    inv = Invoice(fields, lines)
    ctx.invoice = inv

    # R11: critical fields that are not on the page, or low confidence with nothing confirming them
    r12_fields = {f.evidence.get("field") for f in findings if f.rule == "R12" and f.severity == Severity.HOLD}
    problems = []
    for name, fv in fields.items():
        if not fv.critical or fv.value is None or name in r12_fields:
            continue
        if not fv.grounded:
            problems.append({"field": name, "value": fv.value, "why": "not found in the visible text of the page"})
        elif fv.confidence < min_conf and len(fv.confirmed_by) < 2:
            problems.append({"field": name, "value": fv.value,
                             "why": f"extractor confidence {fv.confidence:.2f} is below {min_conf:.2f} "
                                    "and nothing independent confirms it"})
    for ln in lines:
        if ln.amount is not None and not ln.grounded:
            problems.append({"field": f"line {ln.index} amount", "value": ln.amount,
                             "why": "not found in the visible text of the page"})
    if problems:
        no_ocr = ctx.is_scanned and not ocr_info.get("used")
        names = ", ".join(f"{LABEL.get(p['field'], p['field'])} ({p['value']})" for p in problems[:6])
        findings.append(Finding(
            "R11", Severity.HOLD, STAGE,
            f"Could not verify {len(problems)} critical value(s) on the page: {names}. "
            + ("OCR is not available, so a scanned page cannot be checked. " if no_ocr else "")
            + "A person must check them against the PDF before anything is paid.",
            {"fields": problems, "ocr": ocr_info}, Queue.AP_REVIEW))

    crit = [fv for fv in fields.values() if fv.critical and fv.value is not None]
    notes = [f"{LABEL.get(fv.name, fv.name)}: {n}" for fv in fields.values() for n in fv.notes]
    notes += [f"Line {ln.index}: {n}" for ln in lines for n in ln.notes]
    summary = {
        "text_source": "ocr" if ctx.is_scanned else ("mixed" if ocr_info.get("used") else "text layer"),
        "ocr": ocr_info,
        "critical_grounded": f"{sum(f.grounded for f in crit)}/{len(crit)}",
        "lines_grounded": f"{sum(ln.grounded for ln in lines)}/{len(lines)}",
        "normalisations": notes,
        "values": {k: fields[k].value for k in ("vendor_name", "invoice_number", "invoice_date",
                                                "po_reference", "currency", "subtotal", "tax_amount",
                                                "total")},
    }
    return findings, summary
