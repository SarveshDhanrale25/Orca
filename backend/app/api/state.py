"""In-memory store of the most recent FinalResponse.

Until A's real engines are wired (item 17) the API layer serves the last
response produced by POST /query. This is a stand-in for a DB read.
"""

from app.schemas import FinalResponse

_last: FinalResponse | None = None


def set_last(resp: FinalResponse | None) -> None:
    global _last
    _last = resp


def get_last() -> FinalResponse | None:
    return _last
