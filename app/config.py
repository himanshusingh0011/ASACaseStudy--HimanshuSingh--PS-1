"""Paths, settings (from environment / .env) and rule thresholds."""
from __future__ import annotations

import datetime as dt
import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
REFERENCE_DIR = DATA_DIR / "reference"
RUNTIME_DIR = DATA_DIR / "runtime"          # git-ignored: cache, database
FIXTURES_DIR = ROOT / "tests" / "fixtures"
REPLAY_RECORDED_DIR = FIXTURES_DIR / "extraction" / "recorded"
REPLAY_SIMULATED_DIR = FIXTURES_DIR / "extraction" / "simulated"
RULES_FILE = ROOT / "config" / "rules.yaml"


def _load_dotenv(path: Path) -> None:
    """Minimal .env loader (KEY=VALUE lines). Real environment variables win."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


@dataclass
class Settings:
    # auto   = cache -> live providers (if keys) -> recorded replay -> simulated replay
    # live   = cache -> live providers only
    # replay = recorded replay -> simulated replay only (no network)
    extraction_mode: str = "auto"
    # repr=False: keys never appear when settings are printed (logs, test failures, tracebacks)
    gemini_api_key: str | None = field(default=None, repr=False)
    gemini_model_text: str = "gemini-flash-lite-latest"   # native PDFs (text layer + image)
    gemini_model_vision: str = "gemini-flash-latest"      # scanned pages
    gemini_model_fallback: str | None = "gemini-flash-lite-latest"   # when the first model is busy
    groq_api_key: str | None = field(default=None, repr=False)
    groq_model: str | None = None                          # must support image input
    cache_dir: Path = field(default_factory=lambda: RUNTIME_DIR / "extraction_cache")
    ocr_cache_dir: Path | None = field(default_factory=lambda: RUNTIME_DIR / "ocr_cache")
    db_path: Path = field(default_factory=lambda: RUNTIME_DIR / "invoices.db")
    as_of_date: str | None = None       # "today" for date rules (R24); None = the real date
    rules: dict = field(default_factory=dict)

    @property
    def rules_version(self) -> str:
        return str(self.rules.get("version", "unversioned"))

    @property
    def today(self) -> dt.date:
        return dt.date.fromisoformat(self.as_of_date) if self.as_of_date else dt.date.today()


def load_rules(path: Path = RULES_FILE) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    _load_dotenv(ROOT / ".env")
    env = os.environ.get
    return Settings(
        extraction_mode=env("EXTRACTION_MODE", "auto").lower(),
        gemini_api_key=env("GEMINI_API_KEY") or None,
        gemini_model_text=env("GEMINI_MODEL_TEXT", "gemini-flash-lite-latest"),
        gemini_model_vision=env("GEMINI_MODEL_VISION", "gemini-flash-latest"),
        gemini_model_fallback=env("GEMINI_MODEL_FALLBACK", "gemini-flash-lite-latest") or None,
        groq_api_key=env("GROQ_API_KEY") or None,
        groq_model=env("GROQ_MODEL") or None,
        as_of_date=env("AS_OF_DATE") or None,
        rules=load_rules(),
    )
