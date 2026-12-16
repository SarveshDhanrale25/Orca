import json
import re

from app.schemas import Evidence, FinalResponse, Intent
from app.schemas import Warning as WarningItem
from app.supervisor.intent_parser import to_ist_display

# Wind is the only value converted for display. A returns m/s (canonical).
# Both km/h and knots are shown (official Indian marine bulletins use both).
MS_TO_KMH = 3.6
MS_TO_KN = 1.943844


def insufficient(intent: Intent, lang: str) -> FinalResponse:
    need = ", ".join(intent.missing) or "a clearer question"
    return FinalResponse(
        answer=f"I can't answer yet: I still need {need}. "
               f"Try: \"Marine conditions near Mumbai tomorrow 6 AM\".",
        language=lang,
        caveats=["No data was queried."],
    )


# ---------------- helpers ----------------

def _usable(res: dict) -> bool:
    """A tool result we may show numbers from: no error, status ok or partial."""
    return isinstance(res, dict) and "error" not in res and res.get("status") in ("ok", "partial")


def _r(value, nd: int):
    """Round for display. nd == 0 gives an int (e.g. 225 not 225.0)."""
    return int(round(value)) if nd == 0 else round(float(value), nd)


def _pick(group: dict, mapping: list[tuple[str, str, int]], factor: float = 1.0) -> dict:
    """mapping = (contract_name, display_name, decimals). Skips null / missing values."""
    out = {}
    for src, dst, nd in mapping:
        m = group.get(src)
        v = m.get("value") if isinstance(m, dict) else None
        if v is not None:
            out[dst] = _r(v, nd)
    return out


# ---------------- facts: the ONLY numbers the answer / narrator may use ----------------

def build_facts(intent: Intent, ocean: dict, weather: dict) -> dict:
    """Display-unit numbers taken from A's tool results. Used for the template answer,
    the narrator prompt and the number guard, so all three always agree."""
    o: dict = {}
    if _usable(ocean):
        o = _pick(ocean.get("conditions", {}), [
            ("wave_height_m", "wave_height_m", 1),
            ("wave_period_s", "wave_period_s", 1),
            ("wave_direction_deg", "wave_direction_deg", 0),
            ("swell_height_m", "swell_height_m", 1),
            ("current_speed_ms", "current_speed_ms", 2),
            ("current_direction_deg", "current_direction_deg", 0),
            ("sea_surface_temperature_c", "sst_c", 1),
            ("chlorophyll_mg_m3", "chlorophyll_mg_m3", 2),
        ])

    w: dict = {}
    if _usable(weather):
        h = weather.get("hazards", {})
        for src, base in (("wind_speed_ms", "wind_speed"), ("wind_gust_ms", "wind_gust")):
            m = h.get(src)
            if isinstance(m, dict) and m.get("value") is not None:
                w[f"{base}_kmh"] = round(float(m["value"]) * MS_TO_KMH, 1)
                w[f"{base}_kn"] = round(float(m["value"]) * MS_TO_KN, 1)
        w.update(_pick(h, [
            ("wind_direction_deg", "wind_direction_deg", 0),
            ("rain_rate_mm_h", "rain_mm_h", 1),
            ("visibility_km", "visibility_km", 1),
        ]))

    return {
        "location": intent.location_name,
        "time_ist": to_ist_display(intent.time_ist),
        "ocean": o or None,
        "weather": w or None,
    }


def _ocean_text(o: dict) -> list[str]:
    parts = []
    if "wave_height_m" in o:
        s = f"waves {o['wave_height_m']} m"
        if "wave_period_s" in o:
            s += f", period {o['wave_period_s']} s"
        parts.append(s)
    if "swell_height_m" in o:
        parts.append(f"swell {o['swell_height_m']} m")
    if "current_speed_ms" in o:
        parts.append(f"current {o['current_speed_ms']} m/s")
    if "sst_c" in o:
        parts.append(f"sea surface temperature {o['sst_c']} °C")
    if "chlorophyll_mg_m3" in o:
        parts.append(f"chlorophyll {o['chlorophyll_mg_m3']} mg/m3")
    return parts


def _weather_text(w: dict) -> list[str]:
    parts = []
    if "wind_speed_kmh" in w:
        parts.append(f"wind {w['wind_speed_kmh']} km/h ({w['wind_speed_kn']} knots)")
    if "visibility_km" in w:
        parts.append(f"visibility {w['visibility_km']} km")
    if "rain_mm_h" in w:
        parts.append(f"rain {w['rain_mm_h']} mm/h")
    return parts


# ---------------- evidence: A's rich object -> UI object ----------------

def to_ui_evidence(e: dict) -> Evidence:
    cov = e.get("coverage", {}) or {}
    cov_text = cov.get("status")
    if cov_text and cov.get("note"):
        cov_text = f"{cov_text}: {cov['note']}"
    return Evidence(
        evidence_id=e.get("evidence_id"),
        source=(e.get("source") or {}).get("name", "unknown source"),
        timestamp=e["valid_at"],
        freshness=(e.get("freshness") or {}).get("status", "unknown"),
        is_fixture=bool(e.get("is_fixture", False)),
        coverage=cov_text,
        confidence=e.get("confidence"),
        reason=e.get("reason"),
    )


