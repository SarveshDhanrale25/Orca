"""Tests for W4 scenario checks added to scripts/run_scenarios.py.

Why these matter: the evaluation suite is the shared regression gate for the
demo. W4 extended it with risk/warning/route/PFZ layer checks and direct
geofence tool scenarios; these tests prove the new checks really look at the
response/layer/tool output (not just the wording) and fail when an expectation
is wrong.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest
import yaml

from app.config import settings
from app.fixture_clock import fixture_iso, scenario_demo_now_ist
from app.schemas import Evidence, FinalResponse

REPO = Path(__file__).resolve().parents[3]
SCENARIO_YAML = REPO / "evaluation" / "scenarios.yaml"
SCRIPT = REPO / "scripts" / "run_scenarios.py"


@pytest.fixture(scope="module")
def runner():
    spec = importlib.util.spec_from_file_location("orca_run_scenarios", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def real_geofences(monkeypatch):
    """Use the committed zones file for direct check_geofence scenarios."""
    monkeypatch.setattr(settings, "data_dir", REPO / "data")
    monkeypatch.setattr(settings, "data_mode", "fixtures")
    monkeypatch.setattr(settings, "use_mocks", False)


def test_scenario_yaml_covers_risk_warnings_zones_route_and_pfz():
    """W4 requires regression cases for each of the five demo domains."""
    doc = yaml.safe_load(SCENARIO_YAML.read_text(encoding="utf-8"))
    cases = {c["id"]: c for c in doc["scenarios"]}
    required = {
        "risk-mumbai-tomorrow-6am",
        "warnings-mumbai-tomorrow-6am",
        "zone-goa-area-a-verified",
        "zone-malvan-approximate",
        "zone-open-water-not-all-clear",
        "route-mumbai-goa",
        "route-mumbai-goa-offshore",
        "pfz-mumbai-tomorrow-6am",
    }
    assert required <= set(cases)
    assert "risk_status" in cases["risk-mumbai-tomorrow-6am"]["expected"]
    assert "warnings_active" in cases["warnings-mumbai-tomorrow-6am"]["expected"]
    assert cases["zone-goa-area-a-verified"]["tool"] == "check_geofence"
    assert cases["route-mumbai-goa-offshore"]["tool"] == "compute_route"
    assert cases["route-mumbai-goa"]["expected"]["route_status"] == "ok"
    assert cases["route-mumbai-goa"]["expected"]["route_path_present"] is True
    assert "not an official harbour or departure point" in " ".join(
        cases["route-mumbai-goa"]["expected"]["route_reason_contains"])
    assert cases["pfz-mumbai-tomorrow-6am"]["expected"]["pfz_feature_count"] == 0


def test_scenario_and_runner_clock_come_from_one_setting(runner):
    """C4: scenario clock/tool time derive from evaluation/fixture_clock.yaml."""
    doc = yaml.safe_load(SCENARIO_YAML.read_text(encoding="utf-8"))
    cases = {c["id"]: c for c in doc["scenarios"]}
    assert runner.DEFAULT_DEMO_NOW == scenario_demo_now_ist()
    assert "2026-" not in str(cases["route-mumbai-goa-offshore"]["args"]["time"])
    old = settings.demo_now_ist
    try:
        settings.demo_now_ist = scenario_demo_now_ist()
        assert runner._resolve_time_arg(cases["route-mumbai-goa-offshore"]["args"]["time"]) == fixture_iso(1, 6)
        # explicit ISO times pass through unchanged; unparseable phrases fail loudly
        assert runner._resolve_time_arg(fixture_iso(1, 6)) == fixture_iso(1, 6)
        with pytest.raises(ValueError, match="cannot resolve scenario time"):
            runner._resolve_time_arg("next blue moon")
    finally:
        settings.demo_now_ist = old


def test_tool_scenario_checks_verified_goa_zone(runner, real_geofences):
    case = {
        "id": "zone-goa-area-a-verified",
        "tool": "check_geofence",
        "args": {"lat": 15.3695, "lon": 73.8028},
        "expected": {
            "status": "ok",
            "inside_restricted": True,
            "zone_ids": ["ga_no_fishing_area_a_2022"],
            "reason_contains": "Inside or crossing 1 restricted zone",
        },
    }
    result = runner._check_scenario(case)
    assert result["passed"] is True
    assert result["actual"]["output"]["zone_ids"] == ["ga_no_fishing_area_a_2022"]
    names = {c["name"] for c in result["checks"]}
    assert {"status", "inside_restricted", "zone_ids",
            "reason_contains:Inside or crossing 1 restricted zone"} <= names


def test_tool_scenario_reports_wrong_expectation_as_failed(runner, real_geofences):
    case = {
        "id": "zone-wrong-expectation",
        "tool": "check_geofence",
        "args": {"lat": 15.3695, "lon": 73.8028},
        "expected": {"status": "ok", "inside_restricted": False},
    }
    result = runner._check_scenario(case)
    assert result["passed"] is False
    failed = [c for c in result["checks"] if not c["passed"]]
    assert [c["name"] for c in failed] == ["inside_restricted"]


def test_chat_checks_read_route_pfz_risk_warnings_and_evidence(runner, monkeypatch):
    route_data = {
        "status": "insufficient_data",
        "reason": "Route could not be computed: The start point is on land.",
        "disclaimer": "Computed route is not a guaranteed safe route.",
        "limitations": ["Not checked against vessel draft, reefs or official nautical charts."],
        "path": None,
    }
    pfz_data = {
        "status": "insufficient_data",
        "reason": "PFZ is not available: no official method applies to the available data. "
                  "Use https://incois.gov.in/MarineFisheries/PfzAdvisory.",
        "disclaimer": "Habitat suitability indication, not a guarantee of fish presence.",
        "limitations": [],
        "cells": {"type": "FeatureCollection", "features": []},
    }

    async def fake_handle_query(req):
        return FinalResponse(
            answer="Template answer",
            language=req.language,
            warnings=[],
            risk={"status": "ok", "risk_level": "low", "risk_score": 0.0},
            map_layers=[
                {"type": "route", "name": "Route (not a guaranteed safe route)", "data": route_data},
                {"type": "pfz", "name": "PFZ", "data": pfz_data},
            ],
            evidence=[Evidence(evidence_id="ev_1", source="NDMA SACHET public alerts",
                               timestamp=fixture_iso(1, 6), freshness="unknown",
                               is_fixture=True)],
            caveats=["Routes are not a guaranteed safe route."],
        )

    monkeypatch.setattr(runner, "handle_query", fake_handle_query)
    case = {
        "id": "combined-chat-checks",
        "query": "Route from Mumbai to Goa tomorrow 6 AM",
        "language": "en",
        "expected": {
            "risk_status": "ok",
            "risk_level": "low",
            "warnings_active": 0,
            "evidence_source_contains": "NDMA SACHET",
            "route_status": "insufficient_data",
            "route_path_present": False,
            "route_reason_contains": "start point is on land",
            "route_disclaimer": "Computed route is not a guaranteed safe route.",
            "route_limitations_contain": "Not checked against vessel draft",
            "pfz_status": "insufficient_data",
            "pfz_reason_contains": "no official method applies",
            "pfz_disclaimer": "Habitat suitability indication, not a guarantee of fish presence.",
            "pfz_feature_count": 0,
        },
    }
    result = runner._check_scenario(case)
    assert result["passed"] is True
    assert len(result["checks"]) == 13

    # A wrong route status must fail, proving the layer data is actually read.
    case["expected"]["route_status"] = "ok"
    failed = runner._check_scenario(case)
    assert failed["passed"] is False
    assert any(c["name"] == "route_status" and not c["passed"] for c in failed["checks"])
