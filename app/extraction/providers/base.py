"""Provider interface. A provider turns page images + visible text into raw JSON.

Providers never see hidden text (removed in S2) and never decide anything.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Protocol


@dataclass
class ExtractionRequest:
    system_prompt: str
    user_prompt: str
    images_jpeg: list[bytes] = field(default_factory=list)
    scanned: bool = False


class ProviderError(Exception):
    """Any failure: the chain moves on to the next provider."""


class RateLimited(ProviderError):
    """HTTP 429 / quota exhausted."""


class Overloaded(ProviderError):
    """HTTP 503 / timeout: the model is busy right now; another model may not be."""


class Provider(Protocol):
    name: str

    def available(self) -> bool: ...

    def models_for(self, request: ExtractionRequest) -> list[str]:
        """Models to try, in order. The chain moves to the next one on any failure."""
        ...

    def extract(self, request: ExtractionRequest, model: str) -> dict: ...


def parse_json_text(text: str) -> dict:
    """Parse a model's JSON reply, tolerating ```json fences."""
    t = text.strip()
    m = re.match(r"^```(?:json)?\s*(.*?)\s*```$", t, re.DOTALL)
    if m:
        t = m.group(1)
    try:
        data = json.loads(t)
    except json.JSONDecodeError as exc:
        raise ProviderError(f"reply is not valid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise ProviderError("reply is not a JSON object")
    return data
