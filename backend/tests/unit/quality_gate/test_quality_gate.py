"""Unit tests for the T4 quality gate engine (freshness, coverage, conflict,
provenance, uncertainty and the worst-status combiner).

Contracts are law: every QualityCheck dict tested here has the exact four
keys (check, status, detail, evidence_ids) and a check enum value from
contracts/schemas/engine_io.schema.json.
"""
import copy
import json

import pytest

from app.quality_gate import CHECK_ORDER, evaluate
from app.quality_gate.conflict_detector import check_conflict, detect_conflicts
from app.quality_gate.coverage import check_coverage
from app.quality_gate.freshness import check_freshness
from app.quality_gate.provenance import PROVENANCE_FIELDS, check_provenance
from app.quality_gate.uncertainty import check_uncertainty
from conftest import contract_errors, evidence


def _reading(variable="sea_surface_temperature_c", value=28.1, unit="degC",
             source_id="copernicus_marine", evidence_id="ev_000001", **extra):
    r = {"variable": variable, "value": value, "unit": unit,
         "source_id": source_id, "evidence_id": evidence_id}
    r.update(extra)
    return r


def _gate_doc(extra: dict, checks: list[dict] | None = None, overall: str = "pass") -> dict:
    """Minimal QualityGateOutput shell for contract validation of extra fields."""
    doc = {
        "function": "run_quality_gate", "status": "ok",
        "computed_at": "2026-12-26T12:00:00+05:30", "inputs_used": {},
        "evidence": [], "reason": "test", "limitations": [],
        "overall": overall, "checks": checks or [], "conflicts": extra.get("conflicts", []),
    }
    doc.update(extra)
    return doc


# ---------------- freshness ----------------

def test_freshness_all_fresh_passes():
    evs = [evidence("ev_fresh_1", freshness="fresh"), evidence("ev_fresh_2", variables=("wind_gust_ms",))]
    out = check_freshness(evs)
    assert out["check"] == "freshness" and out["status"] == "pass"
    assert out["evidence_ids"] == ["ev_fresh_1", "ev_fresh_2"]
    assert "2 pass" in out["detail"]


def test_freshness_unknown_fixture_passes_with_demo_note():
    evs = [evidence("ev_demo_1", freshness="unknown", is_fixture=True)]
    out = check_freshness(evs)
    assert out["status"] == "pass" and "Demo data" in out["detail"]
    assert "ev_demo_1" in out["detail"] and out["evidence_ids"] == ["ev_demo_1"]


def test_freshness_fixture_is_warn_free_even_with_unknown_age():
    out = check_freshness([evidence("ev_demo_2", freshness="unknown", is_fixture=True)])
    assert out["status"] == "pass"
    assert "frozen fixture" in out["detail"]


def test_freshness_unknown_non_fixture_is_static_note_not_warn():
    out = check_freshness([evidence("ev_static_1", freshness="unknown", is_fixture=False)])
    assert out["status"] == "pass"
    assert "static/undated" in out["detail"]
    assert "Demo data" not in out["detail"]


def test_freshness_aging_warns_and_names_only_aging_ids():
    evs = [evidence("ev_ok_1"), evidence("ev_age_1", freshness="aging")]
    out = check_freshness(evs)
    assert out["status"] == "warn" and out["evidence_ids"] == ["ev_age_1"]
    assert "ev_age_1" in out["detail"]


def test_freshness_stale_fails_and_beats_aging():
    evs = [evidence("ev_age_1", freshness="aging"), evidence("ev_stale_1", freshness="stale"),
           evidence("ev_ok_1")]
    out = check_freshness(evs)
    assert out["status"] == "fail" and out["evidence_ids"] == ["ev_stale_1"]
    assert "Stale: ev_stale_1" in out["detail"]


def test_freshness_unrecognised_status_is_warn_not_silently_fresh():
    ev = evidence("ev_odd_1")
    ev["freshness"]["status"] = "lukewarm"
    out = check_freshness([ev])
    assert out["status"] == "warn" and out["evidence_ids"] == ["ev_odd_1"]
    assert "Unrecognised freshness status" in out["detail"]


