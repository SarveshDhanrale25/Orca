"""Tests for the pure risk engine.

Why these matter: the risk level is shown to fishermen as a safety indicator.
Every official band edge, the missing-data rule and the warning precedence must
behave exactly as Gate A approved, with no clock, no randomness and no mutation.
"""
import copy
from pathlib import Path

import pytest
import yaml

from app.engines.risk_engine import compute, level_for_score

ROOT = Path(__file__).resolve().parents[4]
RULES = ROOT / "backend" / "app" / "engines" / "rules"
EV = "ev_risk_test_0001"


@pytest.fixture(scope="module")
def rules() -> dict:
    thresholds = yaml.safe_load((RULES / "risk_thresholds.yaml").read_text(encoding="utf-8"))
    precedence = yaml.safe_load((RULES / "warning_precedence.yaml").read_text(encoding="utf-8"))
    return {**thresholds, "warning_precedence": precedence}


def meas(value, unit: str = "m", evidence_id: str = EV) -> dict:
    return {"value": value, "unit": unit, "evidence_ids": [evidence_id]}


def cond(wave=None, swell=None) -> dict:
    out = {}
    if wave is not None:
        out["wave_height_m"] = meas(wave, "m")
    if swell is not None:
        out["swell_height_m"] = meas(swell, "m")
    return out


def haz(wind=None) -> dict:
    return {} if wind is None else {"wind_speed_ms": meas(wind, "m/s")}


def warning(severity="warning", warning_id="imd_risk_test_1",
            valid_from="2026-12-06T00:00:00+05:30") -> dict:
    return {"warning_id": warning_id, "severity": severity,
            "valid_from": valid_from, "valid_to": "2026-12-08T00:00:00+05:30"}


def run(wave=None, swell=None, wind=None, warnings=None, rules=None) -> dict:
    return compute(cond(wave, swell), haz(wind), warnings or [], rules or RULES)


# ---------- 1. every wave band edge ----------

@pytest.mark.parametrize("value,points,level", [
    (0.0, 0, "low"),
    (1.25, 0, "low"),          # WMO: the exact upper bound belongs to the lower class
    (1.2501, 25, "moderate"),
    (2.5, 25, "moderate"),
    (2.5001, 50, "high"),
    (4.0, 50, "high"),         # WMO: 4 m is still "rough"
    (4.0001, 75, "severe"),    # Gate A change: >4 m is severe
    (10.0, 75, "severe"),
])
def test_wave_band_edges(rules, value, points, level):
    """Each wave-height band edge maps to the approved WMO policy (protects the boundary rule)."""
    out = run(wave=value, rules=rules)
    assert out["risk_score"] == points
    assert out["risk_level"] == level
    assert len(out["factors"]) == 1
    f = out["factors"][0]
    assert f["factor"] == "wave_height_m"
    assert f["measurement"] == meas(value, "m")
    assert f["points"] == points
    assert "Wave height" in f["reason"] and level in f["reason"]
    assert str(points) in f["threshold_text"]


def test_factor_measurement_keeps_original_value_unit_and_evidence(rules):
    """Factor output preserves the original measurement and evidence ids (traceability for the jury)."""
    out = run(wave=3.1, rules=rules)
    assert out["factors"][0]["measurement"] == meas(3.1, "m")
    assert out["factors"][0]["measurement"]["evidence_ids"] == [EV]


# ---------- 2. swell bands and wind edges/conversion ----------

@pytest.mark.parametrize("value,points,level", [
    (2.0, 0, "low"),
    (2.0001, 25, "moderate"),
    (4.0, 25, "moderate"),
    (4.0001, 50, "high"),
    (8.0, 50, "high"),
])
def test_swell_band_edges(rules, value, points, level):
    """Each swell-height band edge maps to the approved WMO swell classes."""
    out = run(swell=value, rules=rules)
    assert out["risk_score"] == points and out["risk_level"] == level
    assert out["factors"][0]["factor"] == "swell_height_m"


@pytest.mark.parametrize("value,points,level", [
    (8.7455, 0, "low"),
    (8.745556, 25, "moderate"),
    (14.404444, 50, "high"),
    (17.491111, 75, "severe"),
])
def test_wind_band_edges_in_metres_per_second(rules, value, points, level):
    """Gate A's listed m/s edges, including 6-decimal boundary notation."""
    out = run(wind=value, rules=rules)
    assert out["risk_score"] == points and out["risk_level"] == level
    f = out["factors"][0]
    assert f["factor"] == "wind_speed_ms"
    assert f["measurement"] == meas(value, "m/s")


