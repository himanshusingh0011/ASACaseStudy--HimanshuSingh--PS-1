"""SQLite store: the invoice ledger (history every check reads) and the full record of every run.

One file, stdlib only, nothing to install (data/runtime/invoices.db, git-ignored). On first use
it is seeded with the history in data/reference/invoice_ledger_seed.json; `reset()` puts it back
to that state for a fresh demo.
"""
from __future__ import annotations

import json
import sqlite3
import threading
from pathlib import Path

from .models import now_iso

SCHEMA = """
CREATE TABLE IF NOT EXISTS ledger (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT, vendor_id TEXT, invoice_no TEXT, po_number TEXT, decision TEXT,
    file_sha256 TEXT, entry TEXT NOT NULL, created_at TEXT
);
CREATE TABLE IF NOT EXISTS runs (
    run_id TEXT PRIMARY KEY, filename TEXT, sha256 TEXT, started_at TEXT, finished_at TEXT,
    decision TEXT, invoice_no TEXT, vendor_id TEXT, total REAL, approved REAL, held REAL,
    owner_queue TEXT, rules_version TEXT, result TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
"""


class Database:
    def __init__(self, path: Path | str, seed: list[dict] | None = None):
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self.conn = sqlite3.connect(self.path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        with self._lock, self.conn:
            self.conn.executescript(SCHEMA)
        if seed is not None and not self._get_meta("seeded"):
            self.reset(seed)

    # ------------------------------------------------------------------ meta
    def _get_meta(self, key: str) -> str | None:
        row = self.conn.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        return row["value"] if row else None

    def reset(self, seed: list[dict]) -> None:
        with self._lock, self.conn:
            self.conn.execute("DELETE FROM ledger")
            self.conn.execute("DELETE FROM runs")
            for e in seed:
                self._insert(dict(e, seed=True))
            self.conn.execute("INSERT OR REPLACE INTO meta VALUES ('seeded', ?)", (now_iso(),))

    # ------------------------------------------------------------------ ledger
    def _insert(self, e: dict) -> None:
        self.conn.execute(
            "INSERT INTO ledger (run_id, vendor_id, invoice_no, po_number, decision, file_sha256, entry, created_at)"
            " VALUES (?,?,?,?,?,?,?,?)",
            (e.get("run_id"), e.get("vendor_id"), e.get("invoice_no"), e.get("po_number"), e.get("decision"),
             e.get("file_sha256"), json.dumps(e, default=str), now_iso()))

    def ledger(self) -> list[dict]:
        with self._lock:
            rows = self.conn.execute("SELECT entry FROM ledger ORDER BY id").fetchall()
        return [json.loads(r["entry"]) for r in rows]

    def add_entry(self, entry: dict) -> None:
        with self._lock, self.conn:
            self._insert(entry)

    def update_entry(self, vendor_id: str, invoice_no: str, changes: dict) -> bool:
        with self._lock, self.conn:
            row = self.conn.execute("SELECT id, entry FROM ledger WHERE vendor_id=? AND invoice_no=? "
                                    "ORDER BY id DESC LIMIT 1", (vendor_id, invoice_no)).fetchone()
            if not row:
                return False
            entry = dict(json.loads(row["entry"]), **changes)
            self.conn.execute("UPDATE ledger SET entry=?, decision=? WHERE id=?",
                              (json.dumps(entry, default=str), entry.get("decision"), row["id"]))
            return True

    # ------------------------------------------------------------------ runs
    def save_run(self, result: dict) -> None:
        d = result.get("decision") or {}
        inv = ((result.get("invoice") or {}).get("fields") or {})
        with self._lock, self.conn:
            self.conn.execute(
                "INSERT OR REPLACE INTO runs VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (result["run_id"], result["filename"], result.get("sha256"), result.get("started_at"),
                 result.get("finished_at"), d.get("decision"), (inv.get("invoice_number") or {}).get("value"),
                 d.get("vendor_id"), d.get("invoice_total"), d.get("approved_amount"), d.get("held_amount"),
                 d.get("owner_queue"), result.get("rules_version"), json.dumps(result, default=str)))

    def runs(self, limit: int = 200) -> list[dict]:
        with self._lock:
            rows = self.conn.execute("SELECT run_id, filename, sha256, started_at, finished_at, decision, "
                                     "invoice_no, vendor_id, total, approved, held, owner_queue, rules_version "
                                     "FROM runs ORDER BY started_at DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]

    def run(self, run_id: str) -> dict | None:
        with self._lock:
            row = self.conn.execute("SELECT result FROM runs WHERE run_id=?", (run_id,)).fetchone()
        return json.loads(row["result"]) if row else None

    def close(self) -> None:
        self.conn.close()
