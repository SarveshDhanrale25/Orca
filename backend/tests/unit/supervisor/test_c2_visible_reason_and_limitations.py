"""C2: route and PFZ reason/key limitations must be visible in chat.

Why these matter: the tool outputs already carried `reason` and `limitations`,
but the chat response (caveats panel) only showed a generic route/PFZ caveat.
These tests prove both tool results now reach visible chat caveats unchanged,
while official warnings remain the first response block.
"""
from __future__ import annotations

import asyncio
import json

import pytest

from app.config import settings
from app.fixture_clock import fixture_iso, fixture_when_ist, integration_demo_now_ist
from app.schemas import Intent, QueryRequest
from app.supervisor import response_assembler as ra
from app.supervisor.orchestrator import handle_query
from conftest import alert, make_warnings
from route_helpers import full_route_dataset


def _activate(path, monkeypatch) -> None:
    monkeypatch.setattr(settings, "data_dir", path)
    monkeypatch.setattr(settings, "data_mode", "fixtures")
    monkeypatch.setattr(settings, "use_mocks", False)
    monkeypatch.setattr(settings, "groq_api_key", "")
    monkeypatch.setattr(settings, "demo_now_ist", integration_demo_now_ist())


@pytest.mark.parametrize(
    "query,layer_type,reason_start",
    [
        ("Route from Mumbai to Goa tomorrow 6 AM", "route",
         "WARNING: Official warning active for this area:"),
        ("What is the PFZ near Mumbai tomorrow 6 AM?", "pfz", "PFZ is not available:"),
    ],
    ids=["route", "pfz"],
)
def test_route_and_pfz_reason_and_limitations_visible_in_chat_with_warnings_first(
        tmp_path, monkeypatch, query, layer_type, reason_start):
    full_route_dataset(tmp_path)
    headline = "Cyclonic storm warning along the Konkan coast"
    make_warnings(
        tmp_path / "fixtures" / "warnings",
        [alert(identifier=f"IN-C2-{layer_type}", severity="Extreme",
               effective=fixture_iso(-1, 0), expires=fixture_iso(1, 0),
               sent=fixture_iso(-1, 7), headline=headline)],
        fetched=fixture_iso(-1, 7),
        newest=fixture_iso(-1, 7),
    )
    _activate(tmp_path, monkeypatch)

    resp = asyncio.run(handle_query(QueryRequest(query=query, language="en")))
    data = json.loads(resp.model_dump_json())
    layers = [layer for layer in data["map_layers"] if layer.get("type") == layer_type]
    assert len(layers) == 1
    tool = layers[0]["data"]

    # C2: the exact tool reason and every key limitation are visible chat caveats.
    assert tool["reason"].startswith(reason_start)
    assert tool["reason"] in data["caveats"]
    assert tool["limitations"], "tool must still carry its limitations"
    for limitation in tool["limitations"]:
        assert limitation in data["caveats"]
    if layer_type == "route":
        assert "Route from (18.94" in tool["reason"]
        assert "Not checked against vessel draft, reefs or official nautical charts." in data["caveats"]
        assert any("not a guaranteed safe route" in c.lower() for c in data["caveats"])
    else:
        assert "https://incois.gov.in/MarineFisheries/PfzAdvisory" in tool["reason"]
        assert any("suitability, not guarantee of fish presence" in c.lower()
                   for c in data["caveats"])

    # Official warnings stay first in contract order and content.
    assert data["warnings"] and data["warnings"][0]["text"] == headline
    keys = list(data.keys())
    assert keys.index("warnings") < keys.index("map_layers")
    assert keys.index("warnings") < keys.index("caveats")


def test_missing_limitations_or_error_reason_is_handled_without_failing():
    intent = Intent(kind="route", location_name="Mumbai", lat=18.94, lon=72.83,
                    time_ist=fixture_when_ist())
    resp = ra.assemble(
        intent, {}, {}, "en",
        pfz={"status": "error", "reason": "PFZ bad input", "limitations": []},
        route={"status": "error", "reason": "Route bad input"},  # limitations absent
    )
    assert "PFZ bad input" in resp.caveats
    assert "Route bad input" in resp.caveats
    assert any("not a guaranteed safe route" in c.lower() for c in resp.caveats)
