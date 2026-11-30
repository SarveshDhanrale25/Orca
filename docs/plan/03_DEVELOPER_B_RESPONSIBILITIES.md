# Developer B – Agents & Experience

**Mission:** Turn a natural-language question into a clear, explainable answer the user can trust.
B owns everything the user *sees and talks to*: the Supervisor, the specialist agents, the LLM layer, the API, and the full frontend (chat, voice, map, multilingual, evidence panel).

**Owns:** `supervisor/`, `agents/`, `llm/`, `i18n/`, `api/`, `main.py`, `frontend/`, `docs/agent_design.md`, `docs/api_guide.md`

## What B consumes from A

B never computes risk, PFZ, routes or geofences. B calls A's functions as **tools** (see `02_DEVELOPER_A_RESPONSIBILITIES.md`) and presents the results. Until A's real engines are ready, B develops against `contracts/sample_payloads/` mocks.

**Hard rule for B:** the LLM must never invent a number. Every figure in an answer comes from a tool result, and official warnings are always shown first.

## Task list

### Phase 0 – Contracts & scaffold (Nov 30 – Dec 2)
- [ ] With A: finalise `contracts/` (especially `final_response.schema.json`: answer, map layers, risk, PFZ, route, evidence)
- [ ] FastAPI skeleton: `main.py`, `routes_health.py`, `POST /query` returning a mock response
- [ ] Next.js + TypeScript + Tailwind scaffold; API client generated from `openapi.yaml`
- [ ] Mock server/mocks so the frontend runs without the backend

### Phase 1 – Interface & first flow (Dec 3 – Dec 9)
- [ ] Chat UI: `ChatWindow`, `MessageBubble`, loading and error states
- [ ] MapLibre `MapView` showing a marker for the queried location
- [ ] `intent_parser.py`: extract intent, location (e.g. "near Mumbai"), time (e.g. "tomorrow 6 AM", IST → UTC)
- [ ] `llm/client.py` + `tool_registry.py` (register A's tools with typed schemas)
- [ ] First working vertical slice: *"Marine conditions near Mumbai tomorrow 6 AM?"* → parse → call A's `get_ocean_conditions` → text answer with source + timestamp
- [ ] Start `evaluation/scenarios.yaml` (B's half: language, ambiguity, hallucination-trap queries)

### Phase 2 – Agents, evidence panel & risk UI (Dec 10 – Dec 16)
- [ ] `planner.py` + `orchestrator.py`: route a query to the right agents; timeouts, retries, partial-failure handling
- [ ] Five agents with prompts in `llm/prompts/`: Data Acquisition, Ocean & Ecosystem, Weather & Hazard, Geospatial, Decision/Risk/Route
- [ ] `response_assembler.py`: merge agent outputs into `final_response`; official warnings first, caveats and confidence included
- [ ] **Evidence panel**: source, timestamp, freshness tag, coverage, conflicts
- [ ] `RiskIndicator` and `WarningBanner` components
- [ ] `PFZLayer` on the map with the label "suitability, not guarantee of fish presence"

### Phase 3 – Integration & multilingual (Dec 17 – Dec 23)
- [ ] Swap mocks for A's real tools; fix schema mismatches together with A
- [ ] `RouteLayer` and geofence overlays on the map; "not a guaranteed safe route" disclaimer
- [ ] Multilingual: `locales/` (en, hi, mr), language detection, `translate.py`; keep numbers/units/place names intact when translating
- [ ] Voice: `VoiceButton` + `speech.py` (STT/TTS) – cut first if time is short
- [ ] Layer toggles, mobile-friendly layout, error and "data stale" messaging

### Phase 4 – Testing & rehearsal (Dec 24 – Dec 31)
- [ ] Run `scripts/run_scenarios.py`; fix prompt/agent/UI issues only
- [ ] Hallucination checks: ask about areas/times with no data and confirm ORCA says so
- [ ] Write `docs/demo_script.md` with A (exact queries, expected output, fallback plan)
- [ ] Rehearse the live demo end to end; record a backup screen recording
- [ ] Finish `docs/agent_design.md` and `docs/api_guide.md`

## Definition of done (B)
- Every answer shows sources and timestamps; no unsupported claims
- An official warning always appears above any model-based output
- If a tool fails or data is stale, the user gets a clear message, not a guess
- Works in English, Hindi and Marathi for the demo scenarios
- Demo runs from `docker compose up` on a single laptop

## Key risks for B
| Risk | Response |
|---|---|
| LLM hallucination | Tool-grounded answers only; assembler rejects any number not in tool output |
| Waiting on A's data | Build on mocks from day 1; agree schemas by Dec 2 |
| Slow responses | Stream the answer; show agent progress; cache repeated queries |
| Scope creep (voice, fancy maps) | Order of priority: chat → evidence panel → map → multilingual → voice |

## Shared with A
- `contracts/` changes, integration tests, `evaluation/scenarios.yaml`, `docs/architecture.md`, `docs/demo_script.md`, final reference list
- Daily 15-minute sync; Friday integration session; code freeze Dec 27
