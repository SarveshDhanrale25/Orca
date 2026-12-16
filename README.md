# ORCA - Marine Ecosystem Reasoning with Collaborative Agents

ORCA answers natural-language questions about marine conditions, weather hazards,
risk, Potential Fishing Zones (PFZ) and routes along the Indian coast (demo
region: Mumbai to Goa). Every number comes from a tool result, official warnings
are always shown first, and missing, stale or failed data is stated plainly.

## What is in this repository

| Part | Tech | Owner |
|---|---|---|
| `backend/` | FastAPI, Pydantic, xarray/NetCDF, Groq (optional) | B: API, supervisor, agents, i18n; A: data layer, connectors, engines |
| `frontend/` | Next.js 14, TypeScript, Tailwind, MapLibre GL | B |
| `contracts/` | JSON schemas + OpenAPI | A + B |
| `data/` | committed fixtures (`data/fixtures`), curated geofences, live cache (git-ignored) | A |
| `evaluation/` | `scenarios.yaml` + scenario runner reports | A + B |
| `docs/` | setup, data sources, agent design, API guide, demo script | A + B |

Main flow: `POST /query` -> `intent_parser` -> `planner` -> `orchestrator`
(parallel tool calls with timeout/retry) -> `narrator` (Groq rephrasing with a
number guard, falls back to the template) -> `response_assembler` -> UI (SSE
streaming supported).

## Quick start (offline demo)

The committed fixtures in `data/fixtures/` let the full pipeline run without
internet or API keys.

### 1. Environment file

```bash
cp .env.example .env
```

Defaults in `.env.example` are demo-friendly: `DATA_MODE=auto`,
`USE_MOCKS=false` (A's real tools over fixtures), and
`DEMO_NOW_IST=2026-12-06T08:00:00+05:30` so "tomorrow 6 AM" lands inside the
frozen fixtures. `GROQ_API_KEY` is optional; without it the deterministic
template answer is used. Never commit `.env`.

### 2. Run everything with Docker Compose

```bash
docker compose up --build
```

- UI: http://localhost:3000
- API docs: http://localhost:8000/docs
- Health: http://localhost:8000/health

The compose file runs `backend`, `frontend`, `redis`, and the data/warning
refresh jobs. The frontend build arg `NEXT_PUBLIC_API_URL` defaults to
`http://localhost:8000`; set it if you change `BACKEND_PORT`.

### 3. Or run locally for development

Backend (Python 3.11+, 3.12 recommended):

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r backend/requirements.txt pytest httpx jsonschema referencing pyyaml
cd backend
python -m uvicorn app.main:app --reload
```

Frontend (Node 20+):

```bash
cd frontend
npm install
npm run dev
```

The frontend calls `NEXT_PUBLIC_API_URL` (default `http://localhost:8000`).

### 4. Tests and evaluation

```bash
# Backend unit + integration tests (run from backend/)
python -m pytest -q

# Frontend type check and production build
cd frontend && npx tsc --noEmit && npm run build

# Evaluation scenarios (run from the repo root)
python scripts/run_scenarios.py
```

`scripts/run_scenarios.py` runs `evaluation/scenarios.yaml` against the real
tools over offline fixtures with the frozen demo clock, prints pass/fail per
case, and writes `evaluation/results/latest.json` (git-ignored). Use `--mocks`
to use the built-in mock tools or `--use-llm` to allow the Groq narrator.

## Demo queries

English:
- `Marine conditions near Mumbai tomorrow 6 AM`
- `What is the risk near Mumbai tomorrow 6 AM?`
- `What is the PFZ near Mumbai tomorrow 6 AM?`
- `Route from Mumbai to Goa tomorrow 6 AM`
- `What are the conditions near Goa?` (missing time -> asks for it)
- `Marine conditions near Atlantis tomorrow 6 AM` (unknown place -> no guess)

Hindi: `मुंबई के पास अगली सुबह 6 बजे समुद्री स्थितियाँ क्या हैं?`

Marathi: `मुंबई जवळ उद्या सकाळी 6 वाजता समुद्री परिस्थिती काय आहेत?`

See `docs/demo_script.md` for the full walkthrough and fallback plan.

## UI behaviour rules

- Official warnings are rendered above any model-based output.
- Every figure in an answer comes from tool results; the LLM narrator is
  rejected by `passes_number_guard` if it invents a number.
- Evidence shows source, timestamp (IST), freshness, coverage, confidence and
  reason. Fixture evidence is labelled **DEMO DATA**.
- Open-Meteo values show the credit link "Data from Open-Meteo".
- Required wording is kept: PFZ = "suitability, not guarantee of fish
  presence"; routes = "not a guaranteed safe route"; risk models = "proposed,
  requires validation".
- Hindi/Marathi answers keep numbers, units and place names unchanged.
- Stale or insufficient data gets a visible badge and a plain explanation.
- Voice input uses the browser Web Speech API where supported (optional); the
  backend adapter in `backend/app/i18n/speech.py` supports Groq Whisper when a
  key is configured.

## Known current limits

- A's risk/PFZ/route engines are still stubs in `backend/app/tools/stubs.py`:
  they return an honest `error` envelope and a caveat, while the supervisor,
  wording, map layers and UI are ready to consume real results.
- Geofence zones start empty by design until official polygons are curated
  (`data/geofences/README.md`).
- The demo needs a backup screen recording before rehearsal; see
  `docs/demo_script.md`.

## Documentation

- `docs/data_sources.md` - sources, licences, fixture/cache rules, warnings
- `docs/agent_design.md` - supervisor, agents, tools, numbers guard, i18n
- `docs/api_guide.md` - endpoints, streaming events, examples
- `docs/demo_script.md` - rehearsal queries, expected output, fallback plan
- `docs/references.md` / `docs/architecture.md` - shared reference docs
  (maintained by A)