def test_freshness_check_shape_is_contract_quality_check():
    out = check_freshness([evidence("ev_ok_1")])
    assert set(out) == {"check", "status", "detail", "evidence_ids"}
    assert out["check"] == "freshness" and out["status"] in ("pass", "warn", "fail")
    assert isinstance(out["detail"], str) and isinstance(out["evidence_ids"], list)


# ---------------- coverage ----------------

def test_coverage_none_fails():
    ev = evidence("ev_cov_none", coverage="none", coverage_note="cloud gap over whole bbox")
    out = check_coverage([ev])
    assert out["check"] == "coverage" and out["status"] == "fail"
    assert out["evidence_ids"] == ["ev_cov_none"]
    assert "cloud gap over whole bbox" in out["detail"]


def test_coverage_partial_warns_with_snapping_note():
    ev = evidence("ev_cov_part", coverage="partial",
                  coverage_note="snapped to nearest ocean cell 4.2 km away")
    out = check_coverage([ev])
    assert out["status"] == "warn" and out["evidence_ids"] == ["ev_cov_part"]
    assert "snapped to nearest ocean cell 4.2 km away" in out["detail"]


def test_coverage_partial_without_note_says_so():
    out = check_coverage([evidence("ev_cov_part", coverage="partial")])
    assert out["status"] == "warn" and "no coverage note given" in out["detail"]


def test_coverage_full_passes_and_worst_wins():
    full = evidence("ev_cov_full", coverage="full")
    assert check_coverage([full])["status"] == "pass"
    partial = evidence("ev_cov_part", coverage="partial")
    assert check_coverage([full, partial])["status"] == "warn"
    assert check_coverage([full, partial, evidence("ev_cov_none", coverage="none")])["status"] == "fail"


def test_coverage_unrecognised_status_warns():
    ev = evidence("ev_cov_odd")
    ev["coverage"]["status"] = "most"
    out = check_coverage([ev])
    assert out["status"] == "warn" and "Unrecognised coverage status" in out["detail"]
    assert out["evidence_ids"] == ["ev_cov_odd"]


# ---------------- conflict: evidence-only contract path ----------------

def test_conflict_one_source_per_variable_is_nothing_to_compare_not_no_conflict():
    evs = [evidence("ev_c1", source_id="copernicus_marine", variables=("wave_height_m",)),
           evidence("ev_c2", source_id="open_meteo", variables=("wind_speed_ms",))]
    out = check_conflict(evs)
    assert out["check"] == "conflict" and out["status"] == "pass"
    assert "Nothing to compare" in out["detail"]
    assert "no conflict" not in out["detail"].lower()
    assert "Tolerance disabled" in out["detail"]
    assert out["evidence_ids"] == ["ev_c1", "ev_c2"]


def test_conflict_same_variable_two_sources_warns_without_numbers():
    evs = [evidence("ev_c1", source_id="copernicus_marine", variables=("wave_height_m",)),
           evidence("ev_c2", source_id="incois", variables=("wave_height_m",))]
    out = check_conflict(evs)
    assert out["status"] == "warn"
    assert "Nothing numeric to compare" in out["detail"]
    assert "wave_height_m" in out["detail"]
    assert "copernicus_marine" in out["detail"] and "incois" in out["detail"]
    assert out["evidence_ids"] == ["ev_c1", "ev_c2"]


def test_conflict_ignores_non_numeric_warning_lists():
    """SACHET + curated IMD both publish active_warnings: that is not a numeric conflict."""
    evs = [evidence("ev_w1", source_id="sachet_ndma", variables=("active_warnings",)),
           evidence("ev_w2", source_id="imd", variables=("active_warnings",))]
    out = check_conflict(evs)
    assert out["status"] == "pass" and "Nothing to compare" in out["detail"]


