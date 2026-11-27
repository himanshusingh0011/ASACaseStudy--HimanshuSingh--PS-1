"""Google Gemini (free tier via an AI Studio key), REST generateContent with a response schema."""
from __future__ import annotations

import base64

import httpx

from ..schema import response_schema
from .base import ExtractionRequest, ProviderError, RateLimited, parse_json_text

BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"


class GeminiProvider:
    name = "gemini"

    def __init__(self, api_key: str | None, model_text: str, model_vision: str,
                 timeout_s: float = 60, client: httpx.Client | None = None):
        self.api_key = api_key
        self.model_text = model_text
        self.model_vision = model_vision
        self.client = client or httpx.Client(timeout=timeout_s)

    def available(self) -> bool:
        return bool(self.api_key)

    def model_for(self, request: ExtractionRequest) -> str:
        # The light model for native PDFs (text layer helps), the stronger one for scans.
        return self.model_vision if request.scanned else self.model_text

    def build_payload(self, request: ExtractionRequest) -> dict:
        parts: list[dict] = [{"text": request.user_prompt}]
        for img in request.images_jpeg:
            parts.append({"inline_data": {"mime_type": "image/jpeg",
                                          "data": base64.b64encode(img).decode("ascii")}})
        return {
            "systemInstruction": {"parts": [{"text": request.system_prompt}]},
            "contents": [{"role": "user", "parts": parts}],
            "generationConfig": {
                "temperature": 0,
                "responseMimeType": "application/json",
                "responseSchema": response_schema(),
            },
        }

    def extract(self, request: ExtractionRequest) -> dict:
        model = self.model_for(request)
        try:
            resp = self.client.post(f"{BASE_URL}/{model}:generateContent",
                                    headers={"x-goog-api-key": self.api_key or ""},
                                    json=self.build_payload(request))
        except httpx.HTTPError as exc:
            raise ProviderError(f"network error: {exc}") from exc
        if resp.status_code == 429:
            raise RateLimited("Gemini rate limit / quota reached (HTTP 429)")
        if resp.status_code >= 400:
            raise ProviderError(f"Gemini HTTP {resp.status_code}: {resp.text[:300]}")
        try:
            body = resp.json()
            candidate = body["candidates"][0]
            text = "".join(p.get("text", "") for p in candidate["content"]["parts"])
        except (KeyError, IndexError, ValueError) as exc:
            reason = (body.get("promptFeedback") if isinstance(body, dict) else None) or exc
            raise ProviderError(f"Gemini returned no content: {reason}") from exc
        return parse_json_text(text)
