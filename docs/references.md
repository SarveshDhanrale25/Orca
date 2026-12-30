# ORCA References (Developer A)

Last compiled: 28 Dec 2026 (W4). This list records every official/primary source
ORCA's Part 1 data and rules rest on, with the URL, the date it was accessed or
verified, and what ORCA actually takes from it. If a source is listed as "not
used" or "secondary", that is deliberate: the code does not treat it as an
authority.

Access dates are the dates the source was opened/verified during development
(IST). Frozen test/demo copies live under `data/fixtures/` and
`data/geofences/sources/`; their exact start/end dates, hashes and provenance
fields are recorded beside them and in `docs/data_sources.md`.

## 1. Data sources actually used at runtime

| Source | URL | Accessed / verified | What ORCA uses |
|---|---|---|---|
| Copernicus Marine Service - Global Analysis Forecast Wave (waves) `cmems_mod_glo_wav_anfc_0.083deg_PT3H-i` (`VHM0`, `VTPK`, `VMDR`, `VHM0_SW1`) | https://data.marine.copernicus.eu/product/GLOBAL_ANALYSISFORECAST_WAV_001_027/description | Dataset ID/dimensions verified 5 Dec 2026 | Significant wave height, peak wave period, wave direction, primary swell height for conditions, risk and route cost. Free/open; credit E.U. Copernicus Marine Service (CMEMS). |
| Copernicus Marine Service - Global Analysis Forecast Physics `cmems_mod_glo_phy_anfc_0.083deg_PT1H-m` (`thetao`, `uo`, `vo`) | https://data.marine.copernicus.eu/product/GLOBAL_ANALYSISFORECAST_PHY_001_024/description | Dataset ID/dimensions verified 5 Dec 2026 | Model sea-surface temperature at 0.49 m, surface current speed/direction. Free/open; credit CMEMS. |
| Copernicus Marine Service - Global Analysis Forecast Biogeochemistry `cmems_mod_glo_bgc-pft_anfc_0.25deg_P1D-m` (`chl`) | https://data.marine.copernicus.eu/product/GLOBAL_ANALYSISFORECAST_BGC_001_028/description | Dataset ID/dimensions verified 5 Dec 2026 | Daily total chlorophyll. Free/open; credit CMEMS. |
| Open-Meteo forecast API (hourly 0.25 deg grid) | https://open-meteo.com/ | 5 Dec 2026 | Wind speed/gusts/direction at 10 m, rain rate, visibility; also route wind hazard penalty. Licence: CC BY 4.0, non-commercial only; credit "Weather data by Open-Meteo.com". |
| GEBCO_2026 Grid (General Bathymetric Chart of the Oceans, Nippon Foundation-GEBCO Seabed 2030 Project), DOI `10.5285/4f68d5c7-45eb-f999-e063-7086abc036fa` | https://www.gebco.net/ and CEDA THREDDS subset URL recorded in `data/fixtures/gebco/GEBCO_2026_n19.5_s14.5_w70.5_e74.5.metadata.json` | 28 Dec 2026 | 15 arc-second elevation subset (N 19.5, S 14.5, W 70.5, E 74.5) used ONLY as a land/water mask for routes: elevation >= 0 m is blocked. Public domain; the grid's own warning says it must not be used for navigation or any purpose relating to safety at sea. |
| NDMA SACHET public CAP alert feed | https://sachet.ndma.gov.in/ (feed `https://sachet.ndma.gov.in/cap_public_website/rss/rss_india.xml`) | Connected 7 Dec 2026; snapshot 14 Dec 2026 | Active official alerts (IMD, INCOIS, state authorities) matching the Maharashtra-Goa coast by place-name text, shown above model output and checked for route warnings. |
| NDMA SACHET WebsitePolicy | https://sachet.ndma.gov.in/WebsitePolicy | 26 Dec 2026 | Terms-of-use review: linking is allowed; the copyright section was empty and no explicit reuse licence for copying alert text was found (open ask recorded in `docs/data_sources.md`). |
| IMD fishermen warning bulletin (RSMC New Delhi archive PDF, issued 25 Dec 2026 2100 IST, valid 25-29 Dec 2026) | https://rsmcnewdelhi.imd.gov.in/uploads/archive/45/45_2eefe22d3089f40a3877.pdf | 26 Dec 2026 | Hand-curated five-day coastal/high-sea warning context for the Maharashtra-Goa coast (`data/fixtures/warnings/curated.json`); source URL, retrieval time and curation rule recorded with each alert. |
| IMD Mumbai fishermen warning bulletin endpoint | https://mausam.imd.gov.in/mumbai/mcdata/fisherman.pdf | Checked 26 Dec 2026 | Endpoint returned HTTP 200 with the stale 9 Sep 2026 bulletin, so it was not used for current warnings (facts recorded in `docs/data_sources.md`). |

