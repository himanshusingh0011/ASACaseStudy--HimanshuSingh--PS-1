"""Try every source of an extraction in a fixed order and record what happened.

auto   : cache -> live providers -> recorded replay -> simulated replay
live   : cache -> live providers
replay : recorded replay -> simulated replay      (no network; used by tests)

A response only counts if it validates against ExtractedInvoice. An invalid reply is a
failure like a timeout, and the chain moves on.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field

from pydantic import ValidationError

from ..models import now_iso
from .providers.base import ExtractionRequest, Overloaded, Provider, ProviderError, RateLimited
from .schema import ExtractedInvoice
from .store import ExtractionCache, ReplayStore


@dataclass
class ChainResult:
    extraction: ExtractedInvoice | None
    source: str | None                  # cache | gemini | groq | replay:recorded | replay:simulated
    model: str | None
    attempts: list[dict] = field(default_factory=list)


class ExtractionChain:
    def __init__(self, providers: list[Provider], cache: ExtractionCache, replay: ReplayStore,
                 mode: str = "auto"):
        if mode not in {"auto", "live", "replay"}:
            raise ValueError(f"unknown extraction mode {mode!r}")
        self.providers = providers
        self.cache = cache
        self.replay = replay
        self.mode = mode

    def run(self, sha256: str, request: ExtractionRequest) -> ChainResult:
        attempts: list[dict] = []

        if self.mode in {"auto", "live"}:
            cached = self.cache.get(sha256)
            if cached:
                inv = self._validate(cached.get("extraction"), attempts, "cache")
                if inv:
                    return ChainResult(inv, "cache", cached.get("model"), attempts)

            for provider in self.providers:
                if not provider.available():
                    attempts.append({"source": provider.name, "ok": False, "error": "not configured"})
                    continue
                for model in provider.models_for(request):
                    t0 = time.perf_counter()
                    try:
                        raw = provider.extract(request, model)
                    except RateLimited as exc:
                        attempts.append(self._attempt(provider.name, model, t0, False, str(exc), "rate_limited"))
                        continue
                    except Overloaded as exc:
                        attempts.append(self._attempt(provider.name, model, t0, False, str(exc), "overloaded"))
                        continue
                    except ProviderError as exc:
                        attempts.append(self._attempt(provider.name, model, t0, False, str(exc)))
                        continue
                    inv = self._validate(raw, attempts, provider.name, model, t0)
                    if inv:
                        self.cache.put(sha256, {"provider": provider.name, "model": model,
                                                "created_at": now_iso(), "extraction": raw})
                        return ChainResult(inv, provider.name, model, attempts)

        if self.mode in {"auto", "replay"}:
            hit = self.replay.get(sha256)
            if hit:
                label, record = hit
                inv = self._validate(record.get("extraction"), attempts, label)
                if inv:
                    return ChainResult(inv, label, record.get("model"), attempts)
            else:
                attempts.append({"source": "replay", "ok": False, "error": "no recorded response for this file"})

        return ChainResult(None, None, None, attempts)

    @staticmethod
    def _attempt(source: str, model: str | None, t0: float, ok: bool, error: str | None = None,
                 kind: str | None = None) -> dict:
        a = {"source": source, "model": model, "ok": ok,
             "ms": int((time.perf_counter() - t0) * 1000)}
        if error:
            a["error"] = error[:300]
        if kind:
            a["kind"] = kind
        return a

    def _validate(self, raw, attempts: list[dict], source: str, model: str | None = None,
                  t0: float | None = None) -> ExtractedInvoice | None:
        t0 = t0 if t0 is not None else time.perf_counter()
        if not isinstance(raw, dict):
            attempts.append(self._attempt(source, model, t0, False, "no extraction in record"))
            return None
        try:
            inv = ExtractedInvoice.model_validate(raw)
        except ValidationError as exc:
            attempts.append(self._attempt(source, model, t0, False,
                                          f"response does not match the schema: {exc.error_count()} error(s)",
                                          "invalid_schema"))
            return None
        attempts.append(self._attempt(source, model, t0, True))
        return inv
