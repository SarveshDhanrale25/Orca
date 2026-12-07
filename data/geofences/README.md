# Geofence zones

`zones.geojson` is the ONLY place restricted / protected / seasonal zones live. The engine reads it; nothing is hard-coded.

## Rules
1. A zone is added only with an official source (`source_url`): a gazette, a ministry order or an official dataset.
2. If the boundary is read from a scan or is approximate, set `"verified": false`. The app then tells the user.
3. An empty file means "not checked": the tools answer `insufficient_data`, never "all clear".
4. Coordinates are lon, lat (GeoJSON order), decimal degrees, WGS84.

## One zone
```json
{ "type": "Feature",
  "geometry": { "type": "Polygon", "coordinates": [[[lon, lat], [lon, lat], [lon, lat], [lon, lat]]] },
  "properties": {
    "zone_id": "mh_malvan_core", "name": "Malvan Marine Sanctuary (core)",
    "zone_type": "protected_area",            // restricted | eez_boundary | protected_area | port_limit | other_official
    "authority": "Government of Maharashtra", "source_url": "https://...",
    "verified": true,                          // false = approximate boundary
    "applies_to": "all fishing vessels",       // optional, shown to the user
    "season": { "start": "06-01", "end": "07-31" }   // optional, repeats every year, both days inclusive
  } }
```
