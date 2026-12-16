"""Reads the small Copernicus NetCDF files. Loaded fully into memory and closed at once,
because on Windows an open file cannot be replaced by the refresh script."""
import hashlib
from datetime import datetime
from pathlib import Path

import numpy as np
import xarray as xr

from app.processing.normaliser import utc_from_numpy

_CACHE: dict = {}       # (path, mtime_ns) -> Dataset
_SHA: dict = {}


def load_nc(path: Path) -> xr.Dataset:
    key = (str(path), path.stat().st_mtime_ns)
    if key not in _CACHE:
        with xr.open_dataset(path, engine="h5netcdf") as ds:
            _CACHE[key] = ds.load()
    return _CACHE[key]


def times_utc(ds: xr.Dataset) -> list[datetime]:
    return [utc_from_numpy(t) for t in ds["time"].values]


def field_at(ds: xr.Dataset, var: str, t_index: int) -> np.ndarray:
    """2D (lat, lon) array at one time. A length-1 depth dimension is dropped (surface layer)."""
    da = ds[var].isel(time=t_index)
    if "depth" in da.dims:
        da = da.isel(depth=0)
    return np.asarray(da.values, dtype="float64")


def sha256_of(path: Path) -> str:
    key = (str(path), path.stat().st_mtime_ns)
    if key not in _SHA:
        _SHA[key] = hashlib.sha256(path.read_bytes()).hexdigest()
    return _SHA[key]
