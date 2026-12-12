# MASTER PROMPT — PSAN-RADAR-RO Improvement Implementation

> **You are an expert full-stack engineer assigned to improve PSAN-RADAR-RO.**
> Read this entire prompt before writing any code. Work in the repository root (`D:\poverty_scan`, git repo `iulio/PSAN-RADAR-RO`, Windows). Implement the improvements below in the recommended order, keeping every existing behavior intact unless a task explicitly changes it. Validate each change with the repo's own tests before moving on.

---

## 1. What this app is (context — read first)

PSAN Radar (Poverty & Sanitation Assessment Navigator) is a spatial decision-support platform for **Engineers Without Borders Romania**. It maps all **3,181 Romanian UATs** (Territorial Administrative Units) keyed by official integer **SIRUTA** codes and computes a **Rural Vulnerability Index (RVI, 0–100)** per UAT:

- `rvi = 0.30·sanitation + 0.30·energy + 0.25·education + 0.15·marginalization`
- Tiers: **CRITICAL ≥ 75**, **HIGH 50–74**, **MODERATE < 50**
- Assessment status per UAT: `GROUND_VERIFIED` (1), `ESTIMATED` (740), `UNAVAILABLE` (2,440). Indicator-driven endpoints return **HTTP 409** for `UNAVAILABLE` UATs via `get_assessed_uat_entry_or_409` ([backend/main.py](./backend/main.py)). **Never fabricate indicator values for UNAVAILABLE UATs — they must stay `null` and keep returning 409.**

### Stack
- **Backend:** Python 3.11+, FastAPI, Pydantic v2, GeoPandas/Shapely/Pandas/NumPy, ReportLab, httpx. `GZipMiddleware` is enabled. O(1) SIRUTA lookup via `_siruta_index` dict. Dual DB (PostgreSQL via `DATABASE_URL`, SQLite fallback) in [backend/database.py](./backend/database.py). LLM via env `LLM_BASE_URL`/`LLM_MODEL` (default ollama `qwen2.5:7b`) in [backend/grant_narrative_agent.py](./backend/grant_narrative_agent.py).
- **Frontend:** React 18 + Vite 5 + Tailwind 3 + **MapLibre GL JS** (NOT Leaflet) with `promoteId: "siruta"` and feature-states for hover/selection. PWA via `vite-plugin-pwa`; offline surveys in IndexedDB ([frontend/src/lib/indexeddb.js](./frontend/src/lib/indexeddb.js)). Vite proxies `/api` → `127.0.0.1:8000`.
- **Deploy:** `docker-compose.yml` (postgres:16-alpine on 5434, backend on 8000, frontend/nginx on 8080).
- **Tests:** `pytest` in [tests/](./tests) (`asyncio_mode=auto`); `run_e2e_tests.sh` currently expects live ports 8000/5173.

### Key files
- [backend/main.py](./backend/main.py) — 926 lines, app factory + **22 endpoints** (health, geojson, counties, geothermal, filter, dossier, export-pdf/csv, county summary/pdf/geojson, grant-ideas, grant-narrative, funding, calculate-bom, permitting, dispatch, csr). CORS is `allow_origins=["*"]` (line ~546). `MAX_WEB_GEOJSON_BYTES = 4 MB` (line 93).
- [backend/engineering_sizing.py](./backend/engineering_sizing.py) — BOM/CAPEX, `InterventionType`, unit costs.
- [backend/telemetry_engine.py](./backend/telemetry_engine.py) — **in-memory** `_assets_store` / `_alerts_history` (lines 191–192), WebSocket manager, thresholds.
- [backend/data_provenance.py](./backend/data_provenance.py) — hardcoded `source_name: "... sursa originală nedocumentată"`, `source_url: None` (line ~73).
- [backend/scripts/build_national_uat_data.py](./backend/scripts/build_national_uat_data.py) — builds national GeoJSON from INS SIRUTA 2025 + ANCPI 2016 boundaries; joins only the 740-record regional file; marks the rest UNAVAILABLE.
- [frontend/src/App.jsx](./frontend/src/App.jsx) — 2,028-line main app. [frontend/src/components/UatMap.jsx](./frontend/src/components/UatMap.jsx) — MapLibre map; **hardcoded CARTO API key fallback** (line 8).

