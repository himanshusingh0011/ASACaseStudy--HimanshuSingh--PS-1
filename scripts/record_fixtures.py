"""Freeze real live extractions as replay fixtures.

    .venv\\Scripts\\python scripts\\record_fixtures.py

Copies every entry in data/runtime/extraction_cache/ (git-ignored, written by live runs)
to tests/fixtures/extraction/recorded/ (committed). Recorded answers take priority over
the simulated ones, so offline runs and tests replay what a real model actually said.

Exception: a file whose simulated fixture carries a deliberate misread (EC7) is not
recorded, or the real (correct) reading would replace the error the test exists for.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.config import REPLAY_RECORDED_DIR, REPLAY_SIMULATED_DIR, get_settings  # noqa: E402


def main() -> int:
    cache = get_settings().cache_dir
    names = {}
    for pdf in (ROOT / "data" / "invoices").rglob("*.pdf"):
        names[hashlib.sha256(pdf.read_bytes()).hexdigest()] = pdf.name
    REPLAY_RECORDED_DIR.mkdir(parents=True, exist_ok=True)
    count = 0
    for entry in sorted(cache.glob("*.json")):
        sim = REPLAY_SIMULATED_DIR / entry.name
        if sim.exists() and json.loads(sim.read_text(encoding="utf-8")).get("simulated_errors"):
            print(f"  {names.get(entry.stem, entry.stem):<48} skipped (keeps its simulated misread)")
            continue
        record = json.loads(entry.read_text(encoding="utf-8"))
        record = {"source": "recorded", "provider": record.get("provider"), "model": record.get("model"),
                  "recorded_at": record.get("created_at"), "file": names.get(entry.stem),
                  "extraction": record["extraction"]}
        (REPLAY_RECORDED_DIR / entry.name).write_text(
            json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"  {record['file'] or '(unknown file)':<48} {record['provider']}/{record['model']}")
        count += 1
    print(f"Recorded {count} live extraction(s) to {REPLAY_RECORDED_DIR.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
