# Neo-Sousse 2030 — Smart City Analytics Platform

> **ENISo IA2 — Academic Year 2026/2027**  
> University of Sousse — National School of Engineers of Sousse (Département d'Informatique Appliquée)  
> Reference Specification: [`__PM 26-27_.pdf`](__PM%2026-27_.pdf) (untouched source document)

A strictly **BCNF-normalized** smart city data platform built on **PostgreSQL 16.8 + TimescaleDB 2.19.3**, **Python 3.13 (`uv`)**, and **Streamlit** (`Plotly` + `PyDeck`). It delivers all theoretical deliverables (**A.1–A.8**, in French) and practical deliverables (**B.9–B.11**, English code & UI), with transparent **Tier 1 real public data integration** tracked in `ops.etl_run` and `ops.v_data_provenance_summary`.

---

## Tier 1 Data Provenance (`ops.v_data_provenance_summary`)

| Pipeline | `source_kind` | Cumulative Loaded | Rejects (2 runs) | Source / Limitation |
| --- | --- | ---: | ---: | --- |
| `osm_territory_stations` | `real_open_data` | 24 | 0 | OpenStreetMap Nominatim (`nominatim.openstreetmap.org/search`, HTTP 200): 6 delegation polygons + 18 Sousse stations. *(Overpass timed out.)* |
| `cited_emission_factors` | `real_open_data` | 15 | 0 | Ember TN grid (`548 gCO2e/kWh` 2024, `545` 2025 carried to 2026) & ADEME Base Empreinte WTW thermal baseline (`178.0 gCO2e/km`). |
| `open_meteo_cams_air_quality` | `modeled_cams` | 78,408 | 0 | Open-Meteo Copernicus CAMS hourly (`air-quality-api.open-meteo.com/v1/air-quality`, HTTP 200 × 6, `2026-09-23`–`2026-12-22`, CO converted `µg/m³ → mg/m³`). *Model grid ~11–40 km (4 distinct series across 6 centroids), NOT street-level sensors.* |
| `open_meteo_solar_lighting_proxy` | `hybrid_proxy` | 26,136 | 0 | Open-Meteo Forecast (`api.open-meteo.com/v1/forecast`, HTTP 200 × 6): solar irradiance/cloud-cover streetlight proxy (`data_quality='estimated'`). |
| `neosousse_synthetic_private` | `synthetic_private` | 211,776 | 8,838 | Local deterministic generator (`seed=20262027`): PII/private domains (citizens, maintenance, fleet, traffic/energy/waste) + ~2% dirty rows for ETL quarantine testing. Zero real personal data. |

**Live Dataset Scale:** **325,208 rows** across 32 tables (**316,359** `smartcity` + **8,849** `ops`), incl. **245,571** `sensor_reading` rows (14 chunks; `218,343` rows in `ca_air_quality_hourly`), **59,739** `vehicle_position` rows (91 chunks), **4,000** trips, **400** synthetic citizens, **180** interventions.

> **Honest Real-Data Analytical Note:** Real CAMS air-quality readings are **not** artificially perturbed. Consequently, `I1` shows regional meteorology dominating coastal `PM2.5` (correlation near zero) while `NO2` still peaks positively at lag 1 h (`+0.2404` avg), and `I4` reports **`0` `frozen_sensor` events** alongside real `high_spike` (`1,535`) and `low_spike` (`73`) detections.

---

## Architecture

```text
Tier 1 Sources (OSM Nominatim, Ember/ADEME, Open-Meteo CAMS & Solar) + Synthetic Private Generator
        │
        ▼
Bronze Landing Zone (data/raw/real/ & data/raw/ — CSV/JSONL + ~2% dirty rows on synthetic batch)
        │
        ▼
Silver ETL Pipeline (src/neosousse/connectors/ + src/neosousse/etl/)
   ├── Invalid rows ──► ops.etl_reject (JSONB quarantine + rule_code)
   ├── Provenance   ──► ops.etl_run (source_kind, source_url, source_note, CHECK reconciliation)
   └── Clean rows   ──► Gold Schema: smartcity (29 BCNF tables + 2 hypertables)
                              │
                              ├── ca_air_quality_hourly + Q1–Q5 / I1–I6 views
                              ├── Daily report (MD / HTML / JSON -> ops.periodic_report)
                              └── Streamlit Dashboard (strictly read-only role_dashboard)
```

### Key Design Decisions
- **Language convention**: **English** for all SQL identifiers, Python code, tests, and Streamlit UI; **French** for academic deliverables (`docs/rapport_theorique.{md,html}`, `docs/dictionnaire_donnees.md`, `docs/guide_demonstration.md`) with a FR ↔ EN glossary.
- **Privacy by Design (Tunisia Law 2004-63 / INPDP)**: **Option A** — citizens link to carbon reduction solely via `smartcity.citizen_eco_action` (no FK to `sensor` or `vehicle_trip`). Direct `SELECT` on `smartcity.citizen` is revoked from `role_analyst` and `role_dashboard`.
- **EN 13306 maintenance taxonomy**: `predictive`, `corrective` (palliative), and `curative` (root-cause repair).
- **Strict BCNF**: 29 `smartcity` + 3 `ops` tables all satisfy BCNF (incl. `certificate` → `certification_body` + `technician_certification`, and omitting `sensor_type_id` from `sensor_reading`).
- **Timezone determinism**: `TIMESTAMPTZ` stored in UTC; monthly/daily rules evaluated in `Africa/Tunis` (UTC+1, no DST).

---

## Prerequisites & Quickstart

Requires **Docker Desktop** (port `127.0.0.1:5433`), **Python 3.13+**, and **[`uv`](https://docs.astral.sh/uv/)**.

```powershell
# 1. Configure local environment variables
Copy-Item .env.example .env

# 2. Start PostgreSQL 16.8 + TimescaleDB 2.19.3
docker compose up -d
docker compose ps   # wait until healthy

# 3. Install Python dependencies into .venv
uv sync

# 4. Bootstrap DB (sql/00..07, fetch/load Tier 1 + synthetic data, refresh cagg, build daily report)
uv run python scripts/bootstrap.py --reset
# Offline replay using cached data/raw/real/:
# uv run python scripts/bootstrap.py --reset --skip-live-fetch

# 5. Launch the Streamlit dashboard (connects as read-only role_dashboard)
uv run streamlit run dashboard/app.py
```

---

## Common Commands

> Daily reports are saved under `data/reports/` (`daily_air_quality_latest.{md,html,json}`) and indexed in `ops.periodic_report`. Manually refreshing `smartcity.ca_air_quality_hourly` requires the view owner (`SUPERUSER_DATABASE_URL`, `autocommit=True`); `scripts/bootstrap.py` handles this automatically.

| Task | Command |
| --- | --- |
| Run full automated test suite | `uv run pytest -v` |
| Run linter | `uv run ruff check src dashboard scripts tests` |
| Re-run ETL pipeline (idempotency check) | `uv run python -m neosousse.etl.pipeline` |
| Generate daily air quality report (one-shot) | `uv run python -m neosousse.reports.daily_air_quality --once` |
| Run daily report scheduler (`Africa/Tunis`) | `uv run python -m neosousse.reports.scheduler` |
| Run `EXPLAIN (ANALYZE, BUFFERS)` benchmarks | `uv run python scripts/benchmark_queries.py` |
| Inspect DB & provenance summary | `docker compose exec db psql -U ns_admin -d neosousse` |

---

## Database Roles (RBAC & INPDP Isolation)

Credentials are read from `.env` (see `.env.example` for variable names; never commit `.env` or real secrets).

| Role | Login User | Privileges |
| --- | --- | --- |
| `role_admin` | `ns_admin` | Full DDL/DML ownership (`smartcity`, `ops`) for migrations & administration |
| `role_etl` | `ns_etl` | DML load privileges on `smartcity` and `ops` for ETL & report pipelines |
| `role_analyst` | `ns_analyst` | Read-only analytical access; **blocked** from `smartcity.citizen` PII |
| `role_dashboard` | `ns_dashboard` | Minimal read-only privileges for Streamlit; **blocked** from `smartcity.citizen` PII |

---

## Repository Structure

```text
BDD/
├── __PM 26-27_.pdf                  # Source specification (untouched)
├── docker-compose.yml               # PostgreSQL 16.8 + TimescaleDB 2.19.3 (127.0.0.1:5433)
├── pyproject.toml                   # uv-managed Python 3.13 project & dependencies
├── .env.example                     # Environment & DSN template
├── sql/
│   ├── 00_extensions_schemas.sql    # pgcrypto, btree_gist, timescaledb; smartcity & ops
│   ├── 01_ddl_tables.sql            # 29 smartcity + 3 ops BCNF tables
│   ├── 02_triggers_constraints.sql  # Cross-row & temporal triggers (DEFERRABLE)
│   ├── 03_hypertables_indexes.sql   # Hypertables, compression, targeted indexes
│   ├── 04_views_business_queries.sql# Helper views, ca_air_quality_hourly, Q1–Q5
│   ├── 05_views_innovative.sql      # Innovative analytics views I1–I6
│   ├── 06_roles_rbac.sql            # RBAC roles & Law 2004-63 PII isolation
│   └── 07_data_provenance.sql       # Tier 1 provenance columns + ops.v_data_provenance_summary
├── src/neosousse/                   # Tier 1 connectors, synthetic generator, ETL, reports
├── dashboard/                       # Multi-page Streamlit app (app.py + 7 pages)
├── scripts/                         # bootstrap.py & benchmark_queries.py
├── tests/                           # Constraints, idempotency, queries, RBAC, smoke tests
└── docs/
    ├── rapport_theorique.md         # French academic report (A.1–A.8, audit, provenance)
    ├── rapport_theorique.html       # Minimalist print-to-PDF HTML version (ENISo IA2)
    ├── dictionnaire_donnees.md      # French data dictionary (32 tables, 217 columns)
    ├── guide_demonstration.md       # French live demo script mapped to 5 criteria
    └── benchmarks.md                # EXPLAIN (ANALYZE, BUFFERS) benchmark report
```
