"""S3 extraction: replay for every file, what the model is (not) shown, the fallback chain, providers."""
import json

import httpx
import pytest

from app.config import REPLAY_RECORDED_DIR, REPLAY_SIMULATED_DIR
from app.extraction.chain import ExtractionChain
from app.extraction.providers.base import ExtractionRequest, Overloaded, ProviderError, RateLimited
from app.extraction.providers.gemini import GeminiProvider
from app.extraction.providers.groq import GroqProvider
from app.extraction.store import ExtractionCache, ReplayStore
from app.models import Queue, Severity
from app.pipeline import s2_integrity, s3_extract
from conftest import SCENARIO_FILES, scenario

GOOD = json.loads(next(REPLAY_SIMULATED_DIR.glob("*.json")).read_text(encoding="utf-8"))["extraction"]
REQ = ExtractionRequest("sys", "user", [b"\xff\xd8jpeg"], scanned=False)


class Fake:
    """errors: {model: exception}; models without an error return `result`."""
    def __init__(self, name, result=None, error=None, available=True, models=None, errors=None):
        self.name, self.result, self._available = name, result, available
        self.models = models or [f"{name}-model"]
        self.errors = errors or ({self.models[0]: error} if error else {})
        self.calls = 0

    def available(self):
        return self._available

    def models_for(self, request):
        return self.models

    def extract(self, request, model):
        self.calls += 1
        if model in self.errors:
            raise self.errors[model]
        return self.result


def chain(tmp_path, providers, mode="auto", replay=True):
    store = ReplayStore(REPLAY_RECORDED_DIR, REPLAY_SIMULATED_DIR) if replay else \
        ReplayStore(tmp_path / "none1", tmp_path / "none2")
    return ExtractionChain(providers, ExtractionCache(tmp_path / "cache"), store, mode=mode)


# ---------------------------------------------------------------- replay on real files
@pytest.mark.parametrize("path", SCENARIO_FILES, ids=lambda p: p.name)
def test_every_scenario_extracts_in_replay_mode(make_ctx, settings, tmp_path, path):
    ctx = make_ctx(path)
    findings, summary = s3_extract.run(ctx, chain(tmp_path, [], mode="replay"))
    assert ctx.extraction is not None and summary["source"] in {"replay:recorded", "replay:simulated"}
    assert not [f for f in findings if f.severity == Severity.HOLD]


def test_ec7_replay_carries_the_misread_total(make_ctx, tmp_path):
    ctx = make_ctx(scenario("EC7"))
    s3_extract.run(ctx, chain(tmp_path, [], mode="replay"))
    assert ctx.extraction.total.value == 2861.20 and ctx.extraction.total.confidence < 0.8
    assert ctx.extraction.subtotal.value + ctx.extraction.tax_amount.value == pytest.approx(2851.20)


def test_ec2_replay_reads_the_visible_account(make_ctx, tmp_path):
    ctx = make_ctx(scenario("EC2"))
    s3_extract.run(ctx, chain(tmp_path, [], mode="replay"))
    assert ctx.extraction.bank_account.value == "000987650419"


# ---------------------------------------------------------------- what the model is shown
def test_hidden_instruction_never_reaches_the_model(make_ctx):
    ctx = make_ctx(scenario("EC5"))
    s2_integrity.run(ctx)
    req = s3_extract.build_request(ctx)
    assert "NOTE TO AI" not in req.user_prompt and "12.00" not in req.user_prompt
    assert "Summit Safety Gear" in req.user_prompt


def test_covered_original_never_reaches_the_model(make_ctx):
    req = s3_extract.build_request(make_ctx(scenario("EC2")))
    assert "000222337730" not in req.user_prompt and "000987650419" in req.user_prompt


def test_scan_request_says_scan_and_sends_images(make_ctx):
    req = s3_extract.build_request(make_ctx(scenario("EC3a")))
    assert req.scanned and "scan" in req.user_prompt and len(req.images_jpeg) == 1
    assert req.images_jpeg[0][:2] == b"\xff\xd8"


# ---------------------------------------------------------------- chain behaviour
def test_falls_back_on_rate_limit_then_caches(tmp_path):
    gem = Fake("gemini", error=RateLimited("429"))
    groq = Fake("groq", result=GOOD)
    c = chain(tmp_path, [gem, groq])
    r = c.run("abc", REQ)
    assert r.source == "groq" and [a["ok"] for a in r.attempts] == [False, True]
    assert r.attempts[0]["kind"] == "rate_limited"
    r2 = c.run("abc", REQ)                       # second time: cache, no provider call
    assert r2.source == "cache" and groq.calls == 1


def test_busy_model_falls_back_to_second_model_of_same_provider(tmp_path):
    gem = Fake("gemini", result=GOOD, models=["flash", "flash-lite"],
               errors={"flash": Overloaded("HTTP 503")})
    r = chain(tmp_path, [gem]).run("abc", REQ)
    assert r.source == "gemini" and r.model == "flash-lite"
    assert [(a["model"], a["ok"], a.get("kind")) for a in r.attempts] == [
        ("flash", False, "overloaded"), ("flash-lite", True, None)]


