import json
import re

from app.schemas import Evidence, FinalResponse, Intent
from app.schemas import Warning as WarningItem
from app.i18n.translate import format_human_time, missing_labels, tr
from app.supervisor.intent_parser import to_ist_display

# Wind is the only value converted for display. A returns m/s (canonical).
# Both km/h and knots are shown (official Indian marine bulletins use both).
MS_TO_KMH = 3.6
MS_TO_KN = 1.943844


def insufficient(intent: Intent, lang: str) -> FinalResponse:
    if intent.missing:
        need = missing_labels(lang, intent.missing)
    else:
        need = tr(lang, "clearer_question")
    return FinalResponse(
        answer=tr(lang, "insufficient", need=need),
        language=lang,
        caveats=[tr(lang, "caveat_no_query")],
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


def _ocean_text(o: dict, lang: str = "en") -> list[str]:
    parts = []
    if "wave_height_m" in o:
        s = tr(lang, "waves", value=o['wave_height_m'])
        if "wave_period_s" in o:
            s += ", " + tr(lang, "period", value=o['wave_period_s'])
        parts.append(s)
    if "swell_height_m" in o:
        parts.append(tr(lang, "swell", value=o['swell_height_m']))
    if "current_speed_ms" in o:
        parts.append(tr(lang, "current", value=o['current_speed_ms']))
    if "sst_c" in o:
        parts.append(tr(lang, "sst", value=o['sst_c']))
    if "chlorophyll_mg_m3" in o:
        parts.append(tr(lang, "chlorophyll", value=o['chlorophyll_mg_m3']))
    return parts


def _weather_text(w: dict, lang: str = "en") -> list[str]:
    parts = []
    if "wind_speed_kmh" in w:
        parts.append(tr(lang, "wind", kmh=w['wind_speed_kmh'], kn=w['wind_speed_kn']))
    if "visibility_km" in w:
        parts.append(tr(lang, "visibility", value=w['visibility_km']))
    if "rain_mm_h" in w:
        parts.append(tr(lang, "rain", value=w['rain_mm_h']))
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


def _add_visible_reason_and_limits(caveats: list[str], res: dict) -> None:
    """C2 (approved 29 Dec 2026): show tool reason and limitations in chat caveats.

    Official warnings live in FinalResponse.warnings and are built before this
    helper runs; the chat renders that separate block first. Only strings from
    the tool result are added; nothing is invented or paraphrased.
    """
    if not isinstance(res, dict):
        return
    reason = res.get("reason")
    if isinstance(reason, str) and reason:
        _add_caveat(caveats, reason)
    limits = res.get("limitations", [])
    if isinstance(limits, list):
        for lim in limits:
            if isinstance(lim, str) and lim:
                _add_caveat(caveats, lim)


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
                caveats.append(tr(lang, "caveat_warning"))

    # 2. Evidence and honest caveats for each data source.
    for label_key, res in (("label_ocean", ocean), ("label_weather", weather)):
        label = tr(lang, label_key)
        if res is None:
            # Not planned for this intent (e.g. risk/pfz/route queries).
            continue
        if not isinstance(res, dict) or "error" in res:
            reason = res.get("error", "no response") if isinstance(res, dict) else "no response"
            caveats.append(tr(lang, "caveat_unavailable", label=label, reason=reason))
            continue
        status = res.get("status")
        if status == "insufficient_data":
            caveats.append(tr(lang, "caveat_insufficient", label=label,
                              reason=res.get("reason", "")).strip())
        elif status == "partial":
            caveats.append(tr(lang, "caveat_partial", label=label))
        elif status != "ok":
            caveats.append(tr(lang, "caveat_unexpected", label=label))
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
                caveats.append(tr(lang, "caveat_evidence", label_lower=label.lower()))
        if any((e.get("freshness") or {}).get("status") == "stale" for e in ev_list):
            caveats.append(tr(lang, "caveat_stale", label=label))
        elif any((e.get("freshness") or {}).get("status") == "aging" for e in ev_list):
            caveats.append(tr(lang, "caveat_aging", label=label))
        if any(e.get("is_fixture") for e in ev_list):
            caveats.append(tr(lang, "caveat_fixtures", label=label))

    # 3. Answer text built only from the facts.
    facts = build_facts(intent, ocean, weather)
    parts = (_ocean_text(facts["ocean"], lang) if facts["ocean"] else []) + \
            (_weather_text(facts["weather"], lang) if facts["weather"] else [])
    if parts:
        human_time = format_human_time(intent.time_ist) if lang == "en" else ""
        human = f" ({human_time})" if human_time else ""
        answer = tr(lang, "near_at", location=intent.location_name,
                    time=facts["time_ist"], human=human, parts="; ".join(parts))
    else:
        answer = tr(lang, "no_data", location=intent.location_name)

    caveats.append(tr(lang, "caveat_risk"))

    layers = [{"type": "marker", "name": intent.location_name,
               "lat": intent.lat, "lon": intent.lon}]
    if pfz is not None:
        # PFZ output (suitability for a bbox). The required wording is a caveat.
        layers.append({"type": "pfz",
                       "name": "PFZ suitability (suitability, not guarantee of fish presence)",
                       "data": pfz})
        _add_caveat(caveats, tr(lang, "caveat_pfz"))
        _add_visible_reason_and_limits(caveats, pfz)
    if route is not None:
        # Route output (A* path). The required wording is a caveat.
        layers.append({"type": "route",
                       "name": "Route (not a guaranteed safe route)",
                       "data": route})
        _add_caveat(caveats, tr(lang, "caveat_route"))
        _add_visible_reason_and_limits(caveats, route)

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
