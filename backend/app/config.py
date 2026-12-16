from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

_REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    use_mocks: bool = True
    frontend_origin: str = "http://localhost:3000"

    groq_api_key: str = ""
    groq_model: str = "llama-3.3-70b-versatile"
    groq_fallback_model: str = "llama-3.1-8b-instant"   # verify it still exists on Groq
    llm_timeout_s: float = 15.0
    llm_retries: int = 1

    # ---- Developer A: data layer ----
    data_dir: Path = _REPO_ROOT / "data"          # override with DATA_DIR in Docker
    data_mode: Literal["auto", "live", "fixtures"] = "auto"
    # auto     = prefetched cache (data/processed) if present, else frozen fixtures
    # live     = prefetched cache only (never fixtures)
    # fixtures = frozen fixtures only (offline demo)
    snap_max_km: float = 15.0                     # max distance to snap a land/NaN point to an ocean cell
    open_meteo_max_km: float = 30.0               # max distance to the nearest Open-Meteo grid point
    cache_fresh_hours: float = 12.0               # cache younger than this = "fresh"
    cache_stale_hours: float = 36.0               # older than this = "stale" (between = "aging")

    # Official warnings: how old the downloaded alert list may be, and how recent the feed's newest item must be.
    warnings_fresh_hours: float = 3.0
    warnings_stale_hours: float = 12.0
    warnings_feed_alive_days: float = 7.0         # if the feed shows nothing newer than this, absence of alerts proves nothing

    # Optional speed-up: Redis cache for tool results (empty = off). Example: redis://redis:6379/0
    redis_url: str = ""
    cache_ttl_seconds: int = 600

    # Demo clock (option C): when set, "tomorrow" / "today" in questions are counted from this moment,
    # so the frozen fixtures still answer on any real day. Empty = use the real clock.
    # Example: DEMO_NOW_IST=2026-12-06T08:00:00+05:30   (must end in +05:30)
    demo_now_ist: str = ""


settings = Settings()
