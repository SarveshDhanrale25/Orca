"""Copernicus Marine: reads the prefetched / frozen NetCDF files (waves, physics, chlorophyll).
Design: the web request never calls Copernicus (a call takes ~6 s). scripts/refresh_data.py
downloads the Mumbai-Goa region into data/processed/ on a schedule; this reads from disk."""
from dataclasses import dataclass, field
from pathlib import Path

from app.catalog.source_registry import COPERNICUS_DATASETS, SNAP_RESOLUTION_FACTOR, SURFACE_DEPTH_M
from app.config import settings
from app.connectors.base_connector import build_evidence, file_fetched_at
from app.processing.netcdf_reader import field_at, load_nc, sha256_of, times_utc
from app.processing.normaliser import clean, ist_iso, speed_dir_toward, to_ist
from app.processing.point_extractor import nearest_time, sample_point

# NetCDF variable -> contract name (canonical units already: m, s, degree, degC, mg m-3)
_DIRECT = {
    "waves": {"VHM0": "wave_height_m", "VTPK": "wave_period_s", "VMDR": "wave_direction_deg",
              "VHM0_SW1": "swell_height_m"},
    "physics": {"thetao": "sea_surface_temperature_c"},
    "chlorophyll": {"chl": "chlorophyll_mg_m3"},
}


@dataclass
class GroupSample:
    key: str
    values: dict = field(default_factory=dict)      # contract name -> float | None
    evidence: dict | None = None
    notes: list = field(default_factory=list)       # situational limitations for the user
    available: bool = False


class CopernicusMarineConnector:
    def locate(self, key: str) -> tuple[Path, bool] | None:
        """(file, is_fixture) or None. auto = prefetched cache first, then fixtures."""
        name = COPERNICUSMARINE_FILE[key]
        cache = settings.data_dir / "processed" / "copernicus" / name
        fixture = settings.data_dir / "fixtures" / "copernicus" / name
        mode = settings.data_mode
        if mode in ("auto", "live") and cache.exists():
            return cache, False
        if mode in ("auto", "fixtures") and fixture.exists():
            return fixture, True
        return None

    def sample(self, key: str, lat: float, lon: float, target_ist, now=None) -> GroupSample:
        spec = COPERNICUS_DATASETS[key]
        out = GroupSample(key)
        found = self.locate(key)
        if found is None:
            out.notes.append(f"No {key} data file is available (run scripts/refresh_data.py).")
            return out
        path, is_fixture = found
        ds = load_nc(path)
        times = times_utc(ds)
        hit = nearest_time(times, target_ist, spec.step_minutes / 2 + 5)
        if hit is None:
            out.notes.append(f"{key.capitalize()} data covers {ist_iso(times[0])} to {ist_iso(times[-1])}, "
                             f"not the requested time.")
            return out
        t_idx, offset_min = hit

        fields = {v: field_at(ds, v, t_idx) for v in spec.variables}
        max_km = max(settings.snap_max_km, SNAP_RESOLUTION_FACTOR * spec.resolution_km)
        pt = sample_point(ds["latitude"].values, ds["longitude"].values, fields, lat, lon, max_km)
        if pt is None:
            out.notes.append(f"No valid {key} ocean cell within {max_km:.0f} km "
                             f"(inland point or outside the data area).")
            return out

        for src, dst in _DIRECT[key].items():
            out.values[dst] = clean(pt.values[src])
        if key == "physics":
            speed, direction = speed_dir_toward(pt.values["uo"], pt.values["vo"])
            out.values["current_speed_ms"] = clean(speed)
            out.values["current_direction_deg"] = clean(direction)

        valid_at = to_ist(times[t_idx])
        reason = (f"Copernicus Marine {spec.dataset_id} model forecast for {ist_iso(valid_at)}"
                  + (f", nearest ocean cell {pt.distance_km:.1f} km from the requested point." if pt.snapped
                     else "."))
        if key == "physics":
            reason += f" Temperature is the model value at {SURFACE_DEPTH_M:.2f} m depth."
        out.evidence = build_evidence(
            ev_id=f"ev_cmems_{key}_{valid_at:%Y%m%d%H%M}", source_id="copernicus_marine",
            dataset_id=spec.dataset_id, url=spec.url, data_kind="forecast",
            variables=list(out.values.keys()), lat=pt.lat, lon=pt.lon, valid_at=valid_at,
            fetched_at=file_fetched_at(path), resolution_km=spec.resolution_km, is_fixture=is_fixture,
            snapped_km=pt.distance_km, snapped=pt.snapped, time_offset_min=offset_min,
            step_min=spec.step_minutes, reason=reason, checksum=sha256_of(path), now=now)
        if pt.snapped:
            out.notes.append(f"{key.capitalize()}: point is on land or coast, used the nearest ocean cell "
                             f"{pt.distance_km:.1f} km away.")
        out.available = True
        return out


COPERNICUSMARINE_FILE = {k: s.file_name for k, s in COPERNICUS_DATASETS.items()}