# ---------------- conflict engine (numeric readings; future approved path) ----------------

def test_detect_conflicts_agreement_passes():
    rows = [_reading(value=1.20, source_id="copernicus_marine", evidence_id="ev_a"),
            _reading(value=1.2, source_id="incois", evidence_id="ev_b")]
    out = detect_conflicts(rows)
    assert out["status"] == "pass" and out["conflicts"] == []
    assert "values agree exactly" in out["detail"]
    assert "Tolerance disabled" in out["detail"]


def test_detect_conflicts_difference_flagged_not_resolved_and_contract_valid():
    rows = [_reading(value=28.1, source_id="copernicus_marine", evidence_id="ev_a"),
            _reading(value=28.2, source_id="incois", evidence_id="ev_b")]
    res = detect_conflicts(rows)
    assert res["status"] == "warn"
    assert res["conflicts"] == [{
        "variable": "sea_surface_temperature_c",
        "values": [{"source_id": "copernicus_marine", "value": 28.1, "unit": "degC"},
                   {"source_id": "incois", "value": 28.2, "unit": "degC"}],
        "resolution": "flagged_not_resolved",
    }]
    assert res["evidence_ids"] == ["ev_a", "ev_b"]
    assert "flagged, not resolved" in res["detail"]
    # Contract validation of the conflict entry inside a full QualityGateOutput.
    doc = _gate_doc({"conflicts": res["conflicts"]}, overall="warn")
    assert contract_errors("QualityGateOutput", doc) == []
    json.dumps(res)


def test_detect_conflicts_no_approved_tolerance_by_default_and_any_difference_flags():
    rows = [_reading(value=28.1, source_id="copernicus_marine", evidence_id="ev_a"),
            _reading(value=28.100001, source_id="incois", evidence_id="ev_b")]
    assert detect_conflicts(rows)["status"] == "warn"
    assert detect_conflicts(rows, tolerance=0.0)["status"] == "warn"


def test_detect_conflicts_explicit_approved_tolerance_relative_difference():
    rows = [_reading(value=100.0, source_id="copernicus_marine", evidence_id="ev_a"),
            _reading(value=101.0, source_id="incois", evidence_id="ev_b")]
    # |100-101| / max(100, 101) = 0.00990099...
    assert detect_conflicts(rows, tolerance=0.01)["status"] == "pass"
    flagged = detect_conflicts(rows, tolerance=0.005)
    assert flagged["status"] == "warn"
    assert "Approved relative-difference tolerance = 0.005" in flagged["detail"]


def test_detect_conflicts_same_source_never_a_cross_source_conflict():
    rows = [_reading(value=28.1, source_id="copernicus_marine", evidence_id="ev_a"),
            _reading(value=31.0, source_id="copernicus_marine", evidence_id="ev_b")]
    out = detect_conflicts(rows)
    assert out["status"] == "pass" and out["conflicts"] == []
    assert "single source" in out["detail"]


def test_detect_conflicts_different_units_not_compared():
    rows = [_reading(value=28.1, unit="degC", source_id="copernicus_marine"),
            _reading(value=301.25, unit="K", source_id="incois")]
    out = detect_conflicts(rows)
    assert out["status"] == "pass" and we_never_flag(out)
    assert "Not compared across different units: sea_surface_temperature_c" in out["detail"]


def we_never_flag(out: dict) -> bool:
    return out["conflicts"] == [] and "Nothing to compare" in out["detail"]


def test_detect_conflicts_reports_time_kind_and_resolution_context_in_detail():
    rows = [_reading(value=28.1, source_id="copernicus_marine", evidence_id="ev_a",
                     valid_at="2026-12-06T09:00:00+05:30", data_kind="observation", resolution_km=1.0),
            _reading(value=28.6, source_id="incois", evidence_id="ev_b",
                     valid_at="2026-12-06T10:00:00+05:30", data_kind="forecast", resolution_km=25.0)]
    out = detect_conflicts(rows)
    assert len(out["conflicts"]) == 1
    assert "valid_at differs" in out["detail"] and "data_kind differs" in out["detail"]
    assert "resolution differs" in out["detail"]


