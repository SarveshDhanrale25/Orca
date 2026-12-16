from app.connectors.copernicus_marine_connector import CopernicusMarineConnector
from app.tools.common import check_point, envelope, log, meas

_UNITS = {"wave_height_m": "m", "wave_period_s": "s", "wave_direction_deg": "deg", "swell_height_m": "m",
          "current_speed_ms": "m/s", "current_direction_deg": "deg", "sea_surface_temperature_c": "degC",
          "chlorophyll_mg_m3": "mg/m3"}
_GROUPS = ("waves", "physics", "chlorophyll")


def get_ocean_conditions(lat, lon, time) -> dict:
    inputs = {"lat": lat, "lon": lon, "time": time}
    f = "get_ocean_conditions"
    lat, lon, when, err = check_point(lat, lon, time)
    if err:
        return envelope(f, "error", inputs, [], err,
                        conditions={k: meas(None, u, []) for k, u in _UNITS.items()})
    try:
        cm = CopernicusMarineConnector()
        groups = [cm.sample(k, lat, lon, when) for k in _GROUPS]
    except Exception as e:                                  # never let a data problem crash the chat
        log.exception("get_ocean_conditions failed")
        return envelope(f, "error", inputs, [], f"Ocean data could not be read ({type(e).__name__}).",
                        conditions={k: meas(None, u, []) for k, u in _UNITS.items()})

    cond, evidence, notes = {}, [], []
    for g in groups:
        notes += g.notes
        if g.evidence:
            evidence.append(g.evidence)
    ev_of = {g.key: [g.evidence["evidence_id"]] for g in groups if g.evidence}
    owner = {"wave_height_m": "waves", "wave_period_s": "waves", "wave_direction_deg": "waves",
             "swell_height_m": "waves", "current_speed_ms": "physics", "current_direction_deg": "physics",
             "sea_surface_temperature_c": "physics", "chlorophyll_mg_m3": "chlorophyll"}
    by_key = {g.key: g for g in groups}
    for name, unit in _UNITS.items():
        g = by_key[owner[name]]
        cond[name] = meas(g.values.get(name), unit, ev_of.get(g.key, []))

    have = sum(1 for m in cond.values() if m["value"] is not None)
    status = "ok" if have == len(_UNITS) else ("insufficient_data" if have == 0 else "partial")
    reason = (f"Ocean conditions at {lat:.2f}N {lon:.2f}E from Copernicus Marine model forecasts."
              if have else "No ocean grid cell or time step matched the request.")
    return envelope(f, status, inputs, evidence, reason, ["Model forecast values, not observations."] + notes,
                    conditions=cond)
