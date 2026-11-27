"""Where extraction results come from when no live call is made.

ExtractionCache   data/runtime/extraction_cache/<sha256>.json
                  every successful live result; the same file never calls an AI twice.
ReplayStore       tests/fixtures/extraction/recorded/<sha256>.json  real provider responses, frozen
                  tests/fixtures/extraction/simulated/<sha256>.json built from the test-data spec
                  (what is printed), clearly labelled as simulated, never presented as a model's output.
"""
from __future__ import annotations

import json
from pathlib import Path


class ExtractionCache:
    def __init__(self, directory: Path):
        self.directory = directory

    def get(self, sha256: str) -> dict | None:
        path = self.directory / f"{sha256}.json"
        if not path.exists():
            return None
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None   # a corrupt cache entry is simply a miss

    def put(self, sha256: str, record: dict) -> None:
        self.directory.mkdir(parents=True, exist_ok=True)
        tmp = self.directory / f"{sha256}.json.tmp"
        tmp.write_text(json.dumps(record, indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self.directory / f"{sha256}.json")


class ReplayStore:
    def __init__(self, recorded_dir: Path, simulated_dir: Path):
        self.sources = [("replay:recorded", recorded_dir), ("replay:simulated", simulated_dir)]

    def get(self, sha256: str) -> tuple[str, dict] | None:
        for label, directory in self.sources:
            path = directory / f"{sha256}.json"
            if path.exists():
                return label, json.loads(path.read_text(encoding="utf-8"))
        return None
