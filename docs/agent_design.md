# ORCA Agent Design (Developer B)

ORCA turns a natural-language question into a grounded, explainable answer.
The LLM may rephrase text, but it never supplies facts: numbers, warnings,
evidence and map layers come only from deterministic tool results.

## Request flow

```
POST /query
  -> intent_parser.parse_intent(query)
  -> planner.plan(intent)
  -> orchestrator.run_planned_tools(intent, tools)   # parallel, timeout + 1 retry
  -> response_assembler.assemble(...)                # template, warnings first
  -> narrator.narrate(...)                           # optional Groq rephrase + number guard
  -> FinalResponse {answer, language, warnings, risk, map_layers, evidence, caveats}
```

`POST /query?stream=true` runs the same steps through
`api/streaming.py` and emits SSE events (`agent_start`, `tool_start`,
`tool_done`, `answer`).

## Intent parsing (`app/supervisor/intent_parser.py`)

- Detects intent kind from English, Hindi and Marathi keywords, in priority
  order: `route`, `pfz`, `risk`, `conditions`.
- Extracts places from a small gazetteer (English and Devanagari aliases):
  Mumbai, Goa, Kochi, Chennai, Visakhapatnam, Mangalore, Ratnagiri, Porbandar.
  A query without a place gets `kind="unknown"` and `missing` includes
  `location` - the parser never guesses a place.
- Parses time in IST from English (`tomorrow 6 AM`, `today 17:30`) and
  Hindi/Marathi (`कल सुबह 6 बजे`, `उद्या सकाळी 6 वाजता`), including Devanagari
  digits. Time is emitted as ISO-8601 with `+05:30`; missing time is listed in
  `missing` and the user is asked instead of assuming a time.
- Route queries with two places populate `origin_*` and `destination_*`;
  single-place queries leave them `null`.
- When `DEMO_NOW_IST` is set, "today"/"tomorrow" are counted from that clock so
  frozen fixtures work on any real day.

## Planner (`app/supervisor/planner.py`)

A fixed deterministic mapping from intent to agents and A tools:

| Intent | Agents | Tools |
|---|---|---|
| `conditions` | data_acquisition, ocean_ecosystem, weather_hazard | `get_ocean_conditions`, `get_weather_hazards` |
| `risk` | decision_risk_route | `compute_risk` |
| `pfz` | decision_risk_route | `compute_pfz` |
| `route` | geospatial, decision_risk_route | `check_geofence`, `compute_route` |

Unknown intent or missing location/time returns `ok=False`; the orchestrator
responds with `insufficient(...)` and no tool calls.

## Orchestrator (`app/supervisor/orchestrator.py`)

- Builds tool arguments from the intent (`_tool_args`), including route start
  and end points. Missing values are passed as `None`; the tool reports the
  failure and it becomes a caveat, never a guess.
- Runs planned tools in parallel (`asyncio.gather` + `asyncio.to_thread`),
  each with an 8 s timeout and exactly one retry with backoff. Failures return
  `{"error": "..."}` rather than raising.
- `build_response` merges results through the assembler and adds partial
  failure caveats while keeping successful tools' data.
- `handle_query` optionally calls the narrator; streaming reuses
  `run_planned_tools` and `build_response` so both paths behave identically.

## Specialist agents (`app/agents/`)

Five thin LLM wrappers over A's tools, each with a versioned system prompt in
`app/llm/prompts/`:

- `data_acquisition` - plans/fetches tool data
- `ocean_ecosystem` - waves/currents/SST/chlorophyll interpretation
- `weather_hazard` - wind/rain/visibility and official warnings
- `geospatial` - geofences and route geometry
- `decision_risk_route` - risk, PFZ and route presentation with disclaimers

`base_agent.py` loads the prompt, exposes only `allowed_tools`, and caps tool
loops at `max_steps`. The demo path uses the deterministic planner/orchestrator
rather than relying on the LLM to choose tools.

## Tool registry (`app/llm/tool_registry.py`)

- Typed JSON schemas mirror `contracts/schemas/engine_io.schema.json`.
- `call_tool(name, **kwargs)` routes to built-in mocks when `USE_MOCKS=true`,
  otherwise imports A's public facade `app.tools` (only those 7 names).
- Every tool result is JSON-serialisable and carries evidence; failures use an
  `error` envelope.

## Response assembler (`app/supervisor/response_assembler.py`)

- Collects official warnings first from `get_weather_hazards` (issuer, headline,
  severity, valid_from).
- Converts A's rich evidence into the UI evidence object and adds honest
  caveats for unavailable/partial/insufficient data, stale or aging evidence,
  fixture data, and unconfirmed warning feeds.
- Builds the template answer only from `build_facts` display-unit numbers
  (wind shown as both km/h and knots). No value is invented.
- Always includes the required risk wording and, when present, PFZ/route
  caveats and layer names with the exact disclaimers:
  - "suitability, not guarantee of fish presence"
  - "not a guaranteed safe route"
  - "proposed, requires validation"
- Localises the answer and standard caveats into English, Hindi and Marathi via
  `app/i18n/translate.py`, keeping numbers, units and place names unchanged.

## Number guard and narrator (`app/supervisor/narrator.py`)

- If Groq is configured and facts exist, the narrator asks for a short
  rephrasing in the requested language.
- `passes_number_guard` extracts every number from the LLM text and compares it
  to the facts/tool outputs; invented numbers reject the LLM output and the
  template answer is used.
- Any LLM error or timeout also falls back to the template, so the demo works
  offline.

## Multilingual layer (`app/i18n/`)

- `translate.py`: language detection (script + Hindi/Marathi markers), digit
  normalisation, localised templates, missing-field labels and the
  number-preservation helper.
- `speech.py`: optional Groq Whisper speech-to-text adapter; server-side TTS is
  intentionally not configured (browser `speechSynthesis`/Web Speech handles
  voice input in `VoiceButton`). All speech failures raise `SpeechError` and
  never break chat.

## Frontend flow (B)

- `ChatWindow` manages messages, language, SSE streaming progress and errors.
- `MessageBubble` renders warnings first, then the answer, badges (DEMO DATA,
  confidence, Open-Meteo credit, stale, insufficient), risk indicator, evidence
  panel and caveats.
- `LanguageSwitcher` switches en/hi/mr; `lib/i18n.ts` holds UI strings and
  detects Devanagari input to follow the user's language.
- `VoiceButton` uses browser speech recognition where supported and fills the
  input box for review before sending.
- `MapView` shows the queried marker and layer panels/toggles for PFZ, route
  and geofence layers with their disclaimers.

## Failure handling summary

| Situation | Behaviour |
|---|---|
| Missing location/time | Ask for it; no tool call, no guess |
| Tool timeout/exception | One retry, then caveat; other tools still shown |
| Tool `status="insufficient_data"` | No numbers from that tool; caveat says not enough data |
| Stale/aging evidence | Caveat + stale badge in UI |
| Fixture evidence | `is_fixture=true`; DEMO DATA badge; caveat |
| LLM failure or invented number | Fall back to deterministic template |
| Speech unsupported/failed | Button disabled or inline error; typing still works |

## Extending

- Add a place: `PLACES` and `PLACE_ALIASES` in `intent_parser.py`.
- Add a keyword: `KEYWORDS` in `intent_parser.py`.
- Add a scenario: append to `evaluation/scenarios.yaml` and run
  `scripts/run_scenarios.py`.
- Add UI text: add the key to all three `frontend/src/locales/*.json` files.
