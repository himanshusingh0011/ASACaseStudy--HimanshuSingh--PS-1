"""The one contract every extraction provider must meet.

Each field carries its value, the model's confidence, and the exact text it read
(`source_text`). S4 uses `source_text` to find the value on the page (grounding) and
to re-parse numbers and dates itself instead of trusting the model's normalisation.
"""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, field_validator


class _Base(BaseModel):
    model_config = ConfigDict(extra="ignore")


def to_number(v):
    """Models sometimes return "1,234.50" or "$1,234.50" as a string."""
    if v is None or isinstance(v, (int, float)):
        return v
    s = str(v).strip().replace("$", "").replace(",", "").replace("USD", "").strip()
    if not s:
        return None
    if s.startswith("(") and s.endswith(")"):
        s = "-" + s[1:-1]
    try:
        return float(s)
    except ValueError:
        return None


class TextField(_Base):
    value: str | None = None
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    source_text: str | None = None

    @field_validator("value", "source_text", mode="before")
    @classmethod
    def _blank_to_none(cls, v):
        if isinstance(v, str) and not v.strip():
            return None
        return v


class NumberField(_Base):
    value: float | None = None
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    source_text: str | None = None

    @field_validator("value", mode="before")
    @classmethod
    def _parse_number(cls, v):
        return to_number(v)


class LineItem(_Base):
    sku: str | None = None
    description: str | None = None
    quantity: float | None = None
    unit_price: float | None = None
    amount: float | None = None
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    source_text: str | None = None

    @field_validator("quantity", "unit_price", "amount", mode="before")
    @classmethod
    def _num(cls, v):
        return to_number(v)


class ExtractedInvoice(_Base):
    vendor_name: TextField = TextField()
    vendor_address: TextField = TextField()
    vendor_tax_id: TextField = TextField()
    bill_to_name: TextField = TextField()
    invoice_number: TextField = TextField()
    invoice_date: TextField = TextField()        # value as ISO YYYY-MM-DD when possible
    due_date: TextField = TextField()
    po_reference: TextField = TextField()
    delivery_reference: TextField = TextField()
    delivery_date: TextField = TextField()
    service_period: TextField = TextField()
    currency: TextField = TextField()
    line_items: list[LineItem] = []
    subtotal: NumberField = NumberField()
    tax_amount: NumberField = NumberField()
    tax_rate: NumberField = NumberField()        # as a fraction, e.g. 0.08
    shipping: NumberField = NumberField()
    total: NumberField = NumberField()
    bank_name: TextField = TextField()
    bank_account: TextField = TextField()
    bank_routing: TextField = TextField()
    notes_text: TextField = TextField()


TEXT_FIELDS = ["vendor_name", "vendor_address", "vendor_tax_id", "bill_to_name", "invoice_number",
               "invoice_date", "due_date", "po_reference", "delivery_reference", "delivery_date",
               "service_period", "currency", "bank_name", "bank_account", "bank_routing", "notes_text"]
NUMBER_FIELDS = ["subtotal", "tax_amount", "tax_rate", "shipping", "total"]


def _field_schema(kind: str) -> dict:
    return {
        "type": "object",
        "properties": {
            "value": {"type": kind, "nullable": True},
            "confidence": {"type": "number"},
            "source_text": {"type": "string", "nullable": True},
        },
        "required": ["value", "confidence", "source_text"],
    }


def response_schema() -> dict:
    """JSON schema in the OpenAPI subset that Gemini's responseSchema accepts.
    Groq receives the same schema inside the prompt (JSON mode)."""
    props: dict = {name: _field_schema("string") for name in TEXT_FIELDS}
    props.update({name: _field_schema("number") for name in NUMBER_FIELDS})
    props["line_items"] = {
        "type": "array",
        "items": {
            "type": "object",
            "properties": {
                "sku": {"type": "string", "nullable": True},
                "description": {"type": "string", "nullable": True},
                "quantity": {"type": "number", "nullable": True},
                "unit_price": {"type": "number", "nullable": True},
                "amount": {"type": "number", "nullable": True},
                "confidence": {"type": "number"},
                "source_text": {"type": "string", "nullable": True},
            },
            "required": ["description", "quantity", "unit_price", "amount", "confidence"],
        },
    }
    order = TEXT_FIELDS[:12] + ["line_items"] + NUMBER_FIELDS + TEXT_FIELDS[12:]
    return {"type": "object", "properties": props, "required": order, "propertyOrdering": order}
