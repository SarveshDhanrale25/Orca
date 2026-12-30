"""Shared test helpers: tiny synthetic data files shaped exactly like the real Copernicus / Open-Meteo
files we downloaded on Dec 5, plus a contract validator."""
import json
import math
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pytest
import xarray as xr
from jsonschema import Draft202012Validator
from referencing import Registry, Resource

from app.config import settings
from app.fixture_clock import fixture_iso, fixture_start_naive_utc, fixture_when_ist

ROOT = Path(__file__).resolve().parents[2]
_SCHEMAS = ROOT / "contracts" / "schemas"
_EV = json.loads((_SCHEMAS / "evidence.schema.json").read_text(encoding="utf-8"))
_EN = json.loads((_SCHEMAS / "engine_io.schema.json").read_text(encoding="utf-8"))
_REG = Registry().with_resources([(_EV["$id"], Resource.from_contents(_EV)),
                                  (_EN["$id"], Resource.from_contents(_EN))])
LAND_LON = 72.9          # everything east of this is land (NaN) in the synthetic grids
# C4: one setting (evaluation/fixture_clock.yaml) drives all fixture/scenario/test clocks.
T0 = fixture_start_naive_utc()


def contract_errors(def_name: str, doc: dict) -> list[str]:
    schema = {"$ref": _EN["$id"] + "#/$defs/" + def_name}
    return [e.message for e in Draft202012Validator(schema, registry=_REG).iter_errors(doc)]


def _grid(step: float):
    lats = np.round(14.5 + step * np.arange(int(round(5.0 / step)) + 1), 4)
    lons = np.round(70.5 + step * np.arange(int(round(4.0 / step)) + 1), 4)
    return lats, lons


def _write(path: Path, ds: xr.Dataset):
    path.parent.mkdir(parents=True, exist_ok=True)
    ds.to_netcdf(path, engine="h5netcdf")


def make_copernicus(dirpath: Path, skip: tuple = ()):
    mask_of = lambda lons: np.where(lons > LAND_LON, np.nan, 1.0)[None, :]          # noqa: E731
    # waves: 3-hourly, float64, no depth
    lats, lons = _grid(1 / 12)
    t = np.array([np.datetime64(T0 + timedelta(hours=3 * i)) for i in range(9)])
    shape = (len(t), len(lats), len(lons))
    m = np.broadcast_to(mask_of(lons), shape[1:])
    mk = lambda f: (np.array([f(i) for i in range(len(t))])[:, None, None] * m[None]).astype("float64")  # noqa: E731
    if "waves" not in skip:
        _write(dirpath / "waves_mumbai_goa.nc", xr.Dataset(
            {"VHM0": (("time", "latitude", "longitude"), mk(lambda i: 1.0 + 0.1 * i), {"units": "m"}),
             "VTPK": (("time", "latitude", "longitude"), mk(lambda i: 8.0 + i), {"units": "s"}),
             "VMDR": (("time", "latitude", "longitude"), mk(lambda i: 225.0), {"units": "degree"}),
             "VHM0_SW1": (("time", "latitude", "longitude"), mk(lambda i: 0.5), {"units": "m"})},
            {"time": t, "latitude": lats, "longitude": lons}))
    # physics: hourly, float32, depth dim of length 1
    if "physics" not in skip:
        t = np.array([np.datetime64(T0 + timedelta(hours=i)) for i in range(25)])
        mk4 = lambda f: (np.array([f(i) for i in range(len(t))])[:, None, None, None]                    # noqa: E731
                         * np.broadcast_to(mask_of(lons), (len(lats), len(lons)))[None, None]).astype("float32")
        d = ("time", "depth", "latitude", "longitude")
        _write(dirpath / "physics_mumbai_goa.nc", xr.Dataset(
            {"thetao": (d, mk4(lambda i: 28.0 + 0.1 * i), {"units": "degrees_C"}),
             "uo": (d, mk4(lambda i: 0.3), {"units": "m s-1"}),
             "vo": (d, mk4(lambda i: 0.4), {"units": "m s-1"})},
            {"time": t, "depth": np.array([0.494], dtype="float32"), "latitude": lats.astype("float32"),
             "longitude": lons.astype("float32")}))
    # chlorophyll: daily, 0.25 degree
    if "chlorophyll" not in skip:
        clats, clons = _grid(0.25)
        t = np.array([np.datetime64(T0 + timedelta(days=i)) for i in range(2)])
        c = (np.broadcast_to(mask_of(clons), (len(clats), len(clons)))[None, None] * 0.8
             * np.ones((2, 1, 1, 1))).astype("float32")
        _write(dirpath / "chl_mumbai_goa.nc", xr.Dataset(
            {"chl": (("time", "depth", "latitude", "longitude"), c, {"units": "mg m-3"})},
            {"time": t, "depth": np.array([0.494], dtype="float32"), "latitude": clats.astype("float32"),
             "longitude": clons.astype("float32")}))