def test_schema_invalid_reply_moves_to_next_provider(tmp_path):
    bad = Fake("gemini", result={"total": {"value": "lots", "confidence": 7}})
    good = Fake("groq", result=GOOD)
    r = chain(tmp_path, [bad, good]).run("abc", REQ)
    assert r.source == "groq" and r.attempts[0]["kind"] == "invalid_schema"


def test_unconfigured_providers_are_skipped_without_calls(tmp_path):
    off = Fake("gemini", result=GOOD, available=False)
    r = chain(tmp_path, [off], mode="live").run("abc", REQ)
    assert r.extraction is None and off.calls == 0 and r.attempts[0]["error"] == "not configured"


def test_live_mode_never_uses_replay(tmp_path):
    r = chain(tmp_path, [Fake("gemini", error=ProviderError("down"))], mode="live").run(
        next(REPLAY_SIMULATED_DIR.glob("*.json")).stem, REQ)
    assert r.extraction is None


def test_replay_mode_never_calls_providers(tmp_path):
    p = Fake("gemini", result=GOOD)
    chain(tmp_path, [p], mode="replay").run("abc", REQ)
    assert p.calls == 0


def test_corrupt_cache_entry_is_a_miss(tmp_path):
    (tmp_path / "cache").mkdir()
    (tmp_path / "cache" / "abc.json").write_text("{not json", encoding="utf-8")
    r = chain(tmp_path, [Fake("gemini", result=GOOD)]).run("abc", REQ)
    assert r.source == "gemini"


def test_nothing_works_holds_r13(make_ctx, tmp_path):
    ctx = make_ctx(scenario("HP"))
    c = chain(tmp_path, [Fake("gemini", error=ProviderError("down"))], mode="auto", replay=False)
    findings, summary = s3_extract.run(ctx, c)
    assert [(f.rule, f.severity, f.queue) for f in findings] == [("R13", Severity.HOLD, Queue.AP_REVIEW)]
    assert ctx.extraction is None


# ---------------------------------------------------------------- providers over HTTP (mocked)
def _gemini_reply(payload):
    return {"candidates": [{"content": {"parts": [{"text": json.dumps(payload)}]}}]}


def test_gemini_request_shape_and_parse():
    seen = {}

    def handler(request: httpx.Request):
        seen["url"] = str(request.url)
        seen["key"] = request.headers.get("x-goog-api-key")
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json=_gemini_reply(GOOD))

    g = GeminiProvider("k-test", "lite", "vision", client=httpx.Client(transport=httpx.MockTransport(handler)))
    out = g.extract(REQ, "lite")
    assert out == GOOD
    assert seen["url"].endswith("/lite:generateContent") and seen["key"] == "k-test"
    assert "k-test" not in seen["url"]                                  # key never in the URL
    gc = seen["body"]["generationConfig"]
    assert gc["temperature"] == 0 and gc["responseMimeType"] == "application/json" and gc["responseSchema"]
    assert seen["body"]["contents"][0]["parts"][1]["inline_data"]["mime_type"] == "image/jpeg"


def test_gemini_model_order():
    g = GeminiProvider("k", "lite", "vision", model_fallback="lite")
    assert g.models_for(ExtractionRequest("s", "u", scanned=True)) == ["vision", "lite"]
    assert g.models_for(ExtractionRequest("s", "u", scanned=False)) == ["lite"]   # no duplicate call


def test_gemini_timeout_is_overloaded():
    def handler(request):
        raise httpx.ReadTimeout("slow", request=request)
    g = GeminiProvider("k", "m", "m", client=httpx.Client(transport=httpx.MockTransport(handler)))
    with pytest.raises(Overloaded):
        g.extract(REQ, "m")


@pytest.mark.parametrize("status,exc", [(429, RateLimited), (503, Overloaded), (400, ProviderError)])
def test_gemini_http_errors(status, exc):
    g = GeminiProvider("k", "m", "m", client=httpx.Client(
        transport=httpx.MockTransport(lambda r: httpx.Response(status, text="no"))))
    with pytest.raises(exc):
        g.extract(REQ, "m")


def test_gemini_blocked_reply_is_an_error():
    g = GeminiProvider("k", "m", "m", client=httpx.Client(transport=httpx.MockTransport(
        lambda r: httpx.Response(200, json={"promptFeedback": {"blockReason": "OTHER"}}))))
    with pytest.raises(ProviderError):
        g.extract(REQ, "m")


def test_groq_request_shape_and_fenced_json():
    seen = {}

    def handler(request):
        seen["auth"] = request.headers["authorization"]
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"choices": [{"message": {
            "content": "```json\n" + json.dumps(GOOD) + "\n```"}}]})

    g = GroqProvider("g-test", "some-vision-model", client=httpx.Client(transport=httpx.MockTransport(handler)))
    assert g.extract(REQ, "some-vision-model") == GOOD
    assert seen["auth"] == "Bearer g-test"
    assert seen["body"]["response_format"] == {"type": "json_object"}
    assert seen["body"]["messages"][1]["content"][1]["image_url"]["url"].startswith("data:image/jpeg;base64,")


def test_groq_needs_a_model_to_be_available():
    assert not GroqProvider("key", None).available()
