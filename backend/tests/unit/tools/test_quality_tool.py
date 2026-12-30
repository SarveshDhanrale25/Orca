"""Tests for the public `run_quality_gate` tool (contract safety, status vs
overall mapping, input validation, determinism, no mutation, registration).
"""
import copy
import json

import pytest

import app.tools as tools
import app.tools.quality as quality_module
from app.llm.tool_registry import call_tool
from conftest import contract_errors, evidence


def _call(evs, **kw):
    return tools.run_quality_gate(evidence_list=evs, **kw)


def _statuses(out):
    return {c["check"]: c["status"] for c in out["checks"]}


# ---------------- valid paths ----------------

def test_clean_evidence_returns_ok_pass_and_contract_valid_output():
    evs = [evidence("ev_q1", variables=("wave_height_m",)),
           evidence("ev_q2", source_id="open_meteo", variables=("wind_speed_ms",))]
    out = _call(evs)
    assert contract_errors("QualityGateOutput", out) == []
    assert out["function"] == "run_quality_gate" and out["status"] == "ok"
    assert out["overall"] == "pass" and out["conflicts"] == []
    assert [c["check"] for c in out["checks"]] == ["freshness", "coverage", "conflict", "uncertainty"]
    assert all(c["status"] == "pass" for c in out["checks"])
    assert out["limitations"] == []
    assert out["inputs_used"] == {"evidence_list": evs}
    assert [e["evidence_id"] for e in out["evidence"]] == []
    json.dumps(out)


def test_worst_check_becomes_overall_warn_with_check_details_in_limitations():
    evs = [evidence("ev_q1", freshness="aging"),
           evidence("ev_q2", coverage="partial", coverage_note="snapped to nearest ocean cell")]
    out = _call(evs)
    assert contract_errors("QualityGateOutput", out) == []
    assert out["status"] == "ok" and out["overall"] == "warn"
    assert _statuses(out) == {"freshness": "warn", "coverage": "warn", "conflict": "pass",
                             "uncertainty": "pass"}
    limits = " ".join(out["limitations"])
    assert "freshness (warn)" in limits and "coverage (warn)" in limits
    assert "snapped to nearest ocean cell" in limits
    assert len(out["limitations"]) == 2            # only warn/fail checks listed


def test_stale_evidence_becomes_overall_fail():
    out = _call([evidence("ev_q1", freshness="stale")])
    assert contract_errors("QualityGateOutput", out) == []
    assert out["status"] == "ok" and out["overall"] == "fail"
    assert _statuses(out)["freshness"] == "fail"
    assert any("freshness (fail)" in x and "ev_q1" in x for x in out["limitations"])


def test_fixture_evidence_is_pass_with_demo_data_note_not_warn():
    evs = [evidence("ev_fix_1", freshness="unknown", is_fixture=True)]
    out = _call(evs)
    assert contract_errors("QualityGateOutput", out) == []
    assert out["overall"] == "pass" and out["limitations"] == []
    fresh = next(c for c in out["checks"] if c["check"] == "freshness")
    assert fresh["status"] == "pass" and "Demo data" in fresh["detail"]


def test_low_confidence_warns_with_reason():
    ev = evidence("ev_low_1", confidence="low", reason="Only one model run; downgraded to low.")
    out = _call([ev])
    assert out["overall"] == "warn"
    unc = next(c for c in out["checks"] if c["check"] == "uncertainty")
    assert unc["status"] == "warn" and "Only one model run; downgraded to low." in unc["detail"]
    assert unc["evidence_ids"] == ["ev_low_1"]


def test_shared_numeric_variable_across_sources_warns_but_no_number_is_invented():
    evs = [evidence("ev_a", source_id="copernicus_marine", variables=("wave_height_m",)),
           evidence("ev_b", source_id="incois", variables=("wave_height_m",))]
    out = _call(evs)
    assert contract_errors("QualityGateOutput", out) == []
    assert out["overall"] == "warn" and out["conflicts"] == []
    conflict = next(c for c in out["checks"] if c["check"] == "conflict")
    assert conflict["status"] == "warn" and "Nothing numeric to compare" in conflict["detail"]


def test_provenance_violation_makes_overall_fail_names_offending_id_and_stays_contract_valid():
    bad = evidence("ev_bad_1")
    bad.pop("valid_at")
    out = _call([evidence("ev_good_1"), bad])
    assert contract_errors("QualityGateOutput", out) == []
    assert out["status"] == "ok" and out["overall"] == "fail"
    unc = next(c for c in out["checks"] if c["check"] == "uncertainty")
    assert unc["status"] == "fail" and "ev_bad_1" in unc["detail"]
    assert "ev_bad_1" in unc["evidence_ids"]
    assert any("Provenance check failed" in x and "ev_bad_1" in x for x in out["limitations"])


def test_duplicate_evidence_id_and_missing_fetched_at_fail_provenance():
    dup = _call([evidence("ev_dup_1"), evidence("ev_dup_1")])
    assert dup["overall"] == "fail" and "duplicated" in dup["limitations"][0]
    no_fetch = evidence("ev_dup_1")
    no_fetch.pop("fetched_at")
    missing = _call([no_fetch])
    assert missing["overall"] == "fail" and "fetched_at" in missing["limitations"][0]


# ---------------- empty list ----------------

def test_empty_evidence_list_is_insufficient_data_and_never_all_clear():
    out = _call([])
    assert contract_errors("QualityGateOutput", out) == []
    assert out["status"] == "insufficient_data" and out["overall"] == "fail"
    assert out["conflicts"] == [] and len(out["checks"]) == 4
    assert all(c["status"] == "fail" for c in out["checks"])
    assert "No evidence was supplied" in out["reason"]
    assert out["limitations"] == ["An empty evidence list must not be read as 'all data passed'."]


