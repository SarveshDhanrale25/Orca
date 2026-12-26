from app.connectors.open_meteo_connector import OpenMeteoConnector
from app.connectors.sachet_connector import SachetConnector
from app.tools.common import check_point, envelope, log, meas

_UNITS = {"wind_speed_ms": "m/s", "wind_gust_ms": "m/s", "wind_direction_deg": "deg",
          "rain_rate_mm_h": "mm/h", "visibility_km": "km"}

_WARNINGS_NOT_CHECKED = ("Official IMD/INCOIS warnings could not be confirmed, so an empty warning list "
                         "does not mean there are none.")


def get_weather_hazards(lat, lon, time) -> dict:
    """Wind/rain/visibility from Open-Meteo plus official warnings from SACHET.
    Official warnings are safety-critical: they are returned even when the weather values are missing."""
    inputs = {"lat": lat, "lon": lon, "time": time}
    f = "get_weather_hazards"
    empty = {k: meas(None, u, []) for k, u in _UNITS.items()}
    lat, lon, when, err = check_point(lat, lon, time)
    if err:
        return envelope(f, "error", inputs, [], err, hazards=empty, active_warnings=[])
    try:
        wx = OpenMeteoConnector().sample(lat, lon, when)
        wn = SachetConnector().sample(lat, lon, when)
    except Exception as e:
        log.exception("get_weather_hazards failed")
        return envelope(f, "error", inputs, [], f"Weather data could not be read ({type(e).__name__}).",
                        hazards=empty, active_warnings=[])

    curated_evidence = list(wn.extra_evidence)
    evidence = [e for e in (wx.evidence, wn.evidence) if e] + curated_evidence
    notes = wx.notes + wn.notes
    if wx.available:
        hazards = {k: meas(wx.values.get(k), u, [wx.evidence["evidence_id"]]) for k, u in _UNITS.items()}
        notes = ["Model forecast values, not observations."] + notes
    else:
        hazards = empty
    if not wn.checked:
        notes = notes + ([_WARNINGS_NOT_CHECKED] if _WARNINGS_NOT_CHECKED not in notes else [])

    if not wx.available and wn.evidence is None and not curated_evidence:
        status, reason = "insufficient_data", "No weather data or warning list matched the request."
    elif wx.available and wn.checked:
        status = "ok"
        reason = (f"Weather hazards at {lat:.2f}N {lon:.2f}E from an Open-Meteo forecast and the SACHET warning list"
                  + (" plus a curated IMD fishermen bulletin." if curated_evidence else "."))
    else:
        status = "partial"
        reason = (f"Weather hazards at {lat:.2f}N {lon:.2f}E: " +
                  ("forecast values available, " if wx.available else "no forecast values, ") +
                  ("official warnings checked." if wn.checked else "official warnings not confirmed."))
    return envelope(f, status, inputs, evidence, reason, notes, hazards=hazards, active_warnings=wn.alerts)
