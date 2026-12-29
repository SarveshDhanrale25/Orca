"""Tests for the public compute_pfz tool (Gate E Option A "not available" reply).

Why these matter: B calls compute_pfz(bbox, time) for every PFZ question. Gate E
Option A (28 Dec 2026) says no suitability index may be invented. These tests
prove the tool always returns a contract-valid envelope, says "not available"
with the official INCOIS advisory URL, never fabricates cells or scores, and
reaches the chat answer intact.
"""
import asyncio
import copy
import json

import pytest

import app.tools as tools
from app.config import settings
from app.fixture_clock import fixture_iso
from app.schemas import QueryRequest
from app.supervisor.orchestrator import handle_query
from conftest import WHEN, contract_errors

DISCLAIMER = "Habitat suitability indication, not a guarantee of fish presence."
INCOIS_URL = "https://incois.gov.in/MarineFisheries/PfzAdvisory"
REASON_PHRASE = "no official method applies to the available data"

BBOX = [70.5, 14.5, 74.5, 19.5]
POINT_BBOX = [72.83, 18.94, 72.83, 18.94]


# ---------- valid input: honest insufficient_data ----------

@pytest.mark.parametrize("bbox", [BBOX, POINT_BBOX])
def test_valid_request_returns_not_available_contract_envelope(bbox):
    """Valid bbox/time returns insufficient_data, no cells, reason + official URL."""
    out = tools.compute_pfz(bbox=bbox, time=WHEN)
    assert contract_errors("PFZOutput", out) == []
    assert out["function"] == "compute_pfz" and out["status"] == "insufficient_data"
    assert out["inputs_used"] == {"bbox": bbox, "time": WHEN}
    assert out["cells"] == {"type": "FeatureCollection", "features": []}
    assert out["confidence"] == "low"
    assert out["disclaimer"] == DISCLAIMER
    assert out["evidence"] == []
    assert REASON_PHRASE in out["reason"] and INCOIS_URL in out["reason"]
    limits = " ".join(out["limitations"])
    assert "No PFZ suitability score or cell was produced" in limits
    assert "does NOT mean there are no fish" in limits
    assert INCOIS_URL in limits
    assert "fishing bans or adverse sea states" in limits
    json.dumps(out)                                        # must be JSON-serialisable


def test_tool_never_returns_ok_or_partial():
    """Option A has no scoring path: only insufficient_data (valid) or error (bad input)."""
    assert tools.compute_pfz(bbox=BBOX, time=WHEN)["status"] == "insufficient_data"
    assert tools.compute_pfz(bbox="bad", time=WHEN)["status"] == "error"


def test_valid_calls_are_deterministic_apart_from_computed_at():
    """Same request -> identical envelope; only the envelope timestamp may differ."""
    first = tools.compute_pfz(bbox=BBOX, time=WHEN)
    second = tools.compute_pfz(bbox=BBOX, time=WHEN)
    a, b = copy.deepcopy(first), copy.deepcopy(second)
    a.pop("computed_at"), b.pop("computed_at")
    assert a == b


def test_reversed_bbox_is_error_not_silent_empty_result():
    """min > max is invalid input, not a legitimate 'no cells' answer."""
    for bbox in ([74.5, 14.5, 70.5, 19.5], [70.5, 19.5, 74.5, 14.5]):
        out = tools.compute_pfz(bbox=bbox, time=WHEN)
        assert contract_errors("PFZOutput", out) == []
        assert out["status"] == "error" and out["cells"]["features"] == []


# ---------- bad input: contract-valid error envelopes, never raises ----------