@pytest.mark.parametrize("value,level", [
    (17 * 1852 / 3600, "moderate"),   # exact 17 kt is already a depression
    (28 * 1852 / 3600, "high"),       # exact 28 kt is a deep depression
    (34 * 1852 / 3600, "severe"),     # exact 34 kt is a cyclonic storm
])
def test_wind_exact_conversion_boundaries_are_lower_inclusive(rules, value, level):
    """Exact 17/28/34 kt boundaries are inclusive as IMD defines them."""
    assert run(wind=value, rules=rules)["risk_level"] == level


@pytest.mark.parametrize("value,level", [
    (17 * 1852 / 3600 - 0.001, "low"),
    (28 * 1852 / 3600 - 0.001, "moderate"),
    (34 * 1852 / 3600 - 0.001, "high"),
])
def test_wind_just_below_a_boundary_stays_in_the_lower_band(rules, value, level):
    """Values just under a wind boundary stay in the lower band (no premature escalation)."""
    assert run(wind=value, rules=rules)["risk_level"] == level


def test_wind_conversion_is_metres_per_second_times_3600_over_1852(rules):
    """The displayed knots must be m/s x 3600/1852, with the original m/s measurement kept."""
    value = 10.0
    out = run(wind=value, rules=rules)
    f = out["factors"][0]
    assert f["measurement"]["unit"] == "m/s" and f["measurement"]["value"] == value
    assert "19.4384 kt" in f["reason"]               # 10 * 3600/1852
    assert rules["factors"]["wind_speed_kt"]["factor"] == pytest.approx(3600 / 1852, rel=0, abs=1e-12)


# ---------- 3. max-of-points and score-to-level boundaries ----------

def test_max_of_points_never_lets_calm_factors_dilute_a_hazard(rules):
    """A calm factor must not lower the risk driven by a rough one (max-of-points)."""
    out = run(wave=4.5, swell=0.5, wind=1.0, rules=rules)
    assert out["risk_score"] == 75 and out["risk_level"] == "severe"
    assert {f["factor"]: f["points"] for f in out["factors"]} == {
        "wave_height_m": 75, "swell_height_m": 0, "wind_speed_ms": 0}


def test_moderate_and_severe_combinations(rules):
    """Combining moderate/severe factors follows the approved max-of-points rule."""
    assert run(wave=2.0, swell=3.0, wind=5.0, rules=rules)["risk_level"] == "moderate"
    assert run(wave=3.0, swell=4.0, wind=18.0, rules=rules)["risk_level"] == "severe"


@pytest.mark.parametrize("score,level", [
    (0, "low"), (24, "low"), (25, "moderate"), (49, "moderate"),
    (50, "high"), (74, "high"), (75, "severe"), (100, "severe"),
])
def test_level_from_score_bands(rules, score, level):
    """Score-to-level thresholds and the None-in/None-out rule are exact."""
    assert level_for_score(score, rules) == level
    assert level_for_score(None, rules) is None


# ---------- 4. warning precedence matrix ----------

MODEL_CASES = [("low", 0.5, 0), ("moderate", 2.0, 25), ("high", 3.0, 50), ("severe", 5.0, 75)]
EXPECTED = {
    "advisory": {"low": "low", "moderate": "moderate", "high": "high", "severe": "severe"},
    "watch": {"low": "low", "moderate": "moderate", "high": "high", "severe": "severe"},
    "warning": {"low": "high", "moderate": "high", "high": "high", "severe": "severe"},
    "severe_warning": {"low": "severe", "moderate": "severe", "high": "severe", "severe": "severe"},
}


@pytest.mark.parametrize("severity", list(EXPECTED))
@pytest.mark.parametrize("model_level,wave,model_score", MODEL_CASES)
def test_warning_precedence_matrix(rules, severity, model_level, wave, model_score):
    """Every severity x model-level combination obeys the approved raise-only warning precedence."""
    w = warning(severity, f"imd_{severity}")
    out = run(wave=wave, warnings=[w], rules=rules)
    expected_level = EXPECTED[severity][model_level]
    expected_applied = expected_level != model_level
    assert out["risk_level"] == expected_level
    assert out["risk_score"] == max(model_score, {"high": 50, "severe": 75}.get(expected_level, 0))
    override = out["official_warning_override"]
    assert override["applied"] is expected_applied
    if expected_applied:
        assert override["warning_id"] == f"imd_{severity}"
        assert override["model_level_before_override"] == model_level
    else:
        assert override["warning_id"] is None
        assert override["model_level_before_override"] is None


