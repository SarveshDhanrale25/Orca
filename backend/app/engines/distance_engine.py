"""Great-circle geometry for PFZ scoring and route search.

What it is
    Pure spherical-earth helpers: great-circle distance in km and nautical
    miles, initial bearing, path length, point-to-segment distance (km) and
    destination point. All of them work on a sphere of radius
    `EARTH_RADIUS_KM` (6371.0088 km, mean Earth radius) imported from
    `app.processing.point_extractor` so there is ONE radius and ONE haversine
    formula in the codebase.

Why it exists
    Route A* (Part 2) and PFZ grids need consistent, hand-testable geometry.
    Distances are great-circle (spherical) values, not ellipsoidal geodesics;
    the approximation is under ~0.5% and is documented here rather than hidden.

Contract / units
    - Latitude in [-90, 90], longitude in [-180, 180], both degrees WGS84.
    - Bearing in degrees clockwise from true north. `initial_bearing_deg`
      returns 0 <= bearing < 360, or None when no unique direction exists
      (coincident points or exact antipodes).
    - 1 nautical mile = 1.852 km exactly (international nautical mile).
    - A path/segment point is a `(lat, lon)` pair (ORCA's Python convention;
      GeoJSON output converts to [lon, lat] at the contract boundary).
    - Inputs are finite numbers; invalid coordinates/arguments raise ValueError
      (never a silent 0/None guess).

Who calls it
    `engines/pfz_engine.py` and `engines/route_astar.py` (Part 2), tests.

What it must never do
    Read the clock, network or randomness; swap lat/lon silently; pick an
    arbitrary bearing for undefined cases; or duplicate the haversine formula.
"""
from __future__ import annotations

import math
from collections.abc import Iterable, Sequence
from numbers import Real

from app.processing.point_extractor import EARTH_RADIUS_KM, haversine_km

NM_IN_KM = 1.852                 # exact international nautical mile
DEGREE_KM = EARTH_RADIUS_KM * math.pi / 180.0   # one degree of a great circle (~111.195 km)


def _number(value, name: str) -> float:
    """Finite real number (bools rejected), else ValueError."""
    if isinstance(value, bool) or not isinstance(value, Real):
        raise ValueError(f"{name} must be a finite number")
    out = float(value)
    if not math.isfinite(out):
        raise ValueError(f"{name} must be finite")
    return out


def _lat_lon(lat, lon) -> tuple[float, float]:
    lat_f, lon_f = _number(lat, "lat"), _number(lon, "lon")
    if not (-90.0 <= lat_f <= 90.0):
        raise ValueError("lat must be in [-90, 90]")
    if not (-180.0 <= lon_f <= 180.0):
        raise ValueError("lon must be in [-180, 180]")
    return lat_f, lon_f


def _dlon_deg(lon1: float, lon2: float) -> float:
    """Signed longitude difference lon2 - lon1 wrapped to (-180, 180]."""
    d = (lon2 - lon1) % 360.0
    return d - 360.0 if d > 180.0 else d


def _same_point(lat1: float, lon1: float, lat2: float, lon2: float) -> bool:
    """Same physical point; poles ignore longitude, 180 and -180 are one meridian."""
    if lat1 != lat2:
        return False
    return abs(lat1) == 90.0 or _dlon_deg(lon1, lon2) == 0.0


def _antipodal(lat1: float, lon1: float, lat2: float, lon2: float) -> bool:
    """Exact antipodes: opposite latitude and 180 degrees of longitude apart."""
    if lat2 != -lat1:
        return False
    return abs(lat1) == 90.0 or abs(_dlon_deg(lon1, lon2)) == 180.0


def km_to_nm(km) -> float:
    """Kilometres -> nautical miles using the exact 1 nm = 1.852 km definition."""
    return _number(km, "km") / NM_IN_KM


def nm_to_km(nm) -> float:
    """Nautical miles -> kilometres using the exact 1 nm = 1.852 km definition."""
    return _number(nm, "nm") * NM_IN_KM