---

## 2. Non-negotiable constraints (apply to every change)

1. **Data honesty:** UNAVAILABLE UATs keep `null` indicators and HTTP 409 in indicator workflows. Never invent values.
2. **Web GeoJSON payloads ≤ 4 MB** (`MAX_WEB_GEOJSON_BYTES`); simplify topology with tolerance `0.001` deg.
3. **Map:** MapLibre only, `promoteId: "siruta"`, feature-states for hover/selection (no DOM redraws on hover). RVI color interpolation 0.0 green → 1.0 crimson (tiers per `TIER_STYLES` in App.jsx).
4. **Backend style:** Pydantic v2 models, type hints, async I/O, RFC 7807 error handler, keep `GZipMiddleware`.
5. **Backwards compatibility:** do not rename/move existing API paths or change response shapes; only add.
6. **Romanian regulatory references** must remain in generated text (Legea 50/1991 Art. 11 lit. m, NTPA-001/011, SR EN 62124, ISO 6346, ANRE I7/2011).
7. **Windows:** shell paths use backslashes; markdown links use forward slashes. Don't commit secrets/keys.
8. **Tests:** add focused tests for each new behavior in [tests/](./tests); run `python -m pytest` from the repo. Clean up temp files.

---

## 3. Improvement backlog (implement in this order)

### P1 — Refactor: decompose `main.py` into routers (do this first; no behavior change)
- **Goal:** split the 926-line [backend/main.py](./backend/main.py) into `backend/routers/{radar,dossier,export,engineering,compliance,dispatch,marketplace}.py` and move shared logic into `backend/services/{geo_store,dossier}.py`. `main.py` becomes app factory + middleware + `include_router(...)`.
- **Acceptance:** every existing route path/response is unchanged; `tests/test_backend_e2e.py` passes; `main.py` < 200 lines.

### P2 — Data coverage & real provenance
- **Current:** only 740/3,181 UATs assessed; [backend/data_provenance.py](./backend/data_provenance.py) reports `source_url: None`, freshness `unknown`, "nedocumentată".
- **Target:** add `backend/scripts/ingest_official_indicators.py` that fetches/parses real UAT-level sources where available (INS TEMPO / RPL 2021 sanitation & sewer connection, Ministerul Energiei off-grid registry, MATE/SIIIR education dropout, Eurostat), joins by SIRUTA, recomputes `i_*` and `rvi` with the existing weights, and writes real `source_name`/`source_url`/`reference_date`/`freshness` into the provenance metadata. Rebuild via [backend/scripts/build_national_uat_data.py](./backend/scripts/build_national_uat_data.py).
- **Acceptance:** coverage % strictly increases; provenance fields populated with real URLs/dates; UNAVAILABLE UATs still `null` + 409; extend [tests/test_data_provenance.py](./tests/test_data_provenance.py).

### P3 — Vector tiles for the map (replace county-chunked GeoJSON as the primary map source)
- **Current:** national GeoJSON is 23.6 MB, served as county chunks ≤ 4 MB at `/api/v1/radar/geojson?county=` with manifest `/api/v1/radar/geojson/counties` ([backend/main.py](./backend/main.py)); frontend loads chunks into a GeoJSON source.
- **Target:** pre-generate **PMTiles/MVT** (z0–z10) from `uat_vulnerability_national.geojson` + geothermal perimeters via a new `backend/scripts/build_tiles.py`; serve `/api/v1/radar/tiles/{z}/{x}/{y}.pbf` with cache headers; switch [UatMap.jsx](./frontend/src/components/UatMap.jsx) to a vector source with `promoteId: "siruta"`, fill-color by `rvi`/tier, and keep feature-state hover/selection. Keep the county GeoJSON endpoints for backward compatibility.
- **Acceptance:** map renders from tiles; each tile ≪ 4 MB; hover/selection still works; add a test asserting the tile endpoint returns 200 + correct content-type.

