"""Groq (free tier), OpenAI-compatible chat completions in JSON mode with an image.

Needs a vision-capable model in GROQ_MODEL; Groq's free model list changes often,
so it is configuration, not code.
"""
from __future__ import annotations

import base64

import httpx

from ..prompt import schema_instructions
from .base import ExtractionRequest, Overloaded, ProviderError, RateLimited, parse_json_text

URL = "https://api.groq.com/openai/v1/chat/completions"


class GroqProvider:
    name = "groq"

    def __init__(self, api_key: str | None, model: str | None, timeout_s: float = 60,
                 client: httpx.Client | None = None):
        self.api_key = api_key
        self.model = model
        self.client = client or httpx.Client(timeout=timeout_s)

    def available(self) -> bool:
        return bool(self.api_key and self.model)

    def models_for(self, request: ExtractionRequest) -> list[str]:
        return [self.model] if self.model else []

    def build_payload(self, request: ExtractionRequest, model: str | None = None) -> dict:
        content: list[dict] = [{"type": "text", "text": request.user_prompt}]
        for img in request.images_jpeg[:5]:   # keep requests small for free-tier limits
            content.append({"type": "image_url", "image_url": {
                "url": "data:image/jpeg;base64," + base64.b64encode(img).decode("ascii")}})
        return {
            "model": model or self.model,
            "temperature": 0,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": request.system_prompt + "\n\n" + schema_instructions()},
                {"role": "user", "content": content},
            ],
        }

    def extract(self, request: ExtractionRequest, model: str | None = None) -> dict:
        try:
            resp = self.client.post(URL, headers={"Authorization": f"Bearer {self.api_key}"},
                                    json=self.build_payload(request, model))
        except httpx.TimeoutException as exc:
            raise Overloaded(f"timed out: {exc}") from exc
        except httpx.HTTPError as exc:
            raise ProviderError(f"network error: {exc}") from exc
        if resp.status_code == 429:
            raise RateLimited("Groq rate limit reached (HTTP 429)")
        if resp.status_code in (500, 503, 504):
            raise Overloaded(f"Groq HTTP {resp.status_code}: model busy")
        if resp.status_code >= 400:
            raise ProviderError(f"Groq HTTP {resp.status_code}: {resp.text[:300]}")
        try:
            text = resp.json()["choices"][0]["message"]["content"]
        except (KeyError, IndexError, ValueError) as exc:
            raise ProviderError(f"Groq returned no content: {exc}") from exc
        return parse_json_text(text)