@pytest.mark.parametrize("kw", [
    dict(time=WHEN),                                       # bbox missing
    dict(bbox=[70.5, 14.5, 74.5], time=WHEN),              # too short
    dict(bbox=[70.5, 14.5, 74.5, 19.5, 1], time=WHEN),     # too long
    dict(bbox="not-a-bbox", time=WHEN),
    dict(bbox=[70.5, 14.5, "east", 19.5], time=WHEN),
    dict(bbox=[70.5, 14.5, True, 19.5], time=WHEN),
    dict(bbox=[70.5, 14.5, float("nan"), 19.5], time=WHEN),
    dict(bbox=[70.5, 14.5, float("inf"), 19.5], time=WHEN),
    dict(bbox=[181.0, 14.5, 181.0, 19.5], time=WHEN),      # longitude out of range
    dict(bbox=[70.5, -91.0, 74.5, 19.5], time=WHEN),       # latitude out of range
    dict(bbox=BBOX),                                       # time missing
    dict(bbox=BBOX, time="2026-12-06T06:00:00Z"),          # UTC not accepted
    dict(bbox=BBOX, time="2026-12-06T11:30:00"),           # naive time not accepted
    dict(bbox=BBOX, time="tomorrow"),
])
def test_bad_input_returns_valid_error_envelope(kw):
    """Every malformed request returns a contract-valid error envelope, never raises."""
    out = tools.compute_pfz(**kw)
    assert contract_errors("PFZOutput", out) == []
    assert out["function"] == "compute_pfz" and out["status"] == "error"
    assert out["cells"] == {"type": "FeatureCollection", "features": []}
    assert out["evidence"] == [] and out["confidence"] == "low"
    assert out["disclaimer"] == DISCLAIMER
    assert out["reason"]


def test_unknown_keyword_is_rejected_as_error():
    """The registered interface is bbox + time only; unknown fields are explicit errors."""
    out = tools.compute_pfz(bbox=BBOX, time=WHEN, foo="bar")
    assert contract_errors("PFZOutput", out) == []
    assert out["status"] == "error" and "foo" in out["reason"]


def test_works_without_any_data_fixtures(tmp_path, monkeypatch):
    """No input data is read: even with an empty data dir, the answer is not fabricated."""
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    out = tools.compute_pfz(bbox=BBOX, time=WHEN)
    assert contract_errors("PFZOutput", out) == []
    assert out["status"] == "insufficient_data" and out["evidence"] == []
    assert out["cells"]["features"] == []


# ---------- chat end-to-end through B's handle_query ----------

def test_pfz_chat_answer_surfaces_not_available_envelope(data_dir, monkeypatch):
    """A PFZ question returns the required wording and the honest PFZ layer (no invented cells)."""
    monkeypatch.setattr(settings, "use_mocks", False)
    monkeypatch.setattr(settings, "demo_now_ist", fixture_iso(-1, 8))
    monkeypatch.setattr(settings, "groq_api_key", "")
    resp = asyncio.run(handle_query(QueryRequest(
        query="What is the PFZ near Mumbai tomorrow 6 AM?", language="en")))
    data = json.loads(resp.model_dump_json())

    layers = data["map_layers"]
    pfz_layers = [layer for layer in layers if layer.get("type") == "pfz"]
    assert len(pfz_layers) == 1
    layer = pfz_layers[0]
    assert "suitability, not guarantee of fish presence" in layer["name"].lower()
    pfz = layer["data"]
    assert contract_errors("PFZOutput", pfz) == []
    assert pfz["status"] == "insufficient_data"
    assert pfz["function"] == "compute_pfz"
    assert pfz["cells"] == {"type": "FeatureCollection", "features": []}
    assert REASON_PHRASE in pfz["reason"] and INCOIS_URL in pfz["reason"]
    assert pfz["disclaimer"] == DISCLAIMER
    # The mandatory PFZ caveat is still present, and no fish-presence promise is made.
    assert any("suitability, not guarantee of fish presence" in c.lower() for c in data["caveats"])
    assert "guarantee of fish presence" not in data["answer"].lower()
    # The response still carries the official warnings block (F1b) before map layers.
    keys = list(data.keys())
    assert keys.index("warnings") < keys.index("map_layers")