def test_malformed_or_unknown_severity_warnings_become_limitations(rules):
    """A malformed or unknown-severity warning is disclosed, never silently dropped (F1a)."""
    bad = ["not-a-dict",
           {"warning_id": "w_bad", "severity": "catastrophic"},
           {"warning_id": "w_missing"}]
    out = run(wave=0.5, warnings=bad, rules=rules)
    assert out["risk_level"] == "low"
    assert out["official_warning_override"]["applied"] is False
    text = " ".join(out["limitations"])
    assert "Warning entry 1 is malformed and was not applied." in text
    assert "Warning w_bad has an unknown or missing severity 'catastrophic'" in text
    assert "Warning w_missing has an unknown or missing severity None" in text


def test_malformed_warning_limitation_survives_the_no_factor_result(rules):
    """Even with no scored factor, a malformed warning is disclosed in limitations."""
    out = run(warnings=[{"warning_id": "w_nf", "severity": "catastrophic"}], rules=rules)
    assert out["risk_level"] is None and out["risk_score"] is None
    assert any("w_nf" in x and "unknown or missing severity" in x for x in out["limitations"])


def test_known_watch_warning_is_context_only_without_a_warning_limitation(rules):
    """A known watch/advisory severity is valid context, not an error (Gate A A5)."""
    out = run(wave=0.5, warnings=[warning("watch", "w_watch")], rules=rules)
    assert out["risk_level"] == "low"
    assert out["official_warning_override"]["applied"] is False
    assert not any("Warning" in x and "not applied" in x for x in out["limitations"])


@pytest.mark.parametrize("mutate", [
    lambda r: r.pop("warning_precedence"),
    lambda r: r.__setitem__("warning_precedence", None),
    lambda r: r.__setitem__("warning_precedence", {}),
    lambda r: r.__setitem__("warning_precedence", {"precedence": {}}),
    lambda r: r.__setitem__("warning_precedence", {"precedence": {"warning": {"min_level": "high"}}}),
])
def test_missing_or_malformed_warning_precedence_raises(rules, mutate):
    """Missing/empty/malformed precedence fails closed instead of silently disabling warnings (F1a)."""
    bad = copy.deepcopy(rules)
    mutate(bad)
    with pytest.raises(ValueError):
        compute(cond(0.5), {}, [], bad)       # scored factor present
    with pytest.raises(ValueError):
        compute({}, {}, [], bad)              # no scored factor: still fail closed


def test_highest_severity_wins_and_ties_are_deterministic(rules):
    """The strongest warning wins and ties resolve deterministically by time then id."""
    low = run(wave=0.5, rules=rules)
    assert low["official_warning_override"]["applied"] is False

    severe = warning("severe_warning", "imd_severe", "2026-12-06T00:00:00+05:30")
    warn_late = warning("warning", "imd_warning_late", "2026-12-07T00:00:00+05:30")
    out = run(wave=0.5, warnings=[warn_late, severe], rules=rules)
    assert out["risk_level"] == "severe" and out["official_warning_override"]["warning_id"] == "imd_severe"

    # Same severity -> latest valid_from wins, independent of list order.
    early = warning("warning", "imd_early", "2026-12-05T00:00:00+05:30")
    late = warning("warning", "imd_late", "2026-12-07T00:00:00+05:30")
    a = run(wave=0.5, warnings=[early, late], rules=rules)
    b = run(wave=0.5, warnings=[late, early], rules=rules)
    assert a["official_warning_override"]["warning_id"] == "imd_late"
    assert b == a


# ---------- 5. missing/null factors, zero is valid, unscored disclosures ----------

def test_all_factors_missing_gives_nulls_not_zero(rules):
    """No usable factor gives null risk and discloses missing/unscored variables (never zero)."""
    out = run(rules=rules)
    assert out["risk_level"] is None and out["risk_score"] is None and out["factors"] == []
    assert out["official_warning_override"] == {
        "applied": False, "warning_id": None, "model_level_before_override": None}
    text = " ".join(out["limitations"])
    for name in ("wave_height_m", "swell_height_m", "wind_speed_ms"):
        assert f"{name} is not available and was not scored." in text
    for name in ("wave_period_s", "wind_gust_ms", "visibility_km", "rain_rate_mm_h", "current_speed_ms"):
        assert f"{name} is not scored: no official threshold adopted." in text


