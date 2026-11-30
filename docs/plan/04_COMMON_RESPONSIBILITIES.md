# ORCA – Common (Shared) Responsibilities

Everything in this file is owned by **both A and B**. Individual tasks are in:
- `02_DEVELOPER_A_RESPONSIBILITIES.md`
- `03_DEVELOPER_B_RESPONSIBILITIES.md`

Project references are in `docs/references.md`; repository layout is in `01_FILE_STRUCTURE.md`.

---

## 1. Shared deliverables

| # | Deliverable | Location | Deadline | Lead | Reviewer |
|---|---|---|---|---|---|
| 1 | API contracts and JSON schemas (frozen) | `contracts/` | Dec 2 | A (schemas) / B (OpenAPI) | Both |
| 2 | Docker Compose environment (one-command run) | `docker-compose.yml`, `Makefile` | Dec 3 | A | B |
| 3 | `.env.example` and config loader | `.env.example`, `backend/app/config.py` | Dec 3 | A | B |
| 4 | Integration tests (query → response) | `backend/tests/integration/` | Dec 20 | B | A |
| 5 | Scenario suite and runner | `evaluation/scenarios.yaml`, `scripts/run_scenarios.py` | Dec 24 | Both | Both |
| 6 | Architecture document | `docs/architecture.md` | Dec 16 | A | B |
| 7 | Demo script and backup recording | `docs/demo_script.md` | Dec 29 | B | A |
| 8 | Final reference list | `docs/references.md` | Dec 29 | A | B |
| 9 | README with setup and run steps | `README.md` | Dec 29 | B | A |

---

## 2. Working agreement

| Topic | Rule |
|---|---|
| Branches | `main` (always demo-able) ← `dev` ← `feat/a-*`, `feat/b-*` |
| Pull requests | Every PR into `dev` is reviewed by the *other* developer within 24 hours |
| Commit style | `type(scope): message`, e.g. `feat(engines): add geofence check` |
| Contracts | Any change to `contracts/` needs both approvals and a note in the PR |
| Secrets | Never commit `.env`, API keys or raw datasets (`data/raw`, `data/processed` are git-ignored) |
| Daily sync | 15 minutes: done / next / blocked |
| Weekly integration | Every Friday: merge `dev`, run the scenario suite, fix breakages together |
| Code freeze | `main` frozen from **Dec 27**; only bug fixes after that |

---

## 3. Shared design principles (non-negotiable)

1. **Evidence first.** Every answer shows its sources and timestamps.
2. **Deterministic numbers.** Risk, PFZ, distance and routes come from A's engines, never from the LLM.
3. **Official warnings take precedence** over any model-based output.
4. **Honest uncertainty.** Stale, missing or conflicting data is flagged, not hidden.
5. **Careful wording.** PFZ means suitability, not guaranteed fish presence. Routes are not guaranteed safe. Risk models are "proposed, requires validation".
6. **Offline-safe demo.** The demo must work from `data/fixtures/` if the internet or an API fails.

---

## 4. Combined timeline

| Phase | Dates | A focuses on | B focuses on | Joint checkpoint |
|---|---|---|---|---|
| 0. Contracts & setup | Nov 30 – Dec 2 | Docker/PostGIS, source access check | FastAPI + Next.js scaffold, mocks | Contracts frozen |
| 1. First connector & interface | Dec 3 – Dec 9 | INCOIS + IMD connectors, normaliser | Chat UI, intent parser, LLM tool wiring | Mumbai 6 AM query works end to end |
| 2. Engines & evidence | Dec 10 – Dec 16 | Risk, PFZ, geofence, quality gate | Agents, planner, evidence panel, risk UI | Risk answer with evidence on screen |
| 3. Integration & multilingual | Dec 17 – Dec 23 | A* route, fallbacks, caching | Route/PFZ map layers, Hindi/Marathi, voice | Full feature set merged |
| 4. Testing & rehearsal | Dec 24 – Dec 31 | Scenario fixes, freeze fixtures | Hallucination checks, demo rehearsal | Dress rehearsal on Dec 29 |

**Priority order if time runs short (cut from the bottom):**
Chat answer with evidence → risk indicator → map → PFZ → route → multilingual → voice.

---

## 5. Definition of done (whole project)

- [ ] `docker compose up` starts the full system on a clean laptop
- [ ] The headline query *"What are the marine conditions near Mumbai tomorrow at 6 AM?"* returns an answer, map data, risk indicator, PFZ info, and an evidence panel
- [ ] All scenarios in `evaluation/scenarios.yaml` run; failures are documented
- [ ] A query with no available data gets an honest "insufficient data" response
- [ ] Works in English, Hindi and Marathi for the demo scenarios
- [ ] Documentation complete: README, architecture, data sources, agent design, API guide, demo script, references
- [ ] Backup demo recording stored in the repo or linked in the README

---

## 6. Shared risk register

| Risk | Impact | Owner | Mitigation |
|---|---|---|---|
| Data source has no usable API or needs approval | Blocks connectors | A | Check access in Phase 0; use fixtures |
| Conflicting or stale data | Wrong answers | A | Conflict detector and freshness gate; flag in UI |
| LLM hallucination | Loss of trust | B | Tool-grounded answers; assembler rejects unsupported numbers |
| Contract mismatch between A and B | Integration delays | Both | Freeze schemas early; test against sample payloads |
| Scope creep | Missed deadline | Both | Follow the priority order above |
| Live demo failure | Embarrassment | Both | Fixtures, backup recording, rehearsal on Dec 29 |
| Licence limits (e.g. Global Fishing Watch API is non-commercial) | Compliance | A | Record licences in `docs/data_sources.md` |
