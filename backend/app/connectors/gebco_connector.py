"""Read the frozen GEBCO_2026 elevation grid used by the route engine.

What it is
    Loads the official GEBCO_2026 subset for ORCA's working region
    (N 19.5, S 14.5, W 70.5, E 74.5) from data/fixtures/gebco/ and exposes the
    latitude, longitude and elevation arrays plus provenance metadata.

Why it exists
    Gate F (approved by the user on 28 Dec 2026) blocks route cells where GEBCO
    elevation >= 0 m. The route engine must never invent a coastline or a safe
    depth, so it reads this official static grid and records the exact file,
    version and attribution as evidence.

Source and terms (verified 28 Dec 2026)
    - Dataset: GEBCO_2026 Grid (ice surface elevation version), DOI
      10.5285/4f68d5c7-45eb-f999-e063-7086abc036fa.
    - Attribution: GEBCO through the Nippon Foundation-GEBCO Seabed 2030 Project.
    - Licence: public domain, subject to the GEBCO conditions of use and
      disclaimer at https://www.gebco.net/.
    - The NetCDF file itself carries the warning: "The data in the GEBCO_2026
      Grid should not be used for navigation or any purpose relating to safety
      at sea." It is used here only as the approved land mask (elevation < 0 m =
      water, elevation >= 0 m = blocked land); no depth or draft guarantee is
      derived from it.

What it must never do
    - Invent missing grid values or treat malformed data as valid.
    - Hide which file version/hash was used.
    - Return a mutable cached dataset that a caller can modify.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import numpy as np
import xarray as xr

from app.catalog.source_registry import GEBCO_FIXTURE_FILE, SOURCES
from app.config import settings
from app.connectors.base_connector import build_evidence, file_fetched_at
from app.processing.netcdf_reader import sha256_of
from app.processing.normaliser import parse_ist

# Mean Earth radius/degree value comes from the one geometry module.
from app.engines.distance_engine import DEGREE_KM

# One GEBCO arc-second is 1/3600 degree. 15 arc-seconds is the GEBCO_2026
# resolution recorded in the fixture metadata and NetCDF global attributes.
ARCSEC_PER_DEGREE = 3600.0
GEBCO_RESOLUTION_ARCSEC = 15.0
GEBCO_DEFAULT_RESOLUTION_KM = DEGREE_KM * (GEBCO_RESOLUTION_ARCSEC / ARCSEC_PER_DEGREE)
GEBCO_DEFAULT_DATASET = "GEBCO_2026 Grid (ice surface elevation version)"
GEBCO_EVIDENCE_ID = "ev_gebco_2026"

_CACHE: dict = {}


@dataclass(frozen=True)
class GebcoGrid:
    path: Path
    is_fixture: bool
    lats: np.ndarray
    lons: np.ndarray
    elevation: np.ndarray
    metadata: dict
    resolution_km: float

    @property
    def dataset_id(self) -> str:
        return str(self.metadata.get("dataset") or GEBCO_DEFAULT_DATASET)

    @property
    def warning(self) -> str:
        return str(self.metadata.get("warning") or "").strip()

    def evidence(self, lat: float, lon: float, when: datetime) -> dict:
        """Contract-shaped static evidence for this GEBCO grid."""
        meta = self.metadata
        fetched = _fetched_at(self.path, meta)
        fetched_at = fetched if fetched is not None else file_fetched_at(self.path)
        # Static data is frozen/undated in the freshness model; build_evidence
        # with static=True records status "unknown" and age_minutes None.
        reason_parts = [self.dataset_id]
        if meta.get("version"):
            reason_parts.append(str(meta["version"]))
        if meta.get("doi"):
            reason_parts.append(f"DOI {meta['doi']}")
        if meta.get("attribution"):
            reason_parts.append(f"Attribution: {meta['attribution']}")
        if self.warning:
            reason_parts.append(f"Warning: {self.warning}")
        reason = "; ".join(reason_parts) + ". Used only to block cells with elevation >= 0 m (Gate F)."
        warnings = [self.warning] if self.warning else []
        return build_evidence(
            ev_id=GEBCO_EVIDENCE_ID,
            source_id="gebco",
            dataset_id=self.dataset_id,
            url=SOURCES["gebco"]["url"],
            data_kind="static",
            variables=["elevation_m"],
            lat=lat,
            lon=lon,
            valid_at=when,
            fetched_at=fetched_at,
            resolution_km=self.resolution_km,
            is_fixture=self.is_fixture,
            snapped_km=None,
            snapped=False,
            time_offset_min=0,
            step_min=1440,
            reason=reason,
            checksum=sha256_of(self.path),
            warnings=warnings,
            static=True,
        )


def _metadata_path(nc_path: Path) -> Path:
    # Fixture convention: GEBCO_2026_n...nc -> GEBCO_2026_n...metadata.json.
    return nc_path.with_name(nc_path.stem + ".metadata.json")


def _read_metadata(nc_path: Path) -> dict:
    sidecar = _metadata_path(nc_path)
    if sidecar.exists():
        try:
            raw = json.loads(sidecar.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                return raw
        except (OSError, ValueError):
            # Metadata is provenance only; malformed sidecar must not make the
            # grid silently look newer/official. Fall back to NetCDF attrs below.
            pass
    return {}


def _fetched_at(nc_path: Path, metadata: dict) -> datetime | None:
    text = metadata.get("retrieved_at_ist")
    if isinstance(text, str):
        try:
            return parse_ist(text)
        except (TypeError, ValueError):
            return None
    return None


def _safe_attr(variable) -> str | None:
    attrs = getattr(variable, "attrs", {}) or {}
    for key in ("title", "long_name"):
        val = attrs.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
    return None


def _load_grid(path: Path, is_fixture: bool) -> GebcoGrid:
    key = (str(path), path.stat().st_mtime_ns, is_fixture)
    cached = _CACHE.get(key)
    if cached is not None:
        return cached

    try:
        with xr.open_dataset(path, engine="h5netcdf") as ds:
            data = ds.load()
    except Exception as exc:  # malformed/unsupported file is an honest error
        raise ValueError(f"GEBCO NetCDF could not be read ({type(exc).__name__}).") from exc

    # GEBCO_2026 subset uses coordinates "lat" and "lon" (not latitude/longitude).
    if "lat" not in data or "lon" not in data or "elevation" not in data:
        raise ValueError("GEBCO NetCDF must contain lat, lon and elevation variables.")
    lat_da, lon_da, elev_da = data["lat"], data["lon"], data["elevation"]
    if lat_da.ndim != 1 or lon_da.ndim != 1 or elev_da.ndim != 2:
        raise ValueError("GEBCO NetCDF must have 1-D lat/lon and 2-D elevation.")
    lats = np.asarray(lat_da.values, dtype="float64")
    lons = np.asarray(lon_da.values, dtype="float64")
    elev = np.asarray(elev_da.values, dtype="float64")
    if elev.shape != (lats.size, lons.size):
        raise ValueError("GEBCO elevation shape does not match lat/lon.")
    if lats.size < 2 or lons.size < 2:
        raise ValueError("GEBCO grid needs at least two latitude and two longitude cells.")
    if not (np.all(np.isfinite(lats)) and np.all(np.isfinite(lons)) and np.all(np.isfinite(elev))):
        raise ValueError("GEBCO grid contains non-finite coordinates or elevations.")
    if not (np.all(np.diff(lats) > 0) and np.all(np.diff(lons) > 0)):
        raise ValueError("GEBCO lat/lon coordinates must be strictly increasing.")

    metadata = _read_metadata(path)
    # Fill provenance from the NetCDF attributes when the sidecar is absent
    # (for example a synthetic test grid). Never invent a version/DOI.
    attrs = {k: v for k, v in (getattr(elev_da, "attrs", {}) or {}).items() if isinstance(v, (str, int, float))}
    if not metadata.get("dataset"):
        metadata["dataset"] = _safe_attr(elev_da) or GEBCO_DEFAULT_DATASET
    if not metadata.get("attribution") and isinstance(attrs.get("creator"), str):
        metadata["attribution"] = attrs["creator"]
    if not metadata.get("warning"):
        comment = attrs.get("comment")
        if isinstance(comment, str) and comment.strip():
            metadata["warning"] = comment.strip()

    lat_step = float(np.median(np.abs(np.diff(lats))))
    lon_step = float(np.median(np.abs(np.diff(lons))))
    # Use the larger angular spacing as a conservative spatial resolution. This
    # is metadata/evidence only; the engine uses the actual coordinate arrays.
    resolution_km = float(max(lat_step, lon_step) * DEGREE_KM)

    grid = GebcoGrid(
        path=path,
        is_fixture=is_fixture,
        lats=lats,
        lons=lons,
        elevation=elev,
        metadata=metadata,
        resolution_km=resolution_km,
    )
    _CACHE[key] = grid
    return grid


class GebcoConnector:
    """Locate and load the frozen GEBCO grid (never the network)."""

    def locate(self) -> tuple[Path, bool] | None:
        """Return (path, is_fixture) or None.

        DATA_MODE mirrors the other connectors: processed/gebco is usable in
        auto/live, fixtures/gebco in auto/fixtures. GEBCO is static, so an
        offline demo always uses the frozen official subset.
        """
        cache = settings.data_dir / "processed" / "gebco" / GEBCO_FIXTURE_FILE
        fixture = settings.data_dir / "fixtures" / "gebco" / GEBCO_FIXTURE_FILE
        if settings.data_mode in ("auto", "live") and cache.exists():
            return cache, False
        if settings.data_mode in ("auto", "fixtures") and fixture.exists():
            return fixture, True
        # Be forgiving of a renamed single test/offline subset, deterministically.
        for base, is_fixture in ((settings.data_dir / "processed" / "gebco", False),
                                 (settings.data_dir / "fixtures" / "gebco", True)):
            if settings.data_mode == "live" and is_fixture:
                continue
            if settings.data_mode == "fixtures" and not is_fixture:
                continue
            if base.exists():
                files = sorted(base.glob("*.nc"))
                if files:
                    return files[0], is_fixture
        return None

    def load(self) -> GebcoGrid | None:
        found = self.locate()
        if found is None:
            return None
        path, is_fixture = found
        return _load_grid(path, is_fixture)