# ---------------- invalid input ----------------

@pytest.mark.parametrize("bad_ev", [
    "not-an-object",
    {"evidence_id": "ev_1"},                                                # no required check fields
    dict(evidence("ev_1"), unknown_field=1),
])
def test_invalid_evidence_item_returns_contract_valid_error(bad_ev):
    out = _call([bad_ev])
    assert contract_errors("QualityGateOutput", out) == []
    assert out["status"] == "error" and out["overall"] == "fail"
    assert out["checks"] == [] and out["conflicts"] == [] and out["evidence"] == []
    assert "Invalid input" in out["reason"]


@pytest.mark.parametrize("mutate", [
    lambda e: e.pop("evidence_id"),
    lambda e: e.__setitem__("evidence_id", "  "),
    lambda e: e.pop("freshness"),
    lambda e: e["freshness"].__setitem__("status", "lukewarm"),
    lambda e: e.__setitem__("coverage", {}),
    lambda e: e["coverage"].__setitem__("status", "most"),
    lambda e: e.__setitem__("confidence", "certain"),
    lambda e: e.__setitem__("is_fixture", "yes"),
    lambda e: e.__setitem__("variables", []),
    lambda e: e.__setitem__("variables", "wave_height_m"),
    lambda e: e.__setitem__("variables", [1]),
])
def test_malformed_evidence_fields_are_rejected_as_input_error(mutate):
    ev = evidence("ev_check_1")
    mutate(ev)
    out = _call([ev])
    assert contract_errors("QualityGateOutput", out) == []
    assert out["status"] == "error" and out["overall"] == "fail"
    assert out["checks"] == [] and "Invalid input" in out["reason"]


@pytest.mark.parametrize("kw", [
    dict(),                                            # missing evidence_list
    dict(evidence_list="not-a-list"),
    dict(evidence_list={}),
    dict(evidence_list=None),
])
def test_non_list_or_missing_evidence_list_is_error(kw):
    out = tools.run_quality_gate(**kw)
    assert contract_errors("QualityGateOutput", out) == []
    assert out["status"] == "error" and out["checks"] == []


def test_unknown_keyword_is_rejected_as_error():
    out = _call([evidence("ev_ok_1")], bogus=1)
    assert contract_errors("QualityGateOutput", out) == []
    assert out["status"] == "error" and "unknown field" in out["reason"]
    assert out["inputs_used"]["bogus"] == 1


def test_provenance_fields_are_check_failures_not_input_errors():
    """Missing source/valid_at/fetched_at must reach the provenance check (overall fail)."""
    for field in ("source", "valid_at", "fetched_at"):
        ev = evidence("ev_prov_1")
        ev.pop(field)
        out = _call([ev])
        assert contract_errors("QualityGateOutput", out) == []
        assert out["status"] == "ok" and out["overall"] == "fail"
        assert any("Provenance check failed" in x and field in x for x in out["limitations"])


# ---------------- safety / determinism / schema lock ----------------

def test_tool_never_mutates_input_and_is_deterministic():
    evs = [evidence("ev_d1"), evidence("ev_d2", source_id="incois", variables=("wave_height_m",),
                                       coverage="partial", coverage_note="snapped")]
    before = copy.deepcopy(evs)
    first = _call(evs)
    second = _call(evs)
    assert evs == before
    for key in ("overall", "checks", "conflicts", "limitations"):
        assert first[key] == second[key]


def test_unexpected_engine_exception_becomes_contract_valid_error(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("secret internal detail")
    monkeypatch.setattr(quality_module, "evaluate", boom)
    out = _call([evidence("ev_ok_1")])
    assert contract_errors("QualityGateOutput", out) == []
    assert out["status"] == "error" and out["overall"] == "fail"
    assert out["evidence"] == []
    assert "secret internal detail" not in out["reason"]


def test_registered_tool_call_returns_contract_valid_output():
    evs = [evidence("ev_reg_1")]
    out = call_tool("run_quality_gate", evidence_list=evs)
    assert contract_errors("QualityGateOutput", out) == []
    assert out["function"] == "run_quality_gate" and out["overall"] == "pass"


def test_evidence_allowlist_matches_contract_schema_and_check_names():
    import json as _json
    from pathlib import Path
    root = Path(__file__).resolve().parents[4]
    ev_schema = _json.loads((root / "contracts" / "schemas" / "evidence.schema.json").read_text(encoding="utf-8"))
    io_schema = _json.loads((root / "contracts" / "schemas" / "engine_io.schema.json").read_text(encoding="utf-8"))
    assert quality_module._ALLOWED_EVIDENCE_FIELDS == frozenset(ev_schema["properties"])
    check_enum = io_schema["$defs"]["QualityCheck"]["properties"]["check"]["enum"]
    from app.quality_gate import CHECK_ORDER
    assert list(CHECK_ORDER) == check_enum
    assert set(io_schema["$defs"]["QualityCheck"]["properties"]["status"]["enum"]) == {"pass", "warn", "fail"}
    assert quality_module._FRESHNESS_STATUSES == frozenset(
        ev_schema["properties"]["freshness"]["properties"]["status"]["enum"])
    assert quality_module._COVERAGE_STATUSES == frozenset(
        ev_schema["properties"]["coverage"]["properties"]["status"]["enum"])
    assert quality_module._CONFIDENCES == frozenset(ev_schema["properties"]["confidence"]["enum"])