def test_detect_conflicts_dedupes_identical_values_and_is_order_independent():
    rows = [_reading(value=28.1, source_id="copernicus_marine", evidence_id="ev_a"),
            _reading(value=28.1, source_id="copernicus_marine", evidence_id="ev_a2"),
            _reading(value=28.4, source_id="incois", evidence_id="ev_b")]
    forward = detect_conflicts(rows)
    backward = detect_conflicts(list(reversed(rows)))
    assert forward == backward
    assert forward["conflicts"][0]["values"] == [
        {"source_id": "copernicus_marine", "value": 28.1, "unit": "degC"},
        {"source_id": "incois", "value": 28.4, "unit": "degC"},
    ]


def test_detect_conflicts_multiple_variables_sorted_deterministically():
    rows = [
        _reading(variable="wind_speed_ms", unit="m/s", value=5.0, source_id="open_meteo", evidence_id="ev_w1"),
        _reading(variable="wind_speed_ms", unit="m/s", value=6.0, source_id="imd", evidence_id="ev_w2"),
        _reading(variable="wave_height_m", unit="m", value=1.2, source_id="copernicus_marine", evidence_id="ev_h1"),
        _reading(variable="wave_height_m", unit="m", value=1.8, source_id="incois", evidence_id="ev_h2"),
    ]
    out = detect_conflicts(rows)
    assert [c["variable"] for c in out["conflicts"]] == ["wave_height_m", "wind_speed_ms"]
    assert out["status"] == "warn"


def test_detect_conflicts_nothing_supplied_says_nothing_to_compare():
    out = detect_conflicts([])
    assert out["status"] == "pass" and out["conflicts"] == []
    assert "Nothing to compare" in out["detail"]


@pytest.mark.parametrize("bad_tolerance", [-0.1, True, False, "0.1", float("nan"), float("inf")])
def test_detect_conflicts_invalid_tolerance_raises(bad_tolerance):
    with pytest.raises(ValueError):
        detect_conflicts([], tolerance=bad_tolerance)


@pytest.mark.parametrize("bad_rows", [
    "not-a-list",
    [42],
    [dict(variable="v", value=1.0, unit="m")],                    # no source_id
    [dict(variable="", value=1.0, unit="m", source_id="s")],
    [dict(variable="v", value=1.0, unit="", source_id="s")],
    [dict(variable="v", value=True, unit="m", source_id="s")],    # bool is not a number
    [dict(variable="v", value="1.0", unit="m", source_id="s")],
    [dict(variable="v", value=float("nan"), unit="m", source_id="s")],
    [dict(variable="v", value=None, unit="m", source_id="s")],
])
def test_detect_conflicts_malformed_readings_raise_value_error(bad_rows):
    with pytest.raises(ValueError):
        detect_conflicts(bad_rows)


# ---------------- provenance ----------------

def test_provenance_valid_evidence_passes():
    out = check_provenance([evidence("ev_p1"), evidence("ev_p2")])
    assert out["status"] == "pass" and out["evidence_ids"] == ["ev_p1", "ev_p2"]
    assert "source, valid_at and fetched_at" in out["detail"]


@pytest.mark.parametrize("mutate,field", [
    (lambda e: e.pop("source"), "source"),
    (lambda e: e["source"].pop("source_id"), "source"),
    (lambda e: e["source"].__setitem__("name", "  "), "source"),
    (lambda e: e.pop("valid_at"), "valid_at"),
    (lambda e: e.__setitem__("valid_at", "2026-12-06T06:00:00Z"), "valid_at"),   # Z is not IST
    (lambda e: e.__setitem__("valid_at", "not-a-time"), "valid_at"),
    (lambda e: e.pop("fetched_at"), "fetched_at"),
    (lambda e: e.__setitem__("fetched_at", "2026-12-06T10:00:00"), "fetched_at"),  # naive
])
def test_provenance_violation_fails_and_names_offending_id(mutate, field):
    good = evidence("ev_good")
    bad = evidence("ev_bad_1")
    mutate(bad)
    out = check_provenance([good, bad])
    assert out["status"] == "fail"
    assert out["evidence_ids"] == ["ev_bad_1"]
    assert "ev_bad_1" in out["detail"]
    assert f"missing/invalid {field}" in out["detail"]
    assert "ev_good" not in out["detail"].split("Offending ids:")[1]