### P4 — Caching + telemetry persistence
- **Current:** [telemetry_engine.py](./backend/telemetry_engine.py) uses in-memory `_assets_store`/`_alerts_history` (lost on restart); county summaries cached only at startup; dossier/BOM recomputed per request.
- **Target:** add Redis to `docker-compose.yml`; cache county geojson chunks, county summaries, dossiers, BOMs with TTL + invalidation on field-survey sync; move telemetry readings/alerts into DB tables in [backend/database.py](./backend/database.py) (WebSocket still broadcasts live); add alert ack/resolve.
- **Acceptance:** backend restart preserves telemetry history; cache hits reduce latency; existing WS tests pass.

### P5 — Feature depth
1. **Historical RVI trends:** snapshot `rvi`/`i_*`/tier into a new `uat_rvi_history(siruta, snapshot_date, ...)` table on each rebuild/survey; endpoint `/api/v1/radar/uat/{siruta}/history`; sparkline in the dossier panel.
2. **Multi-UAT comparison:** endpoint `/api/v1/radar/compare?siruta=...&siruta=...`; UI compare panel with side-by-side metrics + radar chart.
3. **PWA Background Sync:** register Background Sync + periodic sync for the offline survey queue in [frontend/src/lib/indexeddb.js](./frontend/src/lib/indexeddb.js) + [FieldSurveyPWA.jsx](./frontend/src/components/FieldSurveyPWA.jsx); add `version` field and 409 conflict-merge on sync.

### P6 — Security hardening
- Replace `allow_origins=["*"]` ([backend/main.py](./backend/main.py) ~line 546) with an env-driven allowlist (`CORS_ORIGINS`).
- Add JWT auth (e.g. `python-jose`) with roles `field_surveyor` / `hq` / `admin`; protect write endpoints (telemetry ingest, survey sync, projects, CSR allocations).
- Move the hardcoded CARTO key fallback ([UatMap.jsx](./frontend/src/components/UatMap.jsx) line 8) to `VITE_CARTO_API_KEY` only (fail gracefully without it).

### P7 — DevOps & quality
1. **CI/CD:** add `.github/workflows/ci.yml` that spins up `docker-compose`, runs backend tests via FastAPI `ASGITransport` (no live-port dependency), builds the frontend, and runs Playwright e2e against the built app. Refactor live-port tests accordingly.
2. **LLM resilience** ([grant_narrative_agent.py](./backend/grant_narrative_agent.py)): circuit breaker (e.g. `pybreaker`), template-based fallback narrative when the LLM is down, and DB-cached narratives keyed by siruta+programme+input hash.
3. **Observability:** structured logging (`structlog`), request-timing middleware, and a Prometheus `/api/v1/metrics` endpoint (`prometheus-client`) plus richer `/api/v1/health`.

---

## 4. How to work & verify (Windows)

```powershell
cd D:\poverty_scan
docker compose up --build -d
curl http://localhost:8000/api/v1/health
cd tests; python -m pytest -v
cd ..\frontend; npm install; npm run dev   # http://localhost:5173
```

- Run the smallest test set covering your change first; escalate to the full suite when needed.
- Update docs that your change makes stale (e.g. [rules/CONTINUE.md](./rules/CONTINUE.md) still says Leaflet — fix that drift while you're at it).
- Do not create planning/notes markdown files; keep changes in code + tests + this prompt's targets.

## 5. Definition of done

- All existing tests pass **and** new focused tests exist for each change.
- `docker compose up --build` works end-to-end; `/api/v1/health` OK; map loads; 409 behavior for UNAVAILABLE UATs preserved; ≤ 4 MB web payloads respected; no secrets committed.
- Each improvement above is either fully implemented or explicitly reported as blocked with the reason.
