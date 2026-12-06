"""B's chat pipeline (parser -> orchestrator -> assembler) running on A's REAL tools
(use_mocks=False) over synthetic data files. Proves the two halves fit together."""
import asyncio
import json

from app.config import settings
from app.schemas import QueryRequest
from app.supervisor.orchestrator import handle_query
from app.supervisor import intent_parser


def test_chat_question_through_real_tools(data_dir, monkeypatch):
    monkeypatch.setattr(settings, "use_mocks", False)
    # the demo "now": 2026-12-05 08:00 IST, so "tomorrow 6 AM" = 2026-12-06 06:00 IST (inside the synthetic data)
    from datetime import datetime
    monkeypatch.setattr(intent_parser, "datetime", type("D", (datetime,), {
        "now": classmethod(lambda cls, tz=None: datetime(2026, 12, 5, 2, 30, tzinfo=tz))}))
    resp = asyncio.run(handle_query(QueryRequest(query="Marine conditions near Mumbai tomorrow 6 AM")))
    data = json.loads(resp.model_dump_json())
    print(data["answer"]); print(data["caveats"])
    assert "Near Mumbai at 06 Dec 2026, 06:00 IST" in data["answer"] and "waves 1.0 m, period 8.0 s" in data["answer"]
    assert "wind 18.0 km/h (9.7 knots)" in data["answer"] and "visibility 9.4 km" in data["answer"]
    assert {e["source"] for e in data["evidence"]} == {"Copernicus Marine Service (CMEMS)", "Open-Meteo"}
    assert all(e["is_fixture"] for e in data["evidence"])
    assert any("demo fixtures" in c for c in data["caveats"])
    assert any("not checked yet" in c for c in data["caveats"])       # honest about missing IMD warnings
