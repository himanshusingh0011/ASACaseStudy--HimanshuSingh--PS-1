"""Background runs and their live event streams.

POST returns a run id at once; the pipeline runs in a worker thread and every event it emits is
appended to that run's list. Any number of viewers can follow a run (Server-Sent Events): each
replays the events so far, then waits for new ones, so opening the page late misses nothing.
"""
from __future__ import annotations

import threading
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from ..models import now_iso
from ..pipeline.runner import Pipeline, new_run_id


@dataclass
class RunState:
    run_id: str
    filename: str
    source: str                      # "upload" | "sample"
    created_at: str = field(default_factory=now_iso)
    events: list[dict] = field(default_factory=list)
    done: bool = False
    error: str | None = None
    result: dict | None = None

    def push(self, event: dict) -> None:
        self.events.append(event)
        if event.get("type") == "run_finished":
            self.result = event["result"]


class RunManager:
    def __init__(self, pipeline: Pipeline, uploads_dir: Path, workers: int = 2, keep: int = 300):
        self.pipeline = pipeline
        self.uploads_dir = uploads_dir
        self.uploads_dir.mkdir(parents=True, exist_ok=True)
        self._pool = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="run")
        self._runs: OrderedDict[str, RunState] = OrderedDict()
        self._lock = threading.Lock()
        self._keep = keep

    def start(self, data: bytes, filename: str, source: str = "upload", mode: str | None = None) -> RunState:
        run_id = new_run_id()
        (self.uploads_dir / f"{run_id}.pdf").write_bytes(data)
        state = RunState(run_id, filename, source)
        with self._lock:
            self._runs[run_id] = state
            while len(self._runs) > self._keep:
                self._runs.popitem(last=False)
        self._pool.submit(self._work, state, data, mode)
        return state

    def _work(self, state: RunState, data: bytes, mode: str | None = None) -> None:
        try:
            self.pipeline.run_bytes(data, state.filename, on_event=state.push, run_id=state.run_id, mode=mode)
        except Exception as exc:  # the runner already turns stage errors into holds; this is a last resort
            state.error = f"{type(exc).__name__}: {exc}"
            state.push({"type": "run_failed", "run_id": state.run_id, "error": state.error})
        finally:
            state.done = True

    def get(self, run_id: str) -> RunState | None:
        with self._lock:
            return self._runs.get(run_id)

    def file_path(self, run_id: str) -> Path | None:
        p = self.uploads_dir / f"{run_id}.pdf"
        return p if p.exists() else None

    def shutdown(self) -> None:
        self._pool.shutdown(wait=False, cancel_futures=True)
