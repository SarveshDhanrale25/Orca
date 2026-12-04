import json
import re

from app.schemas import Evidence, FinalResponse, Intent
from app.schemas import Warning as WarningItem
from app.supervisor.intent_parser import to_ist_display


def insufficient(intent: Intent, lang: str) -> FinalResponse:
    need = ", ".join(intent.missing) or "a clearer question"
    return FinalResponse(
        answer=f"I can't answer yet: I still need {need}. "
               f"Try: \"Marine conditions near Mumbai tomorrow 6 AM\".",
        language=lang,
        caveats=["No data was queried."],
    )


def assemble(intent: Intent, ocean: dict, weather: dict, lang: str) -> FinalResponse:
    """Builds the final response from tool results only. Template text, no LLM."""
    caveats: list[str] = []
    evidence: list[Evidence] = []
    warnings: list[WarningItem] = []

    # 1. Official warnings come first, straight from the weather tool.
    for w in weather.get("warnings", []):
        warnings.append(WarningItem(**w))

    # 2. Evidence and honest caveats for each data source.
    for label, res in (("Ocean data", ocean), ("Weather data", weather)):
        if "error" in res:
            caveats.append(f"{label} is unavailable right now ({res['error']}).")
            continue
        ev_list = res.get("evidence", [])
        evidence += [Evidence(**e) for e in ev_list]
        if any(e.get("freshness") == "stale" for e in ev_list):
            caveats.append(f"{label} is stale.")
        if any(e.get("freshness") == "fixture" for e in ev_list):
            caveats.append(f"{label} comes from demo fixtures, not live data.")

    # 3. Answer text built only from tool values.
    o, w = ocean.get("values"), weather.get("values")
    parts: list[str] = []
    if o:
        parts.append(
            f"waves {o['wave_height_m']} m, swell period {o['swell_period_s']} s, "
            f"current {o['current_speed_ms']} m/s, sea surface temperature {o['sst_c']} °C"
        )
    if w:
        parts.append(f"wind {w['wind_speed_kmh']} km/h, visibility {w['visibility_km']} km")

    if parts:
        answer = f"Near {intent.location_name} at {to_ist_display(intent.time_utc)}: " \
                 + "; ".join(parts) + "."
    else:
        answer = f"No data is available for {intent.location_name} at that time."

    caveats.append("Risk models are proposed and require validation.")

    layers = [{"type": "marker", "name": intent.location_name,
               "lat": intent.lat, "lon": intent.lon}]

    return FinalResponse(
        answer=answer, language=lang, warnings=warnings,
        map_layers=layers, evidence=evidence, caveats=caveats,
    )


# ---------------- Number guard (used by the narrator) ----------------

def numbers_in(text: str) -> set[float]:
    """All numbers in a string, normalised so 1.20 and 1.2 are equal."""
    return {float(x) for x in re.findall(r"\d+(?:\.\d+)?", text)}


def passes_number_guard(llm_text: str, tool_outputs: list[dict]) -> bool:
    """True only if every number in llm_text also appears in the tool outputs."""
    allowed = numbers_in(json.dumps(tool_outputs, ensure_ascii=False))
    return numbers_in(llm_text) <= allowed