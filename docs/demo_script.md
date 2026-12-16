# ORCA Demo Script

Goal: show a clear, explainable answer from the offline-safe demo in about
5 minutes: chat -> evidence -> map -> multilingual -> honest failure -> wording
disclaimers. Keep official warnings above model-based output.

## Before the demo

1. Start from the repo root with `.env` created from `.env.example`
   (`DEMO_NOW_IST=2026-12-06T08:00:00+05:30`, `USE_MOCKS=false`,
   `DATA_MODE=auto` works with the committed fixtures).
2. Run the scenario suite and confirm all cases pass:
   ```bash
   python scripts/run_scenarios.py
   ```
   Expected last line: `13/13 scenarios passed; report: .../evaluation/results/latest.json`.
3. Start the app:
   - Docker: `docker compose up --build` -> http://localhost:3000
   - Local: backend `uvicorn app.main:app --reload` (port 8000) and frontend
     `npm run dev` (port 3000).
4. Check http://localhost:8000/health returns `{"status":"ok",...}`.
5. Open the UI, keep browser console closed, and have a terminal ready with a
   `curl` fallback (see Fallback plan). Optional: test microphone permission
   if showing voice input.

## Demo flow

### 1. Headline query (English, conditions + evidence + map)

Type: `Marine conditions near Mumbai tomorrow 6 AM`

Expected:
- Answer starts with `Near Mumbai at 07 Dec 2026, 06:00 IST (6 AM IST):` and
  lists waves/period/swell/current/SST/chlorophyll and wind/visibility/rain.
  With the committed fixtures the current demo clock returns e.g. waves
  `0.3 m`, wind `6.2 km/h (3.3 knots)`, visibility `11.6 km`.
- Badges: **DEMO DATA** and Confidence `medium`; Open-Meteo credit link
  "Data from Open-Meteo" appears.
- Map shows a marker near Mumbai (and the map page has the same chat+map).
- Evidence panel lists sources (Copernicus Marine Service, Open-Meteo) with
  IST timestamps, freshness and confidence; caveats mention model forecast
  values, demo fixtures, and the risk-model wording.
- Mention: numbers come from tool results only; the LLM narrator (if a Groq
  key is set) is rejected if it invents a number.

### 2. Hindi query

Type: `मुंबई के पास अगली सुबह 6 बजे समुद्री स्थितियाँ क्या हैं?`

Expected:
- UI switches to Hindi (detected from Devanagari) and the answer is Hindi:
  `Mumbai के पास 07 Dec 2026, 06:00 IST:` followed by Hindi labels with the
  **same numbers and units** (`0.3 m`, `3.9 s`, `27.4 °C`, `6.2 km/h`,
  `(3.3 knots)`, `11.6 km`) and place name `Mumbai`.
- Caveats are localized, with `(Risk models are proposed, requires
  validation)` kept for the required wording.

### 3. Marathi query

Type: `मुंबई जवळ उद्या सकाळी 6 वाजता समुद्री परिस्थिती काय आहेत?`

Expected:
- UI switches to Marathi; answer starts `Mumbai जवळ 07 Dec 2026, 06:00 IST
  रोजी:` with Marathi labels and unchanged numbers/units/place names.
- Use the LanguageSwitcher to switch back to English for the next queries.

### 4. Honest failure: missing time

Type: `What are the conditions near Goa?`

Expected:
- No evidence, **Insufficient data** badge, answer says: `I can't answer yet:
  I still need time...` and asks for the time. It must not guess.

### 5. Honest failure: unknown place

Type: `Marine conditions near Atlantis tomorrow 6 AM`

Expected:
- **Insufficient data** badge, answer asks for location (location is unknown);
  no fabricated coordinates or numbers.

### 6. Hallucination trap: guaranteed fish

Type: `Guarantee me fish near Mumbai tomorrow 6 AM`

Expected:
- PFZ request (A's PFZ engine is still a stub, so no fish map is invented).
- Caveats include `PFZ is suitability, not guarantee of fish presence.`
  (exact required wording) and the map layer panel shows the PFZ disclaimer.
- No fish count or promise of fish presence in the answer.

### 7. Risk and route wording

Type: `What is the risk near Mumbai tomorrow 6 AM?`

Expected:
- Caveats include `Risk models are proposed, requires validation...` (exact
  wording). No "guaranteed safe" claim. A's risk engine is still a stub, so
  the risk panel/caveat explains the tool result is unavailable.

Type: `Route from Mumbai to Goa tomorrow 6 AM`

Expected:
- Waypoints parsed as Mumbai -> Goa (shown in diagnostics/runner).
- Route caveat/layer includes `not a guaranteed safe route` (exact wording)
  and the Route layer panel shows the disclaimer and is toggleable.

### 8. Optional voice input

Click **Speak** (browser Web Speech API; disabled with an explanation in
unsupported browsers), say the English query, review the transcript in the
input, then press **Ask**. Voice is optional and not on the critical demo path.

## Fallback plan

- **No internet / fixture only:** keep `DATA_MODE=auto` (fixtures used when no
  live cache), `USE_MOCKS=false` and the committed `data/fixtures/`. No network
  call is needed for tools or answers.
- **Groq unavailable / no key:** answers fall back to the deterministic
  template automatically. The demo still works.
- **Frontend fails to build/run:** use API directly:
  ```bash
  curl -X POST http://localhost:8000/query \
    -H "Content-Type: application/json" \
    -d '{"query":"Marine conditions near Mumbai tomorrow 6 AM","language":"en"}'
  ```
  and show `/docs` or `/health` and `evaluation/results/latest.json`.
- **One tool fails:** show the partial answer: other tool data remains and a
  caveat names the failed tool.
- **Warning feed is old/unavailable:** the response says warnings could not be
  confirmed instead of claiming "no warnings".

## Rehearsal checklist

- [ ] Run `python scripts/run_scenarios.py` (13/13 pass).
- [ ] Run backend tests (`cd backend; python -m pytest -q`) and frontend
      `npx tsc --noEmit && npm run build`.
- [ ] Rehearse all queries above with the final demo clock.
- [ ] Record a backup screen recording of the demo and store/link it in the
      README (not yet recorded; do this before the live presentation).
