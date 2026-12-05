"""Checks that B's code and A's contract agree.
Run from backend/:  pytest -q
"""
import asyncio
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator
from referencing import Registry, Resource

from app.config import settings
from app.llm import tool_registry
from app.schemas import Intent, QueryRequest
from app.supervisor import response_assembler as ra
from app.supervisor.intent_parser import parse_intent, to_ist_display
from app.supervisor.orchestrator import handle_query

ROOT = Path(__file__).resolve().parents[4]
SCHEMAS = ROOT / "contracts" / "schemas"
EVIDENCE = json.loads((SCHEMAS / "evidence.schema.json").read_text(encoding="utf-8"))
ENGINE = json.loads((SCHEMAS / "engine_io.schema.json").read_text(encoding="utf-8"))
FINAL = json.loads((SCHEMAS / "final_response.schema.json").read_text(encoding="utf-8"))
REGISTRY = Registry().with_resources([
    (EVIDENCE["$id"], Resource.from_contents(EVIDENCE)),
    (ENGINE["$id"], Resource.from_contents(ENGINE)),
])


def errors(def_name: str, doc: dict) -> list[str]:
    schema = {"$ref": ENGINE["$id"] + "#/$defs/" + def_name}
    return [e.message for e in Draft202012Validator(schema, registry=REGISTRY).iter_errors(doc)]


def final_errors(doc: dict) -> list[str]:
    return [e.message for e in Draft202012Validator(FINAL).iter_errors(doc)]


T = "2026-12-05T06:00:00+05:30"
INTENT = Intent(kind="conditions", location_name="Mumbai", lat=18.94, lon=72.83, time_ist=T)


@pytest.fixture(autouse=True)
def use_mocks():
    old = settings.use_mocks
    settings.use_mocks = True
    yield
    settings.use_mocks = old


# ---------- mocks must obey the contract ----------

def test_mock_ocean_matches_contract():
    out = tool_registry.call_tool("get_ocean_conditions", lat=18.94, lon=72.83, time=T)
    assert errors("OceanConditionsOutput", out) == []


def test_mock_weather_matches_contract():
    out = tool_registry.call_tool("get_weather_hazards", lat=18.94, lon=72.83, time=T)
    assert errors("WeatherHazardsOutput", out) == []


def test_tool_time_is_ist_only():
    assert errors("OceanConditionsInput", {"lat": 18.9, "lon": 72.8, "time": T}) == []
    assert errors("OceanConditionsInput", {"lat": 18.9, "lon": 72.8, "time": "2026-12-05T00:30:00Z"}) != []


# ---------- intent time ----------

def test_intent_time_is_ist_with_offset():
    now = datetime(2026, 12, 4, 10, 0, tzinfo=timezone.utc)
    it = parse_intent("Marine conditions near Mumbai tomorrow 6 AM", now=now)
    assert it.time_ist == "2026-12-05T06:00:00+05:30"
    assert to_ist_display(it.time_ist) == "05 Dec 2026, 06:00 IST"
    assert it.missing == []


@pytest.mark.parametrize("q,kind", [
    ("Marine conditions near Mumbai tomorrow 6 AM", "conditions"),   # plural used to fail
    ("How are the waves near Goa today", "conditions"),
    ("Is it safe near Kochi tomorrow 5 am", "risk"),
    ("fishing zone near Ratnagiri tomorrow 6 AM", "pfz"),
    ("best route from Mumbai tomorrow 6 AM", "route"),
])
def test_intent_kinds(q, kind):
    now = datetime(2026, 12, 4, 10, 0, tzinfo=timezone.utc)
    assert parse_intent(q, now=now).kind == kind


# ---------- assembler ----------

def _mocks():
    o = tool_registry.call_tool("get_ocean_conditions", lat=18.94, lon=72.83, time=T)
    w = tool_registry.call_tool("get_weather_hazards", lat=18.94, lon=72.83, time=T)
    return o, w


