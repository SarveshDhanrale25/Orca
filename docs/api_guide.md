# ORCA API Guide

Base URL in local dev: `http://localhost:8000` (interactive OpenAPI UI at
`/docs`). CORS allows the configured `FRONTEND_ORIGIN` (default
`http://localhost:3000`).

## POST /query

Ask ORCA a question and get a grounded `FinalResponse`.

### Request

```http
POST /query
Content-Type: application/json

{
  "query": "Marine conditions near Mumbai tomorrow 6 AM",
  "language": "en"
}
```

| Field | Type | Values | Notes |
|---|---|---|---|
| `query` | string | required | Natural language, English/Hindi/Marathi. |
| `language` | enum | `en` (default), `hi`, `mr` | Response language; numbers, units and place names stay unchanged. |

Optional query parameter: `stream=true` switches the response to SSE (see
below).

### Response (non-streaming)

```json
{
  "answer": "Mumbai ...: waves 1.2 m, period 8.0 s; wind 18.0 km/h (9.7 knots) ...",
  "language": "en",
  "warnings": [
    {
      "source": "IMD",
      "text": "High waves along the Konkan coast",
      "severity": "warning",
      "issued_at": "2026-12-05T00:00:00+05:30"
    }
  ],
  "risk": null,
  "map_layers": [
    { "type": "marker", "name": "Mumbai", "lat": 18.94, "lon": 72.83 }
  ],
  "evidence": [
    {
      "evidence_id": "ev_...",
      "source": "Copernicus Marine Service (CMEMS)",
      "timestamp": "2026-12-06T06:00:00+05:30",
      "freshness": "fresh",
      "is_fixture": true,
      "coverage": "full",
      "confidence": "medium",
      "reason": null
    }
  ],
  "caveats": [
    "Ocean data comes from demo fixtures, not live data.",
    "Risk models are proposed, requires validation; models require validation."
  ]
}
```

`FinalResponse` fields:

| Field | Meaning |
|---|---|
| `answer` | Template/narrated text in `language`. Every number comes from tool results. |
| `language` | `en` / `hi` / `mr`. |
| `warnings` | Official warnings, always rendered above model-based output. |
| `risk` | Optional risk tool result (level/score/factors/model label) passed through. |
| `map_layers` | Marker plus optional `pfz`, `route`, `geofence` layers. PFZ/route layer names carry the required disclaimers. |
| `evidence` | UI evidence objects (source, IST timestamp, freshness, fixture flag, coverage, confidence, reason). |
| `caveats` | Honest limitations: partial/stale/insufficient/unavailable data, fixtures, required risk/PFZ/route wording. |

Missing location/time or unknown place returns HTTP 200 with an
`insufficient` response: no tool call, no evidence, `answer` asks for the
missing field, and caveats say no data was queried.

### Streaming: POST /query?stream=true

Same request body; response is `text/event-stream`. Each event is a `data:`
line containing one JSON object followed by a blank line:

```
data: {"type": "agent_start", "agent": "data_acquisition"}

data: {"type": "agent_start", "agent": "ocean_ecosystem"}

data: {"type": "tool_start", "tool": "get_ocean_conditions"}

data: {"type": "tool_done", "tool": "get_ocean_conditions"}

data: {"type": "answer", "response": { ...FinalResponse... }}
```

Event types: `agent_start`, `tool_start`, `tool_done`, `answer`. The frontend
consumes these in `frontend/src/lib/api.ts` (`askStream`).

### Examples

```bash
curl -X POST http://localhost:8000/query \
  -H "Content-Type: application/json" \
  -d '{"query":"Marine conditions near Mumbai tomorrow 6 AM","language":"en"}'

curl -N -X POST "http://localhost:8000/query?stream=true" \
  -H "Content-Type: application/json" \
  -d '{"query":"What is the risk near Mumbai tomorrow 6 AM?","language":"en"}'
```

PowerShell:

```powershell
Invoke-RestMethod -Method Post -Uri http://localhost:8000/query `
  -ContentType "application/json" `
  -Body '{"query":"Marine conditions near Mumbai tomorrow 6 AM","language":"en"}'
```

## GET /health

```json
{
  "status": "ok",
  "has_answer": true,
  "data_freshness": {
    "Copernicus Marine Service (CMEMS)": "fresh",
    "Open-Meteo": "fresh"
  }
}
```

`data_freshness` is derived from the most recent answer's evidence; it is empty
before the first query.

Readiness check for Docker: `backend/Dockerfile` runs
`python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health', timeout=3)"`
as its `HEALTHCHECK`, so `docker compose ps` reports the backend as `healthy`
only when this endpoint answers. The `refresh-data` and `refresh-warnings`
services do not run uvicorn, so `docker-compose.yml` disables the inherited
check for them (otherwise they would always be `unhealthy`).

## GET /map/layers

Returns layers for the most recent answer (marker and any PFZ/route/geofence
layers):

```json
{ "layers": [{ "type": "marker", "name": "Mumbai", "lat": 18.94, "lon": 72.83 }] }
```

Returns `{"layers": []}` when no answer exists yet.

## GET /map/geofences

Returns the geofence overlay list for the map (currently a mock placeholder
until A's curated zones are exposed):

```json
{
  "geofences": [
    { "name": "Restricted zone (mock)", "type": "polygon", "coordinates": [] },
    { "name": "EEZ (mock)", "type": "polygon", "coordinates": [] }
  ]
}
```

## GET /evidence

Returns evidence for the most recent answer:

```json
{ "evidence": [ ... ] }
```

Before any answer: `{"evidence": [], "note": "No answer yet."}`.

## Caching and state

- Repeated non-streaming `POST /query` calls with the same query and language
  are served from an in-memory response cache (`api/cache.py`) to save Groq
  quota.
- `api/state.py` stores the last `FinalResponse` in memory for `/map/layers`,
  `/map/geofences`, `/evidence` and `/health`.
- Tool-level Redis caching (optional, `REDIS_URL`) and file freshness live in
  A's data layer; a Redis outage does not break requests.

## Errors

- Invalid request body -> FastAPI 422 validation error.
- Backend tool failure -> still HTTP 200; the affected data is omitted and a
  caveat explains the failure (partial results from other tools are kept).
- HTTP 5xx or unreachable backend -> frontend shows
  "Could not reach ORCA. Please try again." (or the localized equivalent).

## Contracts

JSON schemas live in `contracts/schemas/` (`final_response.schema.json`,
`evidence.schema.json`, `engine_io.schema.json`, `query_request.json`,
`intent.schema.json`). `POST /query` request/response models are in
`backend/app/schemas.py`.