## 2. Official sources for the approved risk model

The bands below are official; the point values, max-of-points score and ORCA
level mapping are **PROPOSED** ORCA policy approved by the user at Gate A on
21 Dec 2026 (`docs/risk_model.md`, `backend/app/engines/rules/risk_thresholds.yaml`).

| Source | URL | Accessed / verified | What ORCA uses |
|---|---|---|---|
| WMO Marine FAQ: "What is the Douglas scale and is it appropriate terminology?" (WMO-No. 8 reference; boundary rule includes the exact bounding height in the lower category) | https://community.wmo.int/node/36226 | 20 Dec 2026 | Wave-height sea-state classes (≤1.25, >1.25-2.5, >2.5-4.0, >4.0 m) and swell-height classes (≤2.0, >2.0-4.0, >4.0 m). |
| IMD "Terms and Terminologies" (17 Sep 2026) | https://nwp.imd.gov.in/mme/fdp-bob/Terms_Terminologies_17Sep2026.pdf | 20 Dec 2026 | Wave-height classes (p.2 §6) and wind-speed classes/terminology (p.1 §2, p.3 §10); 1 kt = 1.85 kmph conversion note. |
| IMD "Cyclone Warning in India: Standard Operation Procedure" | https://mausam.imd.gov.in/imd_latest/contents/pdf/cyclone_sop.pdf | 20 Dec 2026 | Table 1.3 (p.32) marine wind classes used for the 17/28/34 knot ORCA thresholds and sea-condition wording. |
| INCOIS High Wave / Swell Surge advisories page | https://incois.gov.in/site/services/hwa.jsp | 21 Dec 2026 | Cross-check of official INCOIS alert terminology; the live page exposes alert messages, not a threshold table. |
| INCOIS High Wave/Swell Surge advisories JSON endpoint (linked from `Alerts.html`) | https://sarat.incois.gov.in/incoismobileappdata/rest/incois/hwassalatestdata | 20 Dec 2026 | Cross-check of current alert payloads; no invented thresholds taken from it. |
| INCOIS Director presentation, "Societal applications of S2S Predictions for ..." (T.M. Balakrishnan Nair) | https://tropmet.res.in/erpas/s2s/presentation/Balakrishnan.pdf | 20 Dec 2026 | **SECONDARY** source for INCOIS high wind-wave alert (3.0-3.5 m) / warning (>3.5 m) and swell surge (>18 s) criteria; marked secondary per Gate A A7, replace if an official INCOIS web table is found. |
| IMD press release dated 14 Nov 2026 | https://internal.imd.gov.in/press_release/20261114_pr_5489.pdf | Attempted 21 Dec 2026 | **NOT USED** - returned 0 bytes / HTTP 404 (Gate A A8). |
| IMD warning precedence wording (severe warning / warning / watch / advisory) | https://nwp.imd.gov.in/mme/fdp-bob/Terms_Terminologies_17Sep2026.pdf | 20 Dec 2026 | Severity wording for the approved precedence map in `backend/app/engines/rules/warning_precedence.yaml`; ORCA level mapping is proposed. |

## 3. Official geofence / regulatory sources

`data/geofences/zones.geojson` is built only from the source coordinates in
`data/geofences/sources/` by `scripts/build_zones.py` and verified by
`scripts/verify_zones.py`; see `data/geofences/README.md` and
`docs/agent_reports/W1.md`.