def test_active_warning_does_not_invent_a_level_when_no_factor_is_usable(rules):
    """An active warning must not manufacture a model level when no factor is usable (Gate A6)."""
    out = run(warnings=[warning("severe_warning")], rules=rules)
    assert out["risk_level"] is None and out["risk_score"] is None
    assert out["official_warning_override"]["applied"] is False
    assert out["official_warning_override"]["warning_id"] is None


def test_one_missing_factor_is_disclosed_and_zero_is_a_real_value(rules):
    """A missing factor is disclosed while 0.0 is accepted as a real measured value."""
    out = run(wave=0.0, wind=0.0, rules=rules)
    assert out["risk_level"] == "low" and out["risk_score"] == 0
    assert {f["factor"] for f in out["factors"]} == {"wave_height_m", "wind_speed_ms"}
    assert "swell_height_m is not available and was not scored." in out["limitations"]


def test_invalid_negative_and_wrong_unit_are_not_scored(rules):
    """Negative values and wrong units are refused rather than silently scored low."""
    conditions = {"wave_height_m": meas(-1.0, "m")}
    hazards = {"wind_speed_ms": meas(5.0, "km/h")}
    out = compute(conditions, hazards, [], rules)
    assert out["factors"] == [] and out["risk_level"] is None
    text = " ".join(out["limitations"])
    assert "negative" in text and "unit" in text


# ---------- 6. determinism and input immutability ----------

def test_determinism_and_no_input_mutation(rules):
    """Identical inputs give identical output and caller dictionaries are never mutated."""
    conditions = cond(3.0, 1.0)
    hazards = haz(18.0)
    warnings = [warning("severe_warning", "imd_deterministic")]
    before = copy.deepcopy((conditions, hazards, warnings, rules))
    first = compute(conditions, hazards, warnings, rules)
    second = compute(conditions, hazards, warnings, rules)
    assert first == second
    assert (conditions, hazards, warnings, rules) == before


# ---------- 7. YAML rules and docs/risk_model.md stay in sync ----------

def test_yaml_rules_and_risk_doc_are_consistent(rules):
    """If a threshold changes in YAML, the graded risk document must change too."""
    doc = (ROOT / "docs" / "risk_model.md").read_text(encoding="utf-8")
    raw_thresholds = (RULES / "risk_thresholds.yaml").read_text(encoding="utf-8")
    raw_precedence = (RULES / "warning_precedence.yaml").read_text(encoding="utf-8")

    assert "PROPOSED" in raw_thresholds and "PROPOSED" in raw_precedence
    for url in ("https://community.wmo.int/node/36226",
                "https://nwp.imd.gov.in/mme/fdp-bob/Terms_Terminologies_17Sep2026.pdf",
                "https://mausam.imd.gov.in/imd_latest/contents/pdf/cyclone_sop.pdf",
                "https://internal.imd.gov.in/press_release/20261114_pr_5489.pdf"):
        assert url in raw_thresholds
    assert rules["model_label"] in doc

    for factor_key, spec in rules["factors"].items():
        bounds = spec["bounds"]
        for band in spec["bands"]:
            row = (f"| `{factor_key}` | `{bounds}` | {band['text']} | "
                   f"{band['level']} | {band['points']} |")
            assert row in doc, f"risk_model.md is missing YAML band row: {row}"
        if spec.get("source_variable"):
            assert f"`{spec['source_variable']}`" in doc
    assert "1.9438444924406" in doc and "3600/1852" in doc

    for severity, rule in rules["warning_precedence"]["precedence"].items():
        if rule["min_level"] is None:
            row = f"| `{severity}` | none (context only) | — |"
        else:
            row = f"| `{severity}` | {rule['min_level']} | {rule['min_score']} |"
        assert row in doc, f"risk_model.md is missing precedence row: {row}"

    for name in rules["unscored"]:
        assert f"`{name}`" in doc
    # The doc records the approved Gate A change and the rejected/unused source.
    assert "> 4.0 m" in doc and "secondary" in doc.lower() and "HTTP 404" in doc
