"""Single list of every data source and dataset ORCA uses.
Why: licences, resolutions and update rules live in ONE place, so evidence objects and
docs/data_sources.md cannot disagree with the code."""
from dataclasses import dataclass

# Mumbai -> Goa working region: (min_lon, min_lat, max_lon, max_lat)
REGION_BBOX = (70.5, 14.5, 74.5, 19.5)

# Frozen GEBCO_2026 subset for REGION_BBOX. Source: CEDA THREDDS NCSS subset of the
# official BODC/GEBCO GEBCO_2026 Grid (DOI 10.5285/4f68d5c7-45eb-f999-e063-7086abc036fa).
# The exact file hash, version and attribution are recorded beside the NetCDF.
GEBCO_FIXTURE_FILE = "GEBCO_2026_n19.5_s14.5_w70.5_e74.5.nc"

SOURCES = {
    "copernicus_marine": {
        "name": "Copernicus Marine Service (CMEMS)",
        "license": "Free and open. Credit: E.U. Copernicus Marine Service Information (CMEMS).",
    },
    "sachet_ndma": {
        "name": "NDMA SACHET public alerts (IMD, INCOIS, state authorities)",
        "license": "Public CAP emergency alerts. SACHET WebsitePolicy allows linking; no explicit reuse licence found (see docs/data_sources.md).",
        "url": "https://sachet.ndma.gov.in/",
    },
    "imd": {
        "name": "India Meteorological Department (IMD) fishermen warning bulletin (Mausam Mumbai endpoint, current RSMC New Delhi archive as fallback)",
        "license": "Official public IMD fishermen warning PDF; curated manually with source URL and retrieval time (see docs/data_sources.md).",
        "url": "https://mausam.imd.gov.in/mumbai/mcdata/fisherman.pdf",
    },
    "geofence_registry": {
        "name": "ORCA geofence registry (curated official zones)",
        "license": "Each zone keeps its own official source (see source_url); boundaries marked unverified are approximate.",
    },
    "gebco": {
        "name": "GEBCO 2026 Grid (General Bathymetric Chart of the Oceans, Nippon Foundation-GEBCO Seabed 2030 Project)",
        "license": ("Public domain; use indicates acceptance of the GEBCO conditions of use and disclaimer "
                    "(https://www.gebco.net/). GEBCO warns the grid must not be used for navigation or any "
                    "purpose relating to safety at sea."),
        "url": "https://www.gebco.net/",
    },
    "open_meteo": {
        "name": "Open-Meteo",
        "license": "CC BY 4.0, free non-commercial use only. Credit: Weather data by Open-Meteo.com (with link).",
        "url": "https://open-meteo.com/",
    },
}


@dataclass(frozen=True)
class DatasetSpec:
    key: str                 # waves | physics | chlorophyll
    dataset_id: str          # Copernicus dataset id (verified with `copernicusmarine describe`)
    product_id: str
    file_name: str           # same name in data/fixtures/copernicus and data/processed/copernicus
    variables: tuple         # variable short names inside the NetCDF
    step_minutes: int        # time step of the dataset
    resolution_km: float
    url: str


COPERNICUS_DATASETS = {
    "waves": DatasetSpec(
        "waves", "cmems_mod_glo_wav_anfc_0.083deg_PT3H-i", "GLOBAL_ANALYSISFORECAST_WAV_001_027",
        "waves_mumbai_goa.nc", ("VHM0", "VTPK", "VMDR", "VHM0_SW1"), 180, 9.0,
        "https://data.marine.copernicus.eu/product/GLOBAL_ANALYSISFORECAST_WAV_001_027/description"),
    "physics": DatasetSpec(
        "physics", "cmems_mod_glo_phy_anfc_0.083deg_PT1H-m", "GLOBAL_ANALYSISFORECAST_PHY_001_024",
        "physics_mumbai_goa.nc", ("thetao", "uo", "vo"), 60, 9.0,
        "https://data.marine.copernicus.eu/product/GLOBAL_ANALYSISFORECAST_PHY_001_024/description"),
    "chlorophyll": DatasetSpec(
        "chlorophyll", "cmems_mod_glo_bgc-pft_anfc_0.25deg_P1D-m", "GLOBAL_ANALYSISFORECAST_BGC_001_028",
        "chl_mumbai_goa.nc", ("chl",), 1440, 28.0,
        "https://data.marine.copernicus.eu/product/GLOBAL_ANALYSISFORECAST_BGC_001_028/description"),
}

# A land/coast point may snap to an ocean cell up to max(SNAP_MAX_KM, factor x the dataset's cell size).
# Why: with 28 km chlorophyll cells, the nearest valid cell to a coastal point can be ~20 km away.
SNAP_RESOLUTION_FACTOR = 1.5

# Surface depth level used for physics and chlorophyll (metres).
SURFACE_DEPTH_M = 0.49402499198913574

# Open-Meteo: hourly variables requested, in this order. Wind in m/s (canonical).
OPEN_METEO_HOURLY = ("wind_speed_10m", "wind_gusts_10m", "wind_direction_10m", "precipitation", "visibility")
OPEN_METEO_GRID_STEP_DEG = 0.25

# ---- Official warnings (SACHET CAP feed) ----
SACHET_FEED_URL = "https://sachet.ndma.gov.in/cap_public_website/rss/rss_india.xml"
# An alert is shown for our region if its area text / headline / description names one of these.
# Over-inclusion is the safe side (a broad "Arabian Sea" alert is shown rather than hidden).
REGION_KEYWORDS = ("maharashtra", "konkan", "goa", "mumbai", "thane", "palghar", "raigad", "ratnagiri",
                   "sindhudurg", "arabian sea", "west coast")