def _to_warning(w: dict) -> WarningItem:
    return WarningItem(source=w["issuer"], text=w["headline"],
                       severity=w.get("severity"), issued_at=w.get("valid_from"))


# ---------------- assemble ----------------

def _add_caveat(caveats: list[str], text: str) -> None:
    """Append a caveat unless it is already there."""
    if text not in caveats:
        caveats.append(text)


def assemble(intent: Intent, ocean: dict, weather: dict, lang: str,
              risk: dict | None = None, pfz: dict | None = None,
              route: dict | None = None) -> FinalResponse:
    """Builds the final response from tool results only. Template text, no LLM."""
    caveats: list[str] = []
    evidence: list[Evidence] = []
    warnings: list[WarningItem] = []
    seen_ev: set[str] = set()

    # 1. Official warnings come first, straight from the weather tool.
    if _usable(weather):
        for w in weather.get("active_warnings", []):
            try:
                warnings.append(_to_warning(w))
            except KeyError:
                caveats.append("A warning could not be displayed; check IMD/INCOIS directly.")

    # 2. Evidence and honest caveats for each data source.
    for label, res in (("Ocean data", ocean), ("Weather data", weather)):
        if res is None:
            # Not planned for this intent (e.g. risk/pfz/route queries).
            continue
        if not isinstance(res, dict) or "error" in res:
            reason = res.get("error", "no response") if isinstance(res, dict) else "no response"
            caveats.append(f"{label} is unavailable right now ({reason}).")
            continue
        status = res.get("status")
        if status == "insufficient_data":
            caveats.append(f"{label}: not enough data for this place and time. {res.get('reason', '')}".strip())
        elif status == "partial":
            caveats.append(f"{label} is only partly available.")
        elif status != "ok":
            caveats.append(f"{label} returned an unexpected result.")
            continue

        for lim in res.get("limitations", []):
            if lim not in caveats:
                caveats.append(lim)

        ev_list = res.get("evidence", [])
        for e in ev_list:
            if e.get("evidence_id") in seen_ev:
                continue
            seen_ev.add(e.get("evidence_id"))
            try:
                evidence.append(to_ui_evidence(e))
            except (KeyError, ValueError):
                caveats.append(f"Some {label.lower()} evidence could not be displayed.")
        if any((e.get("freshness") or {}).get("status") == "stale" for e in ev_list):
            caveats.append(f"{label} is stale.")
        elif any((e.get("freshness") or {}).get("status") == "aging" for e in ev_list):
            caveats.append(f"{label} is getting old.")
        if any(e.get("is_fixture") for e in ev_list):
            caveats.append(f"{label} comes from demo fixtures, not live data.")

    # 3. Answer text built only from the facts.
    facts = build_facts(intent, ocean, weather)
    parts = (_ocean_text(facts["ocean"]) if facts["ocean"] else []) + \
            (_weather_text(facts["weather"]) if facts["weather"] else [])
    if parts:
        answer = f"Near {intent.location_name} at {facts['time_ist']}: " + "; ".join(parts) + "."
    else:
        answer = f"No data is available for {intent.location_name} at that time."

    caveats.append("Risk models are proposed and require validation.")

    layers = [{"type": "marker", "name": intent.location_name,
               "lat": intent.lat, "lon": intent.lon}]
    if pfz is not None:
        # PFZ output (suitability for a bbox). The required wording is a caveat.
        layers.append({"type": "pfz",
                       "name": "PFZ suitability (suitability, not guarantee of fish presence)",
                       "data": pfz})
        _add_caveat(caveats, "PFZ is suitability, not guarantee of fish presence.")
    if route is not None:
        # Route output (A* path). The required wording is a caveat.
        layers.append({"type": "route",
                       "name": "Route (not a guaranteed safe route)",
                       "data": route})
        _add_caveat(caveats, "Routes are not a guaranteed safe route.")

    resp_kwargs = dict(answer=answer, language=lang, warnings=warnings,
                       map_layers=layers, evidence=evidence, caveats=caveats)
    if risk is not None:
        # risk is the compute_risk tool result (level, score, contributing
        # factors, official-warning override). It is passed through as-is;
        # no number is invented here.
        resp_kwargs["risk"] = risk
    return FinalResponse(**resp_kwargs)


# ---------------- Number guard (used by the narrator) ----------------

def numbers_in(text: str) -> set[float]:
    """All numbers in a string, normalised so 1.20 and 1.2 are equal."""
    return {float(x) for x in re.findall(r"\d+(?:\.\d+)?", text)}


def passes_number_guard(llm_text: str, tool_outputs: list[dict]) -> bool:
    """True only if every number in llm_text also appears in the allowed facts."""
    allowed = numbers_in(json.dumps(tool_outputs, ensure_ascii=False))
    return numbers_in(llm_text) <= allowed