def great_circle_km(lat1, lon1, lat2, lon2) -> float:
    """Great-circle (haversine) distance in km between two points.

    Formula (spherical law of haversine, reusing `point_extractor.haversine_km`):
        a = sin^2(dphi/2) + cos(phi1)*cos(phi2)*sin^2(dlambda/2)
        d = 2*R*arcsin(sqrt(a))
    Antipodal points return half the circumference pi*R (~20015.1 km).
    """
    lat1_f, lon1_f = _lat_lon(lat1, lon1)
    lat2_f, lon2_f = _lat_lon(lat2, lon2)
    return float(haversine_km(lat1_f, lon1_f, lat2_f, lon2_f))


def great_circle_nm(lat1, lon1, lat2, lon2) -> float:
    """Great-circle distance in nautical miles (km result / 1.852)."""
    return km_to_nm(great_circle_km(lat1, lon1, lat2, lon2))


def initial_bearing_deg(lat1, lon1, lat2, lon2) -> float | None:
    """Initial great-circle bearing from point 1 to point 2, degrees [0, 360).

    Formula (forward azimuth):
        theta = atan2(sin(dlambda)*cos(phi2),
                      cos(phi1)*sin(phi2) - sin(phi1)*cos(phi2)*cos(dlambda))
    Returns None when no unique bearing exists: coincident points (zero-length
    path) and exact antipodes (every great circle through them has a
    different initial heading). Zero-length/antipodal checks use the physical
    point identities (poles and the 180/-180 meridian included).
    """
    lat1_f, lon1_f = _lat_lon(lat1, lon1)
    lat2_f, lon2_f = _lat_lon(lat2, lon2)
    if _same_point(lat1_f, lon1_f, lat2_f, lon2_f) or _antipodal(lat1_f, lon1_f, lat2_f, lon2_f):
        return None
    phi1, phi2 = math.radians(lat1_f), math.radians(lat2_f)
    dlambda = math.radians(_dlon_deg(lon1_f, lon2_f))
    y = math.sin(dlambda) * math.cos(phi2)
    x = math.cos(phi1) * math.sin(phi2) - math.sin(phi1) * math.cos(phi2) * math.cos(dlambda)
    return (math.degrees(math.atan2(y, x)) + 360.0) % 360.0


def destination_point(lat, lon, bearing_deg, distance_km) -> tuple[float, float]:
    """Point reached from (lat, lon) travelling `distance_km` on initial bearing.

    Formula (direct spherical problem):
        phi2 = asin(sin(phi1)*cos(delta) + cos(phi1)*sin(delta)*cos(theta))
        lambda2 = lambda1 + atan2(sin(theta)*sin(delta)*cos(phi1),
                                  cos(delta) - sin(phi1)*sin(phi2))
    with angular distance delta = distance_km / R and bearing theta in radians.
    Returns (lat, lon) with longitude normalised to [-180, 180). Zero distance
    returns the input point unchanged. Raises ValueError for negative distance.
    """
    lat_f, lon_f = _lat_lon(lat, lon)
    bearing = _number(bearing_deg, "bearing_deg")
    dist = _number(distance_km, "distance_km")
    if dist < 0.0:
        raise ValueError("distance_km must be >= 0")
    if dist == 0.0:
        return lat_f, lon_f
    phi1, lam1, theta = math.radians(lat_f), math.radians(lon_f), math.radians(bearing)
    delta = dist / EARTH_RADIUS_KM
    sin_phi2 = math.sin(phi1) * math.cos(delta) + math.cos(phi1) * math.sin(delta) * math.cos(theta)
    phi2 = math.asin(max(-1.0, min(1.0, sin_phi2)))     # clamp round-off at the poles
    lam2 = lam1 + math.atan2(math.sin(theta) * math.sin(delta) * math.cos(phi1),
                             math.cos(delta) - math.sin(phi1) * math.sin(phi2))
    lon2 = (math.degrees(lam2) + 180.0) % 360.0 - 180.0
    return math.degrees(phi2), lon2