def test_provenance_duplicate_evidence_id_fails():
    out = check_provenance([evidence("ev_dup_1"), evidence("ev_dup_1")])
    assert out["status"] == "fail" and "ev_dup_1 duplicated" in out["detail"]
    assert out["evidence_ids"] == ["ev_dup_1"]


def test_provenance_measurements_must_reference_existing_valid_evidence():
    evs = [evidence("ev_p1")]
    ok = check_provenance(evs, [{"variable": "wave_height_m", "value": 1.2, "evidence_ids": ["ev_p1"]}])
    assert ok["status"] == "pass" and "1 non-null measurement(s)" in ok["detail"]

    null_ok = check_provenance(evs, [{"variable": "wave_height_m", "value": None, "evidence_ids": []}])
    assert null_ok["status"] == "pass"

    missing = check_provenance(evs, [{"variable": "wave_height_m", "value": 1.2, "evidence_ids": ["ev_ghost"]}])
    assert missing["status"] == "fail" and "ev_ghost" in missing["detail"]
    assert "ev_ghost" in missing["evidence_ids"]

    no_ref = check_provenance(evs, [{"variable": "wave_height_m", "value": 1.2, "evidence_ids": []}])
    assert no_ref["status"] == "fail" and "measurement wave_height_m" in no_ref["detail"]
    assert no_ref["evidence_ids"] == ["measurement:wave_height_m"]

    bad_ev = evidence("ev_p2")
    bad_ev.pop("source")
    linked_bad = check_provenance([*evs, bad_ev],
                                  [{"name": "wind_speed_ms", "value": 5.0, "evidence_ids": ["ev_p2"]}])
    assert linked_bad["status"] == "fail"
    assert "lacks provenance fields" in linked_bad["detail"] and "ev_p2" in linked_bad["evidence_ids"]

    malformed = check_provenance(evs, ["not-an-object"])
    assert malformed["status"] == "fail" and "measurement[0] is not an object" in malformed["detail"]


def test_provenance_field_list_is_the_documented_trio():
    assert PROVENANCE_FIELDS == ("source", "valid_at", "fetched_at")


# ---------------- uncertainty ----------------

def test_uncertainty_medium_high_passes():
    evs = [evidence("ev_u1", confidence="medium"), evidence("ev_u2", confidence="high")]
    out = check_uncertainty(evs)
    assert out["check"] == "uncertainty" and out["status"] == "pass"
    assert out["evidence_ids"] == ["ev_u1", "ev_u2"]
    assert "1 medium, 1 high" in out["detail"]


def test_uncertainty_low_warns_with_its_reason_and_id():
    ev = evidence("ev_low_1", confidence="low", reason="Stale model run; confidence downgraded.")
    out = check_uncertainty([evidence("ev_u1"), ev])
    assert out["status"] == "warn" and out["evidence_ids"] == ["ev_low_1"]
    assert "Stale model run; confidence downgraded." in out["detail"]
    assert "ev_low_1" in out["detail"]


def test_uncertainty_unrecognised_confidence_is_disclosed_as_warn():
    ev = evidence("ev_weird_1", confidence="certain")
    out = check_uncertainty([ev])
    assert out["status"] == "warn" and out["evidence_ids"] == ["ev_weird_1"]
    assert "unrecognised" in out["detail"].lower()


# ---------------- combiner ----------------

