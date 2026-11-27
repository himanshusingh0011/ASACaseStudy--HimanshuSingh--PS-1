"""Reference data: the 'procurement system' the invoice is checked against.

Loaded from data/reference/ (generated from data/scenarios.yaml). The ledger is held
in memory for now; the SQLite store replaces it when the API is added.
"""
from __future__ import annotations

import csv
import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path

from .config import REFERENCE_DIR, ROOT


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@dataclass
class ReferenceData:
    vendors: dict[str, dict] = field(default_factory=dict)
    purchase_orders: dict[str, dict] = field(default_factory=dict)
    ledger: list[dict] = field(default_factory=list)

    def ledger_by_sha256(self, digest: str) -> dict | None:
        return next((e for e in self.ledger if e.get("file_sha256") == digest), None)

    def add_ledger_entry(self, entry: dict) -> None:
        self.ledger.append(entry)


def load_reference(ref_dir: Path = REFERENCE_DIR) -> ReferenceData:
    ref = ReferenceData()

    with (ref_dir / "vendor_master.csv").open(encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            row["aliases"] = [a for a in row["aliases"].split("|") if a]
            row["payment_terms_days"] = int(row["payment_terms_days"])
            ref.vendors[row["vendor_id"]] = row

    with (ref_dir / "purchase_orders.csv").open(encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            row["tax_rate"] = float(row["tax_rate"])
            row["po_value"] = float(row["po_value"])
            row["lines"] = []
            ref.purchase_orders[row["po_number"]] = row

    with (ref_dir / "po_lines.csv").open(encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            row["line_no"] = int(row["line_no"])
            row["qty"] = int(row["qty"])
            row["unit_price"] = float(row["unit_price"])
            row["line_value"] = float(row["line_value"])
            ref.purchase_orders[row["po_number"]]["lines"].append(row)

    ledger = json.loads((ref_dir / "invoice_ledger_seed.json").read_text(encoding="utf-8"))
    for entry in ledger:
        src = ROOT / entry["source_file"]
        entry["file_sha256"] = sha256_bytes(src.read_bytes()) if src.exists() else None
        ref.ledger.append(entry)
    return ref