def make_open_meteo(dirpath: Path):
    times = [(T0 + timedelta(hours=i)).strftime("%Y-%m-%dT%H:%M") for i in range(48)]
    pts = []
    for la in np.arange(18.5, 19.51, 0.25):
        for lo in np.arange(71.5, 73.01, 0.25):
            pts.append({"latitude": float(la), "longitude": float(lo), "hourly": {
                "time": times, "wind_speed_10m": [5.0] * 48, "wind_gusts_10m": [7.0] * 48,
                "wind_direction_10m": [270.0] * 48, "precipitation": [0.2] * 48, "visibility": [9380.0] * 48}})
    dirpath.mkdir(parents=True, exist_ok=True)
    fetched_at_utc = (T0 - timedelta(hours=18)).strftime("%Y-%m-%dT%H:%M:%S")
    (dirpath / "grid.json").write_text(json.dumps({"fetched_at_utc": fetched_at_utc, "points": pts}),
                                       encoding="utf-8")


@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    """data/fixtures filled with synthetic files; settings point at it."""
    make_copernicus(tmp_path / "fixtures" / "copernicus")
    make_open_meteo(tmp_path / "fixtures" / "open_meteo")
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    monkeypatch.setattr(settings, "data_mode", "auto")
    return tmp_path


WHEN = fixture_when_ist()                  # = fixture start + 6 h (06:00 UTC on start day)


def make_warnings(dirpath: Path, alerts: list, fetched: str = fixture_iso(0, 10), newest: str | None = "AUTO"):
    """data/<fixtures|processed>/warnings/alerts.json with the same shape the refresh script writes."""
    if newest == "AUTO":
        newest = max((a["sent"] for a in alerts), default=None)
    dirpath.mkdir(parents=True, exist_ok=True)
    (dirpath / "alerts.json").write_text(json.dumps({
        "fetched_at_ist": fetched, "feed_url": "https://sachet.ndma.gov.in/cap_public_website/rss/rss_india.xml",
        "items_seen": len(alerts), "newest_alert_sent": newest, "alerts": alerts}), encoding="utf-8")


def evidence(evidence_id="ev_test_0001", *, source_id="open_meteo", name="Open-Meteo",
             variables=("wind_speed_ms",), freshness="fresh", coverage="full", coverage_note=None,
             confidence="medium", is_fixture=False, reason="Model forecast for the requested cell.",
             valid_at=WHEN, fetched_at=fixture_iso(0, 10)):
    """A minimal evidence.schema.json-shaped dict for quality-gate tests (valid by default)."""
    return {
        "evidence_id": evidence_id,
        "source": {"source_id": source_id, "name": name, "dataset_id": "test-dataset",
                   "url": "https://open-meteo.com/", "license": "test fixture"},
        "data_kind": "forecast",
        "variables": list(variables),
        "location": {"lat": 18.5, "lon": 72.0},
        "issued_at": None,
        "valid_at": valid_at,
        "fetched_at": fetched_at,
        "spatial_resolution_km": 9.0,
        "freshness": {"status": freshness, "age_minutes": None if freshness in ("unknown", "fresh") else 900},
        "coverage": {"status": coverage, "fraction": None, "note": coverage_note},
        "confidence": confidence,
        "is_fixture": is_fixture,
        "checksum_sha256": None,
        "warnings": [],
        "reason": reason,
    }


def alert(identifier="IN-1_1", sender="IMD-Mumbai", event="High Waves", severity="Moderate", area="Raigad, Ratnagiri, Sindhudurg districts of Maharashtra",
          effective=fixture_iso(0, 8), expires=fixture_iso(2, 8), sent=fixture_iso(0, 9),
          msg_type="Alert", status="Actual", references=None, headline="High waves along the Konkan coast"):
    return {"identifier": identifier, "sender": sender, "sent": sent, "status": status, "msg_type": msg_type,
            "references": references or [], "event": event, "severity": severity, "urgency": "Expected",
            "certainty": "Likely", "effective": effective, "expires": expires, "headline": headline,
            "description": "", "instruction": "", "area_desc": area, "source_url": f"https://sachet.ndma.gov.in/cap_public_website/FetchXMLFile?identifier={identifier[-1]}"}