def test_evaluate_clean_evidence_passes_and_emits_exactly_four_checks_in_order():
    evs = [evidence("ev_e1", variables=("wave_height_m",)),
           evidence("ev_e2", source_id="open_meteo", variables=("wind_speed_ms",))]
    out = evaluate(evs)
    assert out["overall"] == "pass" and out["conflicts"] == []
    assert [c["check"] for c in out["checks"]] == list(CHECK_ORDER)
    assert all(c["status"] == "pass" for c in out["checks"])
    assert contract_errors("QualityGateOutput", _gate_doc(out, out["checks"], out["overall"])) == []


def test_evaluate_overall_is_worst_check():
    assert evaluate([evidence("ev_e1", freshness="aging")])["overall"] == "warn"
    assert evaluate([evidence("ev_e1", coverage="partial")])["overall"] == "warn"
    assert evaluate([evidence("ev_e1", confidence="low")])["overall"] == "warn"
    assert evaluate([evidence("ev_e1", freshness="stale")])["overall"] == "fail"
    assert evaluate([evidence("ev_e1", coverage="none")])["overall"] == "fail"
    assert evaluate([evidence("ev_e1", freshness="aging"), evidence("ev_e2", coverage="partial")])["overall"] == "warn"
    assert evaluate([evidence("ev_e1", freshness="aging"),
                     evidence("ev_e2", confidence="low"), evidence("ev_e3", coverage="none")])["overall"] == "fail"


def test_evaluate_folds_provenance_failure_into_uncertainty_fail():
    bad = evidence("ev_nosource_1")
    bad.pop("source")
    out = evaluate([evidence("ev_ok_1"), bad])
    assert out["overall"] == "fail"
    unc = next(c for c in out["checks"] if c["check"] == "uncertainty")
    assert unc["status"] == "fail"
    assert "Provenance check failed" in unc["detail"] and "ev_nosource_1" in unc["detail"]
    assert "ev_nosource_1" in unc["evidence_ids"]
    # No non-contract check name is ever emitted.
    assert [c["check"] for c in out["checks"]] == list(CHECK_ORDER)


def test_evaluate_empty_evidence_fails_all_four_checks_not_a_pass():
    out = evaluate([])
    assert out["overall"] == "fail" and out["conflicts"] == []
    assert [c["check"] for c in out["checks"]] == list(CHECK_ORDER)
    assert all(c["status"] == "fail" and "No evidence supplied" in c["detail"] for c in out["checks"])


def test_evaluate_does_not_mutate_input_and_is_deterministic():
    evs = [evidence("ev_e1"), evidence("ev_e2", source_id="incois", variables=("wind_speed_ms",),
                                       freshness="aging")]
    before = copy.deepcopy(evs)
    first = evaluate(evs)
    second = evaluate(evs)
    assert evs == before
    assert first == second
    assert json.dumps(first)


def test_evaluate_with_readings_reports_conflicts_and_measurements():
    evs = [evidence("ev_a", variables=("sea_surface_temperature_c",)),
           evidence("ev_b", source_id="incois", variables=("sea_surface_temperature_c",))]
    readings = [_reading(value=28.1, source_id="copernicus_marine", evidence_id="ev_a"),
                _reading(value=28.6, source_id="incois", evidence_id="ev_b")]
    out = evaluate(evs, readings=readings,
                   measurements=[{"variable": "sea_surface_temperature_c", "value": 28.1, "evidence_ids": ["ev_a"]}])
    assert out["overall"] == "warn"
    assert "ev_a" in out["checks"][2]["evidence_ids"]
    assert out["conflicts"] == [{
        "variable": "sea_surface_temperature_c",
        "values": [{"source_id": "copernicus_marine", "value": 28.1, "unit": "degC"},
                   {"source_id": "incois", "value": 28.6, "unit": "degC"}],
        "resolution": "flagged_not_resolved",
    }]
    assert contract_errors("QualityGateOutput", _gate_doc(out, out["checks"], out["overall"])) == []
