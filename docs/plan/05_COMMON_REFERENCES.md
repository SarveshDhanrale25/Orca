# Common References for ORCA – Marine Intelligence System

For ORCA, **common references** means the official websites, research papers, technical documentation, standards, datasets and existing marine systems that we use as the foundation for the project.

These references establish:

- Where our marine, satellite and ocean data comes from.
- Which technologies and AI methods we use.
- How we process geographical and oceanographic information.
- How we verify vessels using satellite imagery and AIS data (optional stretch scope).
- How our system compares with existing marine intelligence platforms.

> **Scope note:** The core ORCA deck is a conversational, multi-agent marine decision system (MOSDAC, INCOIS, IMD, Copernicus Marine, GEBCO). The Sentinel-1, Global Fishing Watch and YOLO references below support the optional satellite-to-AIS vessel verification extension. Keep all of them in the report, and prioritise categories 1–3 in the technical presentation.

## 1. Primary references: marine and satellite datasets

| Reference | What it includes | How ORCA uses it |
|---|---|---|
| [Copernicus Sentinel-1](https://dataspace.copernicus.eu/data-collections/copernicus-sentinel-missions/sentinel-1) | SAR satellite imagery, day/night and all-weather radar observations | Detect vessels even when clouds obstruct optical imagery |
| [Copernicus Sentinel data documentation](https://documentation.dataspace.copernicus.eu/Data/SentinelMissions/Sentinel1.html) | Satellite products and technical specifications | Satellite image acquisition and processing |
| [Global Fishing Watch API](https://api-doc.globalfishingwatch.org/our-apis/documentation/) | AIS-based vessel activity, identity, encounters and behaviour | Vessel tracking and AIS information |
| [INCOIS Ocean State Forecast](https://incois.gov.in/oceanservices/osfforecast.jsp) | Waves, winds, currents, swell and sea surface temperature | Ocean condition monitoring |
| [Copernicus Marine Service](https://help.marine.copernicus.eu/en/articles/16733110-how-to-access-and-download-copernicus-marine-data) | Oceanographic datasets in NetCDF and Zarr formats | Ocean current, temperature and other environmental layers |

**Why these matter** – they provide the three major data dimensions of ORCA:

- Satellite data – what is physically visible at sea?
- AIS data – which vessels are transmitting their identity and position?
- Ocean data – what are the environmental conditions around the vessel?

## 2. Technical and GIS references

| Reference | What it includes | Purpose |
|---|---|---|
| [OGC STAC Standard](https://www.ogc.org/standards/stac/) | Structure for discovering and cataloguing geospatial data | Find satellite images by location and time |
| [OGC API – Features](https://www.ogc.org/standards/ogcapi-features/) | Standardised access to geographical features | Exchange geospatial information |
| [GeoJSON](https://geojson.org/) | Format for geographical points, lines and polygons | Represent vessel locations, routes and maritime zones |
| [OGC NetCDF](https://www.ogc.org/standards/netcdf/) | Standardisation of multidimensional scientific data | Work with oceanographic datasets |
| [QGIS](https://qgis.org/) | Open-source GIS software | Spatial analysis and map validation |
| [PostGIS](https://postgis.net/documentation/) | Spatial database extension for PostgreSQL | Store and query vessel positions and geographical data |

## 3. AI and machine learning references

| Reference | What it includes | Application in ORCA |
|---|---|---|
| [YOLO documentation](https://docs.ultralytics.com/) | Real-time object detection models | Detect ships in satellite imagery |
| [PyTorch](https://pytorch.org/docs/stable/index.html) | Deep learning framework | Train and run vessel detection models |
| [Scikit-learn](https://scikit-learn.org/stable/) | Machine learning algorithms | Anomaly detection and vessel behaviour classification |
| [OpenCV](https://opencv.org/) | Image processing and computer vision | Satellite image preprocessing |
| [TensorFlow](https://www.tensorflow.org/) | Machine learning framework | Alternative framework for model development |

**Important AI applications:**

1. Ship detection from Sentinel-1 SAR imagery.
2. Satellite-to-AIS vessel matching.
3. Detection of vessels without corresponding AIS signals.
4. Identification of unusual vessel movements.
5. Vessel behaviour and risk classification.

These are technical references for implementation, not evidence that a particular model will achieve a specific accuracy.

## 4. Existing marine surveillance systems for reference

| Existing system | What it provides |
|---|---|
| [Global Fishing Watch](https://globalfishingwatch.org/) | Global fishing activity and vessel monitoring |
| [MarineTraffic](https://www.marinetraffic.com/) | AIS-based vessel tracking and maritime information |
| [INCOIS](https://incois.gov.in/) | Ocean information, forecasts and marine advisories |
| [European Maritime Safety Agency](https://www.emsa.europa.eu/) | Maritime safety, vessel monitoring and surveillance services |
| [International Maritime Organization](https://www.imo.org/) | International maritime standards and regulations |

These systems serve as benchmarks. ORCA's proposed distinguishing feature is the integration of multi-source marine evidence (and, optionally, satellite-based vessel detection with AIS verification) rather than relying on a single source.

## 5. Final project reference list (10 core references)

For the SIH project report and final presentation, include these:

1. Copernicus Sentinel-1 SAR Satellite Data Documentation.
2. Copernicus Data Space Ecosystem Documentation.
3. Global Fishing Watch API Documentation.
4. INCOIS Ocean State Forecast Documentation.
5. Copernicus Marine Service Data Documentation.
6. Open Geospatial Consortium (OGC) STAC Standard.
7. OGC API – Features Standard.
8. GeoJSON Technical Specification.
9. YOLO Object Detection Documentation.
10. PyTorch Deep Learning Documentation.

## 6. What a reference section demonstrates

| Reference category | What it proves |
|---|---|
| Dataset references | Our data has identifiable sources |
| Research references | Our approach has a scientific foundation |
| Technical references | Our architecture follows established standards |
| AI references | Our AI implementation uses documented technologies |
| Existing systems | We have studied existing solutions |
| Regulatory references | We understand relevant maritime standards |

## 7. Important points for ORCA

- Sentinel-1 SAR is particularly useful in cloudy and low-light conditions, but it does not guarantee detection of every vessel.
- AIS information is not complete ground truth. Some vessels may not transmit AIS, and transmitted information can be inaccurate.
- INCOIS provides actual ocean forecasts, including waves, currents, winds and temperature.
- Global Fishing Watch API access has usage conditions, including a non-commercial restriction. Check its licensing before using it in a commercial ORCA deployment.

## Recommendation

Keep all five categories of references in the detailed ORCA project report, but prioritise the first three categories in the technical presentation.

The most important references to establish ORCA's flagship innovation are **Sentinel-1, Global Fishing Watch AIS data, OGC STAC and YOLO object detection**. Together, they provide a foundation for the satellite-to-AIS vessel verification workflow.