| Source | URL | Accessed / verified | What ORCA uses |
|---|---|---|---|
| Goa Department of Fisheries - No-Fishing Zone Order `DF/ENF/FSHNG-ZNE-NOTI/2022` dated 12 Dec 2022 (Gazette Series I No. 37, 15 Dec 2022, pp. 1191-1192) | https://fisheries.goa.gov.in/wp-content/uploads/2026/02/No-fishing-Zone-dated-15-12-2022.pdf | 26 Dec 2026 | 3 official 4-vertex no-fishing areas A, B, C (`verified: true`, `restricted`, permanent, all fishing vessels including anchoring). |
| Goa Department of Fisheries - gazette listing / state enforcement page | https://fisheries.goa.gov.in/gazettes/ and https://fisheries.goa.gov.in/state-enforcement/ | 26 Dec 2026 | Checked for the current-year Goa monsoon ban order (not found; documented, no geometry added). Mirrored order also at https://www.goa.gov.in/wp-content/uploads/2024/08/No-fishing-Zone-dated-15-12-2022.pdf. |
| Ministry of Petroleum and Natural Gas - S.O. 2565(E) dated 12 Jun 2025 (amending S.O. 135(E) dated 13 Jan 2009) | https://egazette.gov.in/WriteReadData/2025/263760.pdf | 26 Dec 2026 | Table A official WGS-84 platform/installation points; 124 in-region points are buffered as derived 500 m geodesic circles (`verified: false`) because the legal designated distance is up to 500 m and no official polygons are published. |
| Ministry of Petroleum and Natural Gas - S.O. 135(E) dated 13 Jan 2009 | https://urja.dghindia.gov.in/dgh/files/Gazette_2009.pdf | 26 Dec 2026 | Original order (Table 1-247, Everest 1830 datum, OCR unusable); explains why the derived list may be incomplete and the para 3 exceptions are not modelled. |
| Malvan Marine Sanctuary notification dated 13 Apr 1987 | https://icsf.net/wp-content/uploads/1987/04/138_malvan_marine_sanctuary__notification_dated_13th_april_1987.pdf | 26 Dec 2026 | Gazette coordinates do not reproduce the stated 29.122 km2; only an approximate box is kept, `verified: false` until an official boundary file arrives. |
| Wildlife Institute of India - Final Report May 2023 (TR no/2023/11) / Malvan management plan | https://digitalrepository.wii.gov.in/items/6f5f5aec-76d2-4a01-9a44-5eaa338aac4f/full and https://mangroves.maharashtra.gov.in/Site/SiteInfo/Pdf/MMS-RMP.pdf | 26 Dec 2026 | Checked for a Malvan boundary; the report gives proposed rearranged complexes and the plan gives approximate GPS points, not a notified boundary. Not used as geometry. |
| Department of Fisheries - 2026 west-coast monsoon ban order (16 Mar 2026) | https://www.dof.gov.in/static/uploads/2026/03/effe936ad06ebd01aaa12990dbb7e7d5.pdf | 26 Dec 2026 | Dates and 12 nm rule documented only; **NOT ADDED** as a zone because no official 12 nm/EEZ polygon geometry is in hand. |
| Maharashtra Gazette Extraordinary Part 4-B dated 30 Jun 2026 (monsoon ban date change for state waters) | https://archive.org/download/in.gazette.maharashtra.2026-06-30.Extra-Ordinary_CENTRAL-SECTION_Part-4-B/Extra-Ordinary_CENTRAL-SECTION_Part-4-B.pdf | 26 Dec 2026 | Dates documented only; order substitutes 15 August for 31 July in the 1983 order; no geometry, not added. |
| UN DOALOS deposit M.Z.N.168.2025.LOS (G.S.R. 216(E) / G.S.R. 253(E), 2025) | https://un.org/Depts/los/LEGISLATIONANDTREATIES/PDFFILES/DEPOSIT/IndiaNotificationsMzn168.pdf and https://www.un.org/Depts/los/LEGISLATIONANDTREATIES/STATEFILES/IND.htm | 26 Dec 2026 | Published baseline points only; no usable 12 nm line/EEZ polygon was found, so no territorial-sea/EEZ zone was added. |
| TAMP/ABMP port tariff orders citing Mumbai port-limit notifications | https://www.abmp.gov.in/uploads/tariff_orders_master/order_6a45106275001.pdf, https://www.abmp.gov.in/uploads/tariff_orders_master/order_6a451060b71bc.pdf, https://www.abmp.gov.in/uploads/tariff_orders_master/order_6a45106079326.pdf | 26 Dec 2026 | Checked for full Mumbai port-limit geometry; only the Port Lighterage Anchorage rectangle is found (an anchorage tariff area, not a fishing restriction), so no port-limit zone was added. |
| DG Shipping MS Notice 11 of 2017 (TSS/safety fairway) | https://dgma.gov.in/download/1758280298_68cd3a6a50d60_1754195374-688ee5ae98081-201712220541378197205ms-notice-11of2017-nt.pdf | 26 Dec 2026 | Checked; routing measure, not a static prohibited zone, so not added. |
| National Hydrographic Office - Special Edition 2024 Notice 9 / Special Notice 4C | https://hydrobharat.gov.in/documents/d/guest/special-edition-final-26-dec-24 | 26 Dec 2026 | Checked; temporary/NAVAREA-activated exercise/danger areas and examination anchorages, not permanent zones, so not added. |

