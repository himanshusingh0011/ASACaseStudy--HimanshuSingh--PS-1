"""Load data/scenarios.yaml and resolve it into fully computed invoice records.

Everything numeric is done with Decimal and rounded half-up to cents, the way an
invoicing system would. Each invoice's computed total is checked against the
hand-calculated `check_total` from the test plan, so a typo in the spec fails loudly.
"""
from __future__ import annotations

import copy
import datetime as dt
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any

import yaml

CENT = Decimal("0.01")


def money(value: Any) -> Decimal:
    return Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)


class SpecError(ValueError):
    pass


@dataclass
class Line:
    sku: str | None
    description: str
    qty: int
    unit_price: Decimal

    @property
    def amount(self) -> Decimal:
        return money(Decimal(self.qty) * self.unit_price)


@dataclass
class Invoice:
    """One invoice exactly as it will be printed (plus generation metadata)."""

    key: str                      # scenario id (HP, EC1, ...) or seed invoice number
    file: str
    template: str
    vendor: dict                  # vendor as PRINTED (overrides applied)
    vendor_id: str                # the real vendor this invoice is about / impersonates
    buyer: dict
    invoice_no: str
    invoice_no_label: str | None
    invoice_date: dt.date
    due_date: dt.date
    po_ref: str | None
    source_po: str
    delivery_ref: str | None
    delivery_label: str | None
    delivery_date: dt.date | None
    service_period: str | None
    lines: list[Line]
    tax_rate: Decimal
    currency: str
    effects: list[str] = field(default_factory=list)
    hidden_text: str | None = None
    stamp: str | None = None
    tamper: dict | None = None
    smudge: dict | None = None
    expected: dict | None = None
    title: str = ""
    is_history: bool = False

    @property
    def subtotal(self) -> Decimal:
        return money(sum((l.amount for l in self.lines), Decimal(0)))

    @property
    def tax(self) -> Decimal:
        return money(self.subtotal * self.tax_rate)

    @property
    def total(self) -> Decimal:
        return money(self.subtotal + self.tax)


@dataclass
class Spec:
    meta: dict
    vendors: dict[str, dict]
    purchase_orders: dict[str, dict]
    ledger_seed: list[dict]
    history: list[Invoice]
    invoices: list[Invoice]


def _date(value: Any) -> dt.date | None:
    if value is None:
        return None
    if isinstance(value, dt.date):
        return value
    return dt.date.fromisoformat(str(value))


def _resolve_lines(raw_lines: list[dict], po: dict, where: str) -> list[Line]:
    by_sku = {l["sku"]: l for l in po["lines"]}
    out: list[Line] = []
    for raw in raw_lines:
        sku = raw.get("sku")
        po_line = by_sku.get(sku) if sku else None
        description = raw.get("description") or (po_line or {}).get("description")
        unit_price = raw.get("unit_price", (po_line or {}).get("unit_price"))
        if description is None or unit_price is None:
            raise SpecError(f"{where}: line {raw} needs a description and unit_price "
                            f"(not found on {po['po']})")
        out.append(Line(sku=sku, description=description, qty=int(raw["qty"]),
                        unit_price=money(unit_price)))
    return out


def _build_invoice(raw: dict, key: str, vendors: dict, pos: dict, meta: dict,
                   is_history: bool) -> Invoice:
    where = f"invoice {key}"
    vendor_id = raw["vendor"]
    if vendor_id not in vendors:
        raise SpecError(f"{where}: unknown vendor {vendor_id}")
    source_po = raw.get("source_po") or raw.get("po")
    if source_po not in pos:
        raise SpecError(f"{where}: unknown PO {source_po}")
    po = pos[source_po]

    printed_vendor = copy.deepcopy(vendors[vendor_id])
    for k, v in (raw.get("overrides") or {}).items():
        printed_vendor[k] = v

    invoice_date = _date(raw["invoice_date"])
    inv = Invoice(
        key=key,
        file=raw.get("file") or f"{raw['invoice_no']}.pdf",
        template=raw["template"],
        vendor=printed_vendor,
        vendor_id=vendor_id,
        buyer=meta["buyer"],
        invoice_no=raw["invoice_no"],
        invoice_no_label=raw.get("invoice_no_label"),
        invoice_date=invoice_date,
        due_date=invoice_date + dt.timedelta(days=int(vendors[vendor_id]["terms_days"])),
        po_ref=raw.get("po_ref", raw.get("po")),
        source_po=source_po,
        delivery_ref=raw.get("delivery_ref"),
        delivery_label=raw.get("delivery_label"),
        delivery_date=_date(raw.get("delivery_date")),
        service_period=raw.get("service_period"),
        lines=_resolve_lines(raw["lines"], po, where),
        tax_rate=Decimal(str(po["tax_rate"])),
        currency=meta["currency"],
        effects=list(raw.get("effects") or []),
        hidden_text=raw.get("hidden_text"),
        stamp=raw.get("stamp"),
        tamper=raw.get("tamper"),
        smudge=raw.get("smudge"),
        expected=raw.get("expected"),
        title=raw.get("title", ""),
        is_history=is_history,
    )

    if "check_total" in raw and money(raw["check_total"]) != inv.total:
        raise SpecError(f"{where}: computed total {inv.total} != check_total "
                        f"{money(raw['check_total'])} from the test plan")
    unknown = set(inv.effects) - {"scan", "tamper", "smudge"}
    if unknown:
        raise SpecError(f"{where}: unknown effects {unknown}")
    if "tamper" in inv.effects and not inv.tamper:
        raise SpecError(f"{where}: 'tamper' effect needs a tamper: block")
    if "smudge" in inv.effects and not inv.smudge:
        raise SpecError(f"{where}: 'smudge' effect needs a smudge: block")
    return inv


def load_spec(path: Path) -> Spec:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    meta = data["meta"]
    vendors = {v["id"]: v for v in data["vendors"]}
    pos = {p["po"]: p for p in data["purchase_orders"]}

    for p in pos.values():
        if p["vendor"] not in vendors:
            raise SpecError(f"{p['po']}: unknown vendor {p['vendor']}")

    history = [
        _build_invoice(s, s["invoice_no"], vendors, pos, meta, is_history=True)
        for s in data["ledger_seed"]
    ]
    invoices = [
        _build_invoice(i, i["id"], vendors, pos, meta, is_history=False)
        for i in data["invoices"]
    ]

    ids = [i.key for i in invoices]
    if len(ids) != len(set(ids)):
        raise SpecError("duplicate scenario ids")
    files = [i.file for i in invoices]
    if len(files) != len(set(files)):
        raise SpecError("duplicate scenario file names")

    return Spec(meta=meta, vendors=vendors, purchase_orders=pos,
                ledger_seed=data["ledger_seed"], history=history, invoices=invoices)