def _validated_points(points: Iterable[Sequence[float]]) -> list[tuple[float, float]]:
    try:
        items = list(points)
    except TypeError:
        raise ValueError("points must be an iterable of (lat, lon) pairs") from None
    out: list[tuple[float, float]] = []
    for i, p in enumerate(items):
        if isinstance(p, (str, bytes)):
            raise ValueError(f"points[{i}] must be a (lat, lon) pair")
        try:
            lat, lon = p
        except (TypeError, ValueError):
            raise ValueError(f"points[{i}] must be a (lat, lon) pair") from None
        out.append(_lat_lon(lat, lon))
    return out


def path_length_km(points: Iterable[Sequence[float]]) -> float:
    """Sum of great-circle lengths of consecutive (lat, lon) pairs, in km.

    Empty or one-point paths have length 0.0. Every point is validated.
    """
    pts = _validated_points(points)
    return float(sum(great_circle_km(*pts[i], *pts[i + 1]) for i in range(len(pts) - 1)))


def path_length_nm(points: Iterable[Sequence[float]]) -> float:
    """Path length in nautical miles (km length / 1.852)."""
    return km_to_nm(path_length_km(points))


def _unit_vector(lat: float, lon: float) -> tuple[float, float, float]:
    phi, lam = math.radians(lat), math.radians(lon)
    c = math.cos(phi)
    return c * math.cos(lam), c * math.sin(lam), math.sin(phi)


def _dot(u, v) -> float:
    return u[0] * v[0] + u[1] * v[1] + u[2] * v[2]


def _cross(u, v) -> tuple[float, float, float]:
    return (u[1] * v[2] - u[2] * v[1],
            u[2] * v[0] - u[0] * v[2],
            u[0] * v[1] - u[1] * v[0])


def point_to_segment_km(lat, lon, lat1, lon1, lat2, lon2) -> float:
    """Shortest great-circle distance (km) from P to the minor arc A-B.

    Method (unit sphere, no duplicated haversine):
        a, b, p = unit vectors of A, B, P; n = normalise(a x b) is the great
        circle plane normal; q = normalise(p - (p.n)n) is the nearest point
        of that great circle to P. q lies on the minor arc A-B iff
        dot(a, q) >= dot(a, b) and dot(b, q) >= dot(a, b); then the answer is
        the haversine distance P-q, otherwise it is min(dist(P,A), dist(P,B)).
    Edge cases: zero-length segment (same physical point) returns dist(P, A);
    exact antipodal endpoints do not define a unique minor arc -> ValueError.
    """
    plat, plon = _lat_lon(lat, lon)
    alat, alon = _lat_lon(lat1, lon1)
    blat, blon = _lat_lon(lat2, lon2)
    if _same_point(alat, alon, blat, blon):
        return great_circle_km(plat, plon, alat, alon)
    if _antipodal(alat, alon, blat, blon):
        raise ValueError("antipodal segment endpoints do not define a unique great-circle arc")
    a, b, p = _unit_vector(alat, alon), _unit_vector(blat, blon), _unit_vector(plat, plon)
    n = _cross(a, b)
    n_len = math.sqrt(_dot(n, n))
    if n_len == 0.0:                                 # only reachable through float underflow
        return min(great_circle_km(plat, plon, alat, alon), great_circle_km(plat, plon, blat, blon))
    nx, ny, nz = n[0] / n_len, n[1] / n_len, n[2] / n_len
    pn = p[0] * nx + p[1] * ny + p[2] * nz
    q = (p[0] - pn * nx, p[1] - pn * ny, p[2] - pn * nz)
    q_len = math.sqrt(_dot(q, q))
    if q_len == 0.0:                                 # P is 90 degrees from the whole great circle
        return (math.pi / 2.0) * EARTH_RADIUS_KM
    q = (q[0] / q_len, q[1] / q_len, q[2] / q_len)
    ab_dot = _dot(a, b)
    if _dot(a, q) >= ab_dot and _dot(b, q) >= ab_dot:
        qlat = math.degrees(math.asin(max(-1.0, min(1.0, q[2]))))
        qlon = math.degrees(math.atan2(q[1], q[0]))
        return great_circle_km(plat, plon, qlat, qlon)
    return min(great_circle_km(plat, plon, alat, alon), great_circle_km(plat, plon, blat, blon))
