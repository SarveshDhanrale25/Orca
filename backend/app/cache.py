"""Optional Redis cache for tool results. If Redis is off or down, everything still works (just slower).
Why: a repeated question (the demo!) is answered from memory instead of re-reading and re-computing.
The cache key includes the data files' modification times, so a refresh makes old answers disappear at once."""
import hashlib
import json
import logging
import time
from functools import wraps

from app.config import settings

log = logging.getLogger("orca.cache")
_DATA_FILES = ("copernicus", "open_meteo", "warnings", "geofences", "gebco")


def data_version() -> str:
    """Changes whenever any file under data/processed, data/fixtures or data/geofences changes."""
    parts = []
    for base in ("processed", "fixtures", ""):
        root = settings.data_dir / base if base else settings.data_dir / "geofences"
        if root.exists():
            for f in sorted(root.rglob("*")):
                if f.is_file() and f.suffix in (".nc", ".json", ".geojson") and any(d in f.parts for d in _DATA_FILES):
                    parts.append(f"{f.relative_to(settings.data_dir)}:{f.stat().st_mtime_ns}")
    return hashlib.sha256("|".join(parts).encode()).hexdigest()[:16]


class ToolCache:
    def __init__(self, client=None, url: str = "", ttl: int = 600):
        self._client, self._url, self.ttl, self._down_until = client, url, ttl, 0.0

    def _conn(self):
        if self._client is None and self._url:
            import redis                                     # imported late: the package is optional
            self._client = redis.Redis.from_url(self._url, socket_timeout=0.5, socket_connect_timeout=0.5)
        return self._client

    def _safe(self, fn):
        if time.time() < self._down_until or not (self._client or self._url):
            return None
        try:
            return fn(self._conn())
        except Exception as e:                               # Redis down: skip it for 60 s, never break a question
            log.warning("cache disabled for 60 s (%s)", type(e).__name__)
            self._down_until = time.time() + 60
            return None

    def get(self, key: str):
        raw = self._safe(lambda c: c.get(key))
        return json.loads(raw) if raw else None

    def put(self, key: str, value: dict):
        self._safe(lambda c: c.setex(key, self.ttl, json.dumps(value)))


_default = ToolCache(url="", ttl=600)


def default_cache() -> ToolCache:
    global _default
    if _default._url != settings.redis_url:
        _default = ToolCache(url=settings.redis_url, ttl=settings.cache_ttl_seconds)
    return _default


def cached_tool(name: str):
    """Caches a tool's result unless its status is 'error'."""
    def deco(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            cache = default_cache()
            if not (cache._client or cache._url):
                return fn(*args, **kwargs)
            key = "orca:tool:" + hashlib.sha256(json.dumps([name, args, kwargs, data_version()], sort_keys=True,
                                                           default=str).encode()).hexdigest()
            hit = cache.get(key)
            if hit is not None:
                return hit
            out = fn(*args, **kwargs)
            if out.get("status") != "error":
                cache.put(key, out)
            return out
        return wrapper
    return deco
