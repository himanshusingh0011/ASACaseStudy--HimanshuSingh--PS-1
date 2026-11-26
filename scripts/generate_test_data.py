"""Generate all PS-1 test data from data/scenarios.yaml.

    .venv\\Scripts\\python scripts\\generate_test_data.py

Outputs (all overwritten on every run, same bytes for the same spec):
    data/reference/vendor_master.csv, purchase_orders.csv, po_lines.csv, invoice_ledger_seed.json
    data/invoices/<scenario files>.pdf
    data/invoices/history/<seeded invoices>.pdf
    tests/expected_outcomes.json      expected decisions, copied from the spec (never from the pipeline)
    tests/fixtures/ground_truth.json  what is printed on each invoice (for scoring extraction)
"""
from __future__ import annotations

import shutil
import sys
import tempfile
import zlib
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

from testgen import effects  # noqa: E402
from testgen.spec import Invoice, SpecError, load_spec  # noqa: E402
from testgen.templates import register_fonts, render_invoice  # noqa: E402
from testgen.writers import (  # noqa: E402
    write_expected_outcomes,
    write_ground_truth,
    write_ledger_seed,
    write_purchase_orders,
    write_vendor_master,
)

ROOT = Path(__file__).resolve().parent.parent
SPEC = ROOT / "data" / "scenarios.yaml"
REF_DIR = ROOT / "data" / "reference"
INV_DIR = ROOT / "data" / "invoices"
HIST_DIR = INV_DIR / "history"
TESTS_DIR = ROOT / "tests"


def _rng(seed: int, name: str) -> np.random.Generator:
    return np.random.default_rng([seed, zlib.crc32(name.encode())])


def build_pdf(inv: Invoice, out_path: Path, seed: int, workdir: Path) -> None:
    """Render the clean PDF, then apply the scenario's effects in order."""
    current = workdir / f"{out_path.stem}__clean.pdf"
    render_invoice(inv, current)

    if "tamper" in inv.effects:
        nxt = workdir / f"{out_path.stem}__tampered.pdf"
        effects.tamper(current, nxt, inv.tamper["old_text"], inv.tamper["new_text"],
                       inv.tamper.get("note"))
        current = nxt

    if "scan" in inv.effects:
        nxt = workdir / f"{out_path.stem}__scan.pdf"
        smudge = inv.smudge if "smudge" in inv.effects else None
        effects.scan(current, nxt, _rng(seed, inv.file), smudge=smudge)
        current = nxt
    elif "smudge" in inv.effects:
        raise SpecError(f"{inv.key}: 'smudge' only makes sense together with 'scan'")

    shutil.copyfile(current, out_path)


def main() -> int:
    try:
        spec = load_spec(SPEC)
    except SpecError as exc:
        print(f"SPEC ERROR: {exc}")
        return 1

    register_fonts(ROOT / "assets" / "fonts")
    seed = int(spec.meta["seed"])

    for d in (REF_DIR, INV_DIR):
        if d.exists():
            shutil.rmtree(d)
    REF_DIR.mkdir(parents=True)
    HIST_DIR.mkdir(parents=True)
    (TESTS_DIR / "fixtures").mkdir(parents=True, exist_ok=True)

    write_vendor_master(spec, REF_DIR / "vendor_master.csv")
    write_purchase_orders(spec, REF_DIR / "purchase_orders.csv", REF_DIR / "po_lines.csv")
    write_ledger_seed(spec, REF_DIR / "invoice_ledger_seed.json", "data/invoices/history")

    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        for inv in spec.history:
            build_pdf(inv, HIST_DIR / inv.file, seed, work)
        for inv in spec.invoices:
            build_pdf(inv, INV_DIR / inv.file, seed, work)
            tags = ",".join(inv.effects) or "native"
            print(f"  {inv.key:<5} {inv.file:<48} {tags:<14} total {inv.total:>10,.2f}  "
                  f"-> {inv.expected['decision']}")

    write_expected_outcomes(spec, TESTS_DIR / "expected_outcomes.json", "data/invoices")
    write_ground_truth(spec, TESTS_DIR / "fixtures" / "ground_truth.json")

    print(f"\n{len(spec.invoices)} scenario invoices, {len(spec.history)} history invoices, "
          f"{len(spec.vendors)} vendors, {len(spec.purchase_orders)} POs written.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
