"""End-to-end Tier 1 bootstrap script for Neo-Sousse 2030.

Steps:
1. Apply all numbered SQL migrations (`sql/*.sql`, including `07_data_provenance.sql`).
2. Fetch Tier 1 real public data into `data/raw/real/` (or reuse cache with `--skip-live-fetch`).
3. Generate non-public/private synthetic Bronze datasets anchored to real OSM geometry.
4. Execute the 5 provenance-tagged idempotent ETL sub-pipelines.
5. Refresh TimescaleDB continuous aggregate `smartcity.ca_air_quality_hourly`.
6. Generate the daily air quality report (MD + HTML + JSON) and log metadata.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from neosousse.config import DATA_DIR, DEFAULT_SEED, RAW_DATA_DIR, REPORTS_DIR, SQL_DIR  # noqa: E402
from neosousse.connectors import (  # noqa: E402
    fetch_open_meteo_all,
    fetch_osm_geo,
    write_cited_emission_factors,
)
from neosousse.db import apply_migrations, fetch_all_dicts, get_connection  # noqa: E402
from neosousse.etl.pipeline import run_tier1_etl_pipeline  # noqa: E402
from neosousse.generate_data import generate_all  # noqa: E402
from neosousse.reports.daily_air_quality import generate_daily_air_quality_report  # noqa: E402

logger = logging.getLogger(__name__)
REAL_RAW_DIR = DATA_DIR / "raw" / "real"


def refresh_continuous_aggregates() -> None:
    """Refresh TimescaleDB continuous aggregates over all loaded data."""
    with get_connection("superuser", autocommit=True) as conn:
        logger.info("Refreshing smartcity.ca_air_quality_hourly ...")
        conn.execute(
            "CALL refresh_continuous_aggregate('smartcity.ca_air_quality_hourly', NULL, NULL);"
        )


def collect_table_counts() -> dict[str, int]:
    """Collect exact row counts across smartcity and ops tables."""
    counts: dict[str, int] = {}
    with get_connection("admin", autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT table_schema, table_name
                FROM information_schema.tables
                WHERE table_schema IN ('smartcity', 'ops')
                  AND table_type = 'BASE TABLE'
                ORDER BY table_schema, table_name
                """
            )
            tables = cur.fetchall()
            for schema, table in tables:
                cur.execute(f'SELECT COUNT(*) FROM "{schema}"."{table}"')
                counts[f"{schema}.{table}"] = int(cur.fetchone()[0])
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description="Bootstrap Neo-Sousse 2030 (Tier 1 real data).")
    parser.add_argument("--reset", action="store_true", help="Drop smartcity & ops first.")
    parser.add_argument(
        "--skip-live-fetch",
        action="store_true",
        help="Reuse cached data/raw/real/ files instead of querying public APIs.",
    )
    parser.add_argument(
        "--skip-generate",
        action="store_true",
        help="Reuse existing synthetic data/raw/ Bronze files.",
    )
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )

    applied_sql = apply_migrations(SQL_DIR, reset=args.reset)

    ef_manifest = write_cited_emission_factors(output_dir=REAL_RAW_DIR)
    osm_manifest = fetch_osm_geo(output_dir=REAL_RAW_DIR, use_cache=args.skip_live_fetch)
    om_manifest = fetch_open_meteo_all(
        output_dir=REAL_RAW_DIR,
        districts_csv=REAL_RAW_DIR / "districts_osm.csv",
        use_cache=args.skip_live_fetch,
    )

    if args.skip_generate and (RAW_DATA_DIR / "sensor_reading.jsonl").exists():
        logger.info("Skipping synthetic generation (reusing %s)", RAW_DATA_DIR)
    else:
        generate_all(
            output_dir=RAW_DATA_DIR,
            seed=args.seed,
            tier1_real=True,
            real_dir=REAL_RAW_DIR,
        )

    etl_results = run_tier1_etl_pipeline(raw_dir=RAW_DATA_DIR, real_dir=REAL_RAW_DIR)
    refresh_continuous_aggregates()
    report_res = generate_daily_air_quality_report(output_dir=REPORTS_DIR)
    counts = collect_table_counts()

    with get_connection("dashboard", autocommit=True) as conn:
        provenance = fetch_all_dicts(
            conn,
            "SELECT pipeline_name, source_kind, cumulative_rows_loaded, "
            "rows_rejected, total_runs, source_url "
            "FROM ops.v_data_provenance_summary ORDER BY etl_run_id",
        )

    summary = {
        "applied_sql": applied_sql,
        "osm_stations_nominatim": osm_manifest["stations_resolved_by_nominatim"],
        "emission_factors": ef_manifest["row_count"],
        "open_meteo_range": om_manifest["time_range_utc"],
        "etl_runs": [
            {
                "etl_run_id": r.etl_run_id,
                "pipeline_name": r.pipeline_name,
                "source_kind": r.source_kind,
                "status": r.status,
                "rows_read": r.rows_read,
                "rows_loaded": r.rows_loaded,
                "rows_rejected": r.rows_rejected,
                "rows_duplicated": r.rows_duplicated,
                "reconciled": r.reconciled,
            }
            for r in etl_results
        ],
        "provenance_summary": provenance,
        "report": report_res,
        "table_counts": counts,
    }
    print(json.dumps(summary, indent=2, default=str))


if __name__ == "__main__":
    main()
