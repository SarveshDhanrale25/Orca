from app.connectors.open_meteo_connector import OpenMeteoConnector
from app.tools.common import check_point, envelope, log, meas

_UNITS = {"wind_speed_ms": "m/s", "wind_gust_ms": "m/s", "wind_direction_deg": "deg",
          "rain_rate_mm_h": "mm/h", "visibility_km": "km"}

# Until the IMD/SACHET warning connector exists, an empty list must NOT be read as "no warnings".
_WARNINGS_NOT_CHECKED = ("Official IMD/INCOIS warnings are not checked yet, so an empty warning list "
                         "does not mean there are none.")


def get_weather_hazards(lat, lon, time) -> dict:
    inputs = {"lat": lat, "lon": lon, "time": time}
    f = "get_weather_hazards"
    empty = {k: meas(None, u, []) for k, u in _UNITS.items()}
    lat, lon, when, err = check_point(lat, lon, time)
    if err:
        return envelope(f, "error", inputs, [], err, hazards=empty, active_warnings=[])
    try:
        s = OpenMeteoConnector().sample(lat, lon, when)
    except Exception as e:
        log.exception("get_weather_hazards failed")
        return envelope(f, "error", inputs, [], f"Weather data could not be read ({type(e).__name__}).",
                        hazards=empty, active_warnings=[])
    if not s.available:
        return envelope(f, "insufficient_data", inputs, [], "No weather grid point or time step matched the request.",
                        s.notes + [_WARNINGS_NOT_CHECKED], hazards=empty, active_warnings=[])
    ev_id = s.evidence["evidence_id"]
    hazards = {k: meas(s.values.get(k), u, [ev_id]) for k, u in _UNITS.items()}
    return envelope(f, "partial", inputs, [s.evidence],
                    f"Weather hazards at {lat:.2f}N {lon:.2f}E from an Open-Meteo model forecast.",
                    ["Model forecast values, not observations.", _WARNINGS_NOT_CHECKED] + s.notes,
                    hazards=hazards, active_warnings=[])
