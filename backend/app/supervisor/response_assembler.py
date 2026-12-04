import re
from app.schemas import FinalResponse, Intent, Warning, Evidence

def insufficient(intent: Intent, lang: str) -> FinalResponse:
    need = ", ".join(intent.missing) or "a clearer question"
    return FinalResponse(
        answer=f"I can't answer yet: I still need {need}. "
               f"Try: \"Marine conditions near Mumbai tomorrow 6 AM\".",
        language=lang, caveats=["No data was queried."])

def assemble(intent: Intent, ocean: dict, weather: dict, lang: str) -> FinalResponse:
    caveats, evidence, warnings = [], [], []

    # 1. Official warnings FIRST
    for w in weather.get("warnings", []):
        warnings.append(Warning(**w))

    # 2. Collect evidence, flag failures honestly
    for name, res in (("ocean data", ocean), ("weather data", weather)):
        if "error" in res:
            caveats.append(f"{name.capitalize()} is unavailable right now ({res['error']}).")
        else:
            evidence += [Evidence(**e) for e in res.get("evidence", [])]
            if any(e["freshness"] == "stale" for e in res.get("evidence", [])):
                caveats.append(f"{name.capitalize()} is stale.")
            if any(e["freshness"] == "fixture" for e in res.get("evidence", [])):
                caveats.append(f"{name.capitalize()} comes from demo fixtures, not live data.")

    # 3. Answer text built only from tool values
    o, w = ocean.get("values"), weather.get("values")
    parts = []
    if o:
        parts.append(f"Waves {o['wave_height_m']} m, swell period {o['swell_period_s']} s, "
                     f"current {o['current_speed_ms']} m/s, sea surface temperature {o['sst_c']} °C")
    if w:
        parts.append(f"wind {w['wind_speed_kmh']} km/h, visibility {w['visibility_km']} km")
    answer = (f"Near {intent.location_name} at {intent.time_utc} (UTC): " + "; ".join(parts) + "."
              if parts else f"No data is available for {intent.location_name} at that time.")

    caveats.append("Risk models are proposed and require validation.")
    layers = [{"type": "marker", "name": intent.location_name, "lat": intent.lat, "lon": intent.lon}]
    return FinalResponse(answer=answer, language=lang, warnings=warnings,
                         map_layers=layers, evidence=evidence, caveats=caveats)

# ---- Use this when you add LLM-written phrasing in Phase 2 ----
def numbers_in(text: str) -> set[str]:
    return set(re.findall(r"\d+(?:\.\d+)?", text))

def passes_number_guard(llm_text: str, tool_outputs: list[dict]) -> bool:
    allowed = numbers_in(str(tool_outputs))
    return numbers_in(llm_text) <= allowed     # reject if the LLM introduced any new number