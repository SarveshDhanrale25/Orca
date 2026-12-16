"""B's chat pipeline (parser -> orchestrator -> assembler) running on A's REAL tools
(use_mocks=False) over synthetic data files. Proves the two halves fit together."""
import asyncio
import json

from app.config import settings
from app.schemas import QueryRequest
from app.supervisor.orchestrator import handle_query


def test_chat_question_through_real_tools(data_dir, monkeypatch):
    monkeypatch.setattr(settings, "use_mocks", False)
    # demo clock: "now" = 2026-12-05 08:00 IST, so "tomorrow 6 AM" = 2026-12-06 06:00 IST (inside the data)
    monkeypatch.setattr(settings, "demo_now_ist", "2026-12-05T08:00:00+05:30")
    resp = asyncio.run(handle_query(QueryRequest(query="Marine conditions near Mumbai tomorrow 6 AM")))
    data = json.loads(resp.model_dump_json())
    print(data["answer"]); print(data["caveats"])
    assert "Near Mumbai at 06 Dec 2026, 06:00 IST" in data["answer"] and "waves 1.0 m, period 8.0 s" in data["answer"]
    assert "wind 18.0 km/h (9.7 knots)" in data["answer"] and "visibility 9.4 km" in data["answer"]
    assert {e["source"] for e in data["evidence"]} == {"Copernicus Marine Service (CMEMS)", "Open-Meteo"}
    assert all(e["is_fixture"] for e in data["evidence"])
    assert any("demo fixtures" in c for c in data["caveats"])
    assert any("could not be confirmed" in c for c in data["caveats"])   # no warning list downloaded: say so


def test_official_warning_reaches_the_user_through_the_chat(data_dir, monkeypatch):
    from conftest import alert, make_warnings
    monkeypatch.setattr(settings, "use_mocks", False)
    monkeypatch.setattr(settings, "demo_now_ist", "2026-12-05T08:00:00+05:30")
    make_warnings(data_dir / "fixtures" / "warnings",
                  [alert(effective="2026-12-05T00:00:00+05:30", expires="2026-12-07T00:00:00+05:30")],
                  fetched="2026-12-05T07:00:00+05:30")
    resp = asyncio.run(handle_query(QueryRequest(query="Marine conditions near Mumbai tomorrow 6 AM")))
    assert resp.warnings and resp.warnings[0].source == "IMD" and resp.warnings[0].severity == "watch"
    assert "High waves" in resp.warnings[0].text
    assert not any("could not be confirmed" in c for c in resp.caveats)      # list is fresh and the feed is alive