def test_assemble_happy_path_and_final_schema():
    o, w = _mocks()
    resp = ra.assemble(INTENT, o, w, "en")
    assert "waves 1.2 m" in resp.answer and "wind 18.0 km/h (9.7 knots)" in resp.answer
    assert len(resp.evidence) == 2 and all(e.is_fixture for e in resp.evidence)
    assert resp.evidence[0].confidence == "medium" and resp.evidence[0].freshness == "fresh"
    assert any("demo fixtures" in c for c in resp.caveats)
    assert any("require validation" in c for c in resp.caveats)
    assert final_errors(json.loads(resp.model_dump_json())) == []


def test_wind_converted_and_guard_accepts_it():
    o, w = _mocks()
    facts = ra.build_facts(INTENT, o, w)
    assert facts["weather"]["wind_speed_kmh"] == 18.0          # 5.0 m/s * 3.6
    assert facts["weather"]["wind_speed_kn"] == 9.7            # 5.0 m/s * 1.943844
    assert ra.passes_number_guard("Wind is 18.0 km/h (9.7 knots) and waves 1.2 m.", [facts])
    assert ra.passes_number_guard("Wind is 18 km/h.", [facts])  # 18 == 18.0
    assert not ra.passes_number_guard("Wind is 35 km/h.", [facts])


def test_null_value_is_skipped_not_invented():
    o, w = _mocks()
    o["conditions"]["chlorophyll_mg_m3"] = {"value": None, "unit": "mg/m3", "evidence_ids": []}
    facts = ra.build_facts(INTENT, o, w)
    assert "chlorophyll_mg_m3" not in facts["ocean"]
    assert "chlorophyll" not in ra.assemble(INTENT, o, w, "en").answer


def test_tool_error_becomes_caveat_not_crash():
    o, w = _mocks()
    resp = ra.assemble(INTENT, {"error": "get_ocean_conditions failed: TimeoutError"}, w, "en")
    assert any("Ocean data is unavailable" in c for c in resp.caveats)
    assert "waves" not in resp.answer and "wind" in resp.answer


def test_insufficient_data_status_gives_no_numbers():
    o, w = _mocks()
    o["status"] = "insufficient_data"
    o["conditions"] = {}
    o["reason"] = "No wave forecast covers this time."
    resp = ra.assemble(INTENT, o, w, "en")
    assert any("not enough data" in c for c in resp.caveats)
    assert "waves" not in resp.answer


def test_official_warning_is_mapped_first():
    o, w = _mocks()
    w["active_warnings"] = [{
        "warning_id": "imd_1", "issuer": "IMD", "category": "high_wave", "severity": "warning",
        "headline": "High waves expected", "area_text": None,
        "valid_from": "2026-12-05T00:00:00+05:30", "valid_to": "2026-12-06T00:00:00+05:30",
        "url": None, "evidence_ids": ["ev_mock_weather_0001"]}]
    assert errors("WeatherHazardsOutput", w) == []
    resp = ra.assemble(INTENT, o, w, "en")
    assert resp.warnings[0].source == "IMD" and resp.warnings[0].severity == "warning"


def test_stale_and_aging_caveats():
    o, w = _mocks()
    o["evidence"][0]["freshness"]["status"] = "stale"
    w["evidence"][0]["freshness"]["status"] = "aging"
    caveats = " | ".join(ra.assemble(INTENT, o, w, "en").caveats)
    assert "Ocean data is stale" in caveats and "Weather data is getting old" in caveats


# ---------- end to end with mocks, no Groq key ----------

def test_handle_query_end_to_end():
    now_q = "Marine conditions near Mumbai tomorrow 6 AM"
    resp = asyncio.run(handle_query(QueryRequest(query=now_q)))
    assert "Mumbai" in resp.answer and "waves 1.2 m" in resp.answer
    assert resp.evidence and final_errors(json.loads(resp.model_dump_json())) == []


def test_handle_query_missing_time_asks_instead_of_guessing():
    resp = asyncio.run(handle_query(QueryRequest(query="conditions near Mumbai")))
    assert "still need" in resp.answer and resp.evidence == []
