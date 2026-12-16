"""Simple in-memory response cache.

Repeated queries (same query and language) are served from the cache,
which also saves Groq quota. Keyed by (query, language).
"""

from app.schemas import FinalResponse

_CACHE: dict[tuple[str, str], FinalResponse] = {}


def cache_key(query: str, language: str) -> tuple[str, str]:
    return (query.strip().lower(), language)


def get_cached(query: str, language: str) -> FinalResponse | None:
    return _CACHE.get(cache_key(query, language))


def cache_query(query: str, language: str, resp: FinalResponse) -> None:
    _CACHE[cache_key(query, language)] = resp
