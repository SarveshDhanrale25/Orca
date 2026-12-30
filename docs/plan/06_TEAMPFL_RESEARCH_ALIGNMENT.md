# Teampfl Research Alignment (Reference Only)

**What this is.** A comparison between the ORCA research dossier at
`https://teampflresearch.vercel.app/index.html` (local saved text consulted on
26 Dec 2026: teampfl data-sources text sections 41-60, doc3 text section 22) and the
current ORCA code/specs. It is a planning aid, **not** a contract, a source of
thresholds, or an approved rule. Where the dossier gives example numbers they
are explicitly marked illustrative and are **not** used.

The dossier was requested to make ORCA's planning and Gate B / T4 quality gate
more advanced without weakening contracts, honesty labels or provenance.

## 1. Quality gate: dossier vs ORCA (T4, 26 Dec 2026)

| Dossier idea | Where it appears | ORCA status | Why / next step |
|---|---|---|---|
| Report disagreement instead of choosing a source | Doc 3 s22, Data s57 | **Implemented (engine)** | `detect_conflicts()` flags `{variable, values, resolution: "flagged_not_resolved"}`; never selects a winner. |
| Agreement / disagreement bands (illustrative 0.3 C / 1.0 C) | Doc 3 s22 | **Not adopted** | No official/user-approved tolerance exists; contracts are law. `tolerance` defaults to `None` = any non-zero cross-source difference flagged; an approved tolerance is a relative difference, not an absolute invented band. |
| Consider time difference, distance, resolution, observation vs forecast, quality flags, provider methodology | Doc 3 s22, Data s57 | **Partially implemented (context only)** | `detect_conflicts()` reports `valid_at`, `data_kind` and `resolution_km` differences in the check `detail`; `QualityCheck`/conflict schema has no fields for them. Distance between evidence locations and quality flags need a contract change. |
| Data freshness ages: observation / forecast / retrieval ages, variable-specific thresholds | Data s41 | **Partially represented** | Evidence carries `freshness.status` (`fresh/aging/stale/unknown`) + `age_minutes`, computed per source in connectors; thresholds are settings, not one global rule. Separate observation/forecast/retrieval ages are **not** in `contracts/schemas/evidence.schema.json`; adding them requires approval. Unknown status (fixtures/static) passes with a demo-data/static note, never treated as live. |
| Provenance for every derived result: preserve input evidence ids, method + version | Data s46 | **Implemented for tool outputs; partial for derived products** | Every measurement must carry `evidence_ids` (evidence contract); `check_provenance()` validates evidence fields, duplicate ids and optional measurement links. A formal derived-product lineage object (`method_version`, `software_version`, `generated_at`) is not in the contract yet; tools carry `function`, `inputs_used`, `reason`, `limitations`. |
| Data quality states: `VALID`, `SUSPECT`, `MISSING`, `STALE`, `INVALID`, `UNAVAILABLE` | Data s56 | **Mapped, not copied** | ORCA uses its contract enums (`status` ok/partial/insufficient_data/error; freshness; coverage; confidence) plus caveats. A separate six-state field would duplicate/conflict with contracts unless approved. |
| Caching levels (metadata, forecast, warning short-lived) | Data s58 | **Partially implemented** | Redis optional tool cache for conditions/weather; warnings cache configured; refresh is prefetch. No multi-tier metadata cache yet. |
| Dataset/variable registry, unit normalisation, CRS, availability service, fallback matrix | Data s47-54 | **Partial / roadmap** | `backend/app/catalog/source_registry.py` records source licence/update cadence; normalisation is centralised in `backend/app/processing/normaliser.py`; WGS84 lat/lon and IST contracts. Variable-level registry, availability probe and fallback matrix are Part 2 planning items and must not silently switch sources — any fallback needs explicit evidence disclosure and approval. |

## 2. What was adopted for T4 (and Gate B proposal)

1. Worst-present-status combiner: `overall` is the worst of the four contract
   checks; a zero-count status never outranks a present one.
2. Conflict detector refuses to say "no conflict" when nothing numeric was
   compared: single-source groups return `"Nothing to compare"` (pass).
3. Cross-source numeric overlap in the evidence-only tool path warns
   (`"Nothing numeric to compare"`); `active_warnings` / `restricted_zones` are
   excluded as non-numeric.
4. Provenance failures (missing source / non-IST `valid_at` / `fetched_at`,
   duplicate ids, broken measurement links) fail the gate and name offending
   ids; folded into the `uncertainty` check because the contract enum has no
   `provenance` value.
5. Fixtures/static evidence pass freshness without warn but carry an explicit
   demo-data/static note; partial coverage warns and quotes the snapping note;
   low confidence warns with the evidence's own reason.
6. Gate B proposal (awaiting exact-diff approval): `build_response` collects
   unique evidence from all tool results by `evidence_id`, calls
   `run_quality_gate(evidence_list=...)` once, and appends warn/fail check
   details (`limitations`) to `resp.caveats`; both `/query` and SSE share it.

## 3. Advanced ideas for later (need approval, not silently added)

- **Approved numeric tolerances per variable** (with an official source or user
  approval) and readings passed into the gate through a contract change so
  chat answers can flag real numeric disagreement, not only overlap.
- **Structured conflict context** (`valid_at`, location distance, resolution,
  kind, quality flag) in the contract conflict entry.
- **Derived-product provenance block** (`derived_from`, method + version) for
  PFZ/route outputs in Part 2.
- **Availability service** (dataset/variable/region/time availability before
  retrieval) and a **variable priority/fallback matrix** that always discloses
  the switch in evidence.
- **Variable-specific freshness thresholds** in YAML per source/variable
  (today thresholds live in settings per connector).
- **Data quality states** beyond the contract enums only if the schema is
  revised with both developers and tests.

## 4. Non-negotiables preserved

- Contracts in `contracts/schemas/` remain law; this document does not change
  `QualityGateInput`/`QualityCheck`/`QualityGateOutput` or any enum.
- No numbers from the dossier's examples (for example 0.3 C / 1.0 C) are used
  as thresholds.
- Every claim above that says "implemented" is covered by tests listed in
  `docs/agent_reports/T4.md`; "not adopted / later" items are explicit gaps,
  not hidden behaviour.