## 4. PFZ (Gate E Option A)

| Source | URL | Accessed / verified | What ORCA uses |
|---|---|---|---|
| INCOIS PFZ Advisory (official service page) | https://incois.gov.in/MarineFisheries/PfzAdvisory | 27 Dec 2026 | Official advisory link returned by `compute_pfz`; confirms operational advisories are qualitative and no numeric suitability index/method is published for ORCA's coarse inputs. |
| ESSO-INCOIS-ASG-TR-02(2017), "Automated Identification of Oceanic Fronts for Operational Generation of Potential Fishing Zone (PFZ) Advisories" | https://moeseprints.incois.gov.in/4506/1/ESSO-INCOIS-ASG-TR-02%282017%29.pdf | 27 Dec 2026 | Read during Gate E research (SST 0.3 degC and chlorophyll 0.5 mg/m3 front-detection research thresholds); not adopted because they apply to high-resolution satellite imagery, not ORCA's 9-28 km model fields. |
| INCOIS PFZ technical report 2007 | https://moeseprints.incois.gov.in/3559/1/INCOIS-ASG-PFZ-TR-08-2007.pdf | 27 Dec 2026 | Background method research; no numeric scoring adopted. |
| MOSDAC PFZ document | https://mosdac.gov.in/pfz/assets/documents/pfz.pdf | 27 Dec 2026 | Background method research; no numeric scoring adopted. |

## 5. Standards, formats and technical references used by the implementation

| Reference | URL / location | Accessed / verified | Use |
|---|---|---|---|
| GeoJSON (RFC 7946) | https://geojson.org/ | Inherited from `docs/plan/05_COMMON_REFERENCES.md`; format fixed by contracts | Zone polygons and route LineString (`[lon, lat]` order). |
| OGC NetCDF / CF-style datasets | https://www.ogc.org/standards/netcdf/ | Inherited from `docs/plan/05_COMMON_REFERENCES.md`; dataset format fixed by sources | Reading Copernicus and GEBCO NetCDF files with `xarray` + `h5netcdf`. |
| Great-circle distance / bearing formulas (spherical Earth) | implemented in `backend/app/engines/distance_engine.py` | 28 Dec 2026 | Distance engine and A* heuristic; documented in code and `docs/agent_reports/T5.md`. |
| Liang-Barsky segment/rectangle clipping | implemented in `backend/app/engines/route_astar.py` | 28 Dec 2026 | Final path re-check against GEBCO land cells between cell centres. |

## 6. Project-plan references NOT used in Part 1 runtime

The shared plan (`docs/plan/05_COMMON_REFERENCES.md`) also lists Copernicus
Sentinel-1, Global Fishing Watch AIS, OGC STAC/API-Features, YOLO, PyTorch,
scikit-learn, OpenCV, TensorFlow, QGIS and PostGIS as optional satellite/AIS
verification or Part 2 extensions. They are **not** used by the Part 1 code in
this branch and were not fetched as data sources; they are kept in the project
report as future-scope references only. PostGIS is the W6 candidate and is not
part of the frozen Part 1 build.
