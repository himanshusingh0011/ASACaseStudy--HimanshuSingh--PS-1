"""The invoice after S4: every value normalised, grounded (or not), with its evidence.

Later stages read ONLY this, never the raw model output, so nothing downstream can use a value
that was not checked against the page.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class FieldValue:
    name: str
    value: Any = None                    # normalised value used by every later rule
    model_value: Any = None              # what the extractor returned
    source_text: str | None = None       # what the extractor says it read
    page_text: str | None = None         # the page's own characters for this value
    grounded: bool = False               # found in VISIBLE text / OCR of the page
    where: dict | None = None            # page, bbox, source ("text layer" / "ocr")
    confidence: float = 0.0
    critical: bool = False
    confirmed_by: list[str] = field(default_factory=list)   # independent readings that agree
    readings: dict = field(default_factory=dict)             # amounts: model / page / arithmetic
    notes: list[str] = field(default_factory=list)
    extra: dict = field(default_factory=dict)                # e.g. normalised invoice number

    def to_dict(self) -> dict:
        return {k: getattr(self, k) for k in ("name", "value", "model_value", "source_text", "page_text",
                                              "grounded", "where", "confidence", "critical",
                                              "confirmed_by", "readings", "notes", "extra")}


@dataclass
class InvoiceLine:
    index: int                            # 1-based, as printed
    sku: str | None
    description: str | None
    qty: float | None
    unit_price: float | None
    amount: float | None
    confidence: float = 0.0
    grounded: bool = False
    where: dict | None = None
    notes: list[str] = field(default_factory=list)
    po_line: dict | None = None           # set by S7
    match: dict | None = None             # how S7 matched it (sku / description, score)

    @property
    def label(self) -> str:
        code = self.po_line["sku"] if self.po_line else self.sku
        return f"Line {self.index}" + (f" ({code})" if code else "")

    def to_dict(self) -> dict:
        return {"index": self.index, "sku": self.sku, "description": self.description, "qty": self.qty,
                "unit_price": self.unit_price, "amount": self.amount, "confidence": self.confidence,
                "grounded": self.grounded, "where": self.where, "notes": self.notes,
                "po_line": ({k: self.po_line[k] for k in ("po_number", "line_no", "sku", "description",
                                                           "qty", "unit_price")} if self.po_line else None),
                "match": self.match}


@dataclass
class Invoice:
    fields: dict[str, FieldValue]
    lines: list[InvoiceLine]

    def get(self, name: str) -> Any:
        f = self.fields.get(name)
        return f.value if f else None

    def f(self, name: str) -> FieldValue:
        return self.fields.setdefault(name, FieldValue(name))

    def to_dict(self) -> dict:
        return {"fields": {k: v.to_dict() for k, v in self.fields.items()},
                "lines": [ln.to_dict() for ln in self.lines]}
