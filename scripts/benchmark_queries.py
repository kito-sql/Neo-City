"""EXPLAIN (ANALYZE, BUFFERS) benchmark suite for Neo-Sousse 2030.

Compares plain unindexed heap baseline copies against TimescaleDB hypertables,
targeted B-Tree/partial indexes, and continuous aggregates for Q1–Q5 and I1–I6,
writing reproducible findings and verbatim execution plans to `docs/benchmarks.md`.
"""

from __future__ import annotations

import logging
import re
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from neosousse.config import DOCS_DIR  # noqa: E402
from neosousse.db import get_connection  # noqa: E402

logger = logging.getLogger(__name__)

EXEC_RE = re.compile(r"Execution Time:\s+([0-9.]+)\s+ms")
PLAN_RE = re.compile(r"Planning Time:\s+([0-9.]+)\s+ms")
SHARED_HIT_RE = re.compile(r"shared hit=(\d+)")
SHARED_READ_RE = re.compile(r"read=(\d+)")

BENCHMARKS: list[dict[str, str]] = [
    {
        "id": "Q1",
        "title": "Polluted districts (last 24h)",
        "mode": "baseline_table",
        "baseline_sql": """
            WITH agg AS (
                SELECT
                    d.district_id, d.code, d.name,
                    AVG(sr.value) FILTER (WHERE mt.code = 'pm25') AS avg_pm25,
                    AVG(sr.value) FILTER (WHERE mt.code = 'pm10') AS avg_pm10,
                    AVG(sr.value) FILTER (WHERE mt.code = 'no2')  AS avg_no2,
                    AVG(sr.value) FILTER (WHERE mt.code = 'aqi')  AS avg_aqi,
                    COUNT(*) AS reading_count
                FROM bench_baseline.sensor_reading_plain sr
                JOIN smartcity.sensor s       ON s.sensor_id = sr.sensor_id
                JOIN smartcity.sensor_type st ON st.sensor_type_id = s.sensor_type_id
                JOIN smartcity.metric_type mt ON mt.metric_type_id = sr.metric_type_id
                JOIN smartcity.district d     ON d.district_id = s.district_id
                WHERE st.code = 'air_quality'
                  AND sr.data_quality IN ('valid', 'recalibrated')
                  AND sr.ts >= (now() - INTERVAL '24 hours')
                  AND sr.ts <= now()
                GROUP BY d.district_id, d.code, d.name
            )
            SELECT *, DENSE_RANK() OVER (ORDER BY avg_aqi DESC) FROM agg ORDER BY avg_aqi DESC
        """,
        "optimized_sql": "SELECT * FROM smartcity.fn_q1_polluted_zones(now(), 24)",
    },
    {
        "id": "Q2",
        "title": "SLA sensor availability by district (30d)",
        "mode": "disable_indexes",
        "baseline_sql": (
            "SELECT * FROM smartcity.fn_q2_sensor_availability(now() - INTERVAL '30 days', now())"
        ),
        "optimized_sql": (
            "SELECT * FROM smartcity.fn_q2_sensor_availability(now() - INTERVAL '30 days', now())"
        ),
    },
    {
        "id": "Q3",
        "title": "Top eco-citizens ranking (pseudonymized)",
        "mode": "disable_indexes",
        "baseline_sql": "SELECT * FROM smartcity.v_q3_top_eco_citizens LIMIT 25",
        "optimized_sql": "SELECT * FROM smartcity.v_q3_top_eco_citizens LIMIT 25",
    },
    {
        "id": "Q4",
        "title": "Predictive interventions & savings (current month, Africa/Tunis)",
        "mode": "disable_indexes",
        "baseline_sql": "SELECT * FROM smartcity.fn_q4_predictive_interventions(now())",
        "optimized_sql": "SELECT * FROM smartcity.fn_q4_predictive_interventions(now())",
    },
    {
        "id": "Q5",
        "title": "Top autonomous trips by CO2 saved",
        "mode": "disable_indexes",
        "baseline_sql": "SELECT * FROM smartcity.v_q5_top_co2_trips LIMIT 25",
        "optimized_sql": "SELECT * FROM smartcity.v_q5_top_co2_trips LIMIT 25",
    },
    {
        "id": "I1",
        "title": "Traffic -> Pollution lag correlation (0-3h)",
        "mode": "baseline_table",
        "baseline_sql": """
            WITH hourly_district AS (
                SELECT
                    s.district_id,
                    date_trunc('hour', sr.ts) AS bucket,
                    AVG(sr.value) FILTER (WHERE mt.code = 'vehicle_flow_h') AS traffic_flow,
                    AVG(sr.value) FILTER (WHERE mt.code = 'pm25') AS pm25,
                    AVG(sr.value) FILTER (WHERE mt.code = 'no2')  AS no2
                FROM bench_baseline.sensor_reading_plain sr
                JOIN smartcity.sensor s       ON s.sensor_id = sr.sensor_id
                JOIN smartcity.metric_type mt ON mt.metric_type_id = sr.metric_type_id
                WHERE sr.data_quality IN ('valid', 'recalibrated')
                  AND mt.code IN ('vehicle_flow_h', 'pm25', 'no2')
                GROUP BY s.district_id, date_trunc('hour', sr.ts)
            )
            SELECT
                p.district_id, lags.lag_hours,
                CORR(p.pm25, t.traffic_flow) AS corr_flow_pm25,
                CORR(p.no2, t.traffic_flow)  AS corr_flow_no2
            FROM hourly_district p
            CROSS JOIN (VALUES (0), (1), (2), (3)) AS lags(lag_hours)
            JOIN hourly_district t
              ON t.district_id = p.district_id
             AND t.bucket = p.bucket - make_interval(hours => lags.lag_hours)
            WHERE t.traffic_flow IS NOT NULL AND (p.pm25 IS NOT NULL OR p.no2 IS NOT NULL)
            GROUP BY p.district_id, lags.lag_hours
        """,
        "optimized_sql": "SELECT * FROM smartcity.v_i1_traffic_pollution_lag",
    },
    {
        "id": "I2",
        "title": "Maintenance MTBF, MTTR & ROI",
        "mode": "disable_indexes",
        "baseline_sql": "SELECT * FROM smartcity.v_i2_maintenance_mtbf_roi",
        "optimized_sql": "SELECT * FROM smartcity.v_i2_maintenance_mtbf_roi",
    },
    {
        "id": "I3",
        "title": "AI validation confusion matrix & calibration",
        "mode": "disable_indexes",
        "baseline_sql": "SELECT * FROM smartcity.v_i3_ai_validation_audit",
        "optimized_sql": "SELECT * FROM smartcity.v_i3_ai_validation_audit",
    },
    {
        "id": "I4",
        "title": "Sensor anomaly & frozen-sensor detection (rolling 7d Z-score)",
        "mode": "baseline_table",
        "baseline_sql": """
            WITH hourly AS (
                SELECT
                    date_trunc('hour', sr.ts) AS bucket,
                    sr.sensor_id, sr.metric_type_id,
                    AVG(sr.value) AS avg_value,
                    MIN(sr.value) AS min_value,
                    MAX(sr.value) AS max_value
                FROM bench_baseline.sensor_reading_plain sr
                WHERE sr.data_quality IN ('valid', 'recalibrated')
                  AND sr.ts >= (now() - INTERVAL '90 days')
                GROUP BY date_trunc('hour', sr.ts), sr.sensor_id, sr.metric_type_id
            ),
            rolling AS (
                SELECT
                    *,
                    AVG(avg_value) OVER w AS r_mean,
                    STDDEV_POP(avg_value) OVER w AS r_std,
                    COUNT(*) OVER w AS r_cnt
                FROM hourly
                WINDOW w AS (
                    PARTITION BY sensor_id, metric_type_id
                    ORDER BY bucket
                    RANGE BETWEEN INTERVAL '7 days' PRECEDING AND INTERVAL '1 hour' PRECEDING
                )
            )
            SELECT bucket, sensor_id, metric_type_id, avg_value, r_mean, r_std
            FROM rolling
            WHERE r_cnt >= 12 AND (
                (
                    COALESCE(r_std, 0) < 1e-9
                    AND ABS(avg_value - r_mean) < 1e-9
                    AND ABS(max_value - min_value) < 1e-9
                )
                OR (r_std > 0 AND ABS((avg_value - r_mean) / r_std) > 3.0)
            )
        """,
        "optimized_sql": "SELECT * FROM smartcity.v_i4_sensor_anomalies",
    },
    {
        "id": "I5",
        "title": "Eco-mobility corridor prioritization",
        "mode": "disable_indexes",
        "baseline_sql": "SELECT * FROM smartcity.v_i5_corridor_prioritization",
        "optimized_sql": "SELECT * FROM smartcity.v_i5_corridor_prioritization",
    },
    {
        "id": "I6",
        "title": "Composite Neo-Sousse district sustainability index",
        "mode": "disable_indexes",
        "baseline_sql": "SELECT * FROM smartcity.v_i6_district_sustainability_index",
        "optimized_sql": "SELECT * FROM smartcity.v_i6_district_sustainability_index",
    },
    {
        "id": "TS-GPS",
        "title": "Vehicle telemetry slice (last 24h GPS pings)",
        "mode": "baseline_table",
        "baseline_sql": """
            SELECT vehicle_id, COUNT(*), AVG(speed_kmh)
            FROM bench_baseline.vehicle_position_plain
            WHERE ts >= (now() - INTERVAL '24 hours')
            GROUP BY vehicle_id
        """,
        "optimized_sql": """
            SELECT vehicle_id, COUNT(*), AVG(speed_kmh)
            FROM smartcity.vehicle_position
            WHERE ts >= (now() - INTERVAL '24 hours')
            GROUP BY vehicle_id
        """,
    },
]


def _run_explain(
    conn: Any,
    sql: str,
    *,
    disable_indexes: bool = False,
    timeout_ms: int = 15000,
) -> tuple[float | None, float, int, int, str]:
    """Run EXPLAIN (ANALYZE, BUFFERS) (1 warmup + 1 measured) with a safety timeout."""
    with conn.cursor() as cur:
        cur.execute(f"SET LOCAL statement_timeout = '{timeout_ms}ms';")
        if disable_indexes:
            cur.execute("SET LOCAL enable_indexscan = off;")
            cur.execute("SET LOCAL enable_bitmapscan = off;")
            cur.execute("SET LOCAL enable_indexonlyscan = off;")
        try:
            # Warmup execution for consistent cache comparison
            cur.execute(f"EXPLAIN (ANALYZE, BUFFERS) {sql}")
            cur.fetchall()
            # Measured execution
            cur.execute(f"EXPLAIN (ANALYZE, BUFFERS) {sql}")
            lines = [row[0] for row in cur.fetchall()]
        except Exception as exc:  # noqa: BLE001
            if "statement timeout" in str(exc).lower():
                return (
                    None,
                    0.0,
                    0,
                    0,
                    f"Statement timed out after {timeout_ms} ms "
                    "(pathological sequential/nested-loop plan).",
                )
            raise
    plan_text = "\n".join(lines)
    exec_match = EXEC_RE.search(plan_text)
    plan_match = PLAN_RE.search(plan_text)
    exec_ms = float(exec_match.group(1)) if exec_match else 0.0
    plan_ms = float(plan_match.group(1)) if plan_match else 0.0
    hits = sum(int(m) for m in SHARED_HIT_RE.findall(plan_text))
    reads = sum(int(m) for m in SHARED_READ_RE.findall(plan_text))
    return exec_ms, plan_ms, hits, reads, plan_text


def run_benchmarks(output_path: Path = DOCS_DIR / "benchmarks.md") -> list[dict[str, Any]]:
    """Execute benchmark suite against live DB and write `docs/benchmarks.md`."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    results: list[dict[str, Any]] = []

    with get_connection("superuser", autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT version();")
            pg_version = cur.fetchone()[0]
            cur.execute("SELECT extversion FROM pg_extension WHERE extname = 'timescaledb';")
            ts_row = cur.fetchone()
            ts_version = ts_row[0] if ts_row else "N/A"
            cur.execute("SELECT COUNT(*) FROM smartcity.sensor_reading;")
            sr_count = int(cur.fetchone()[0])
            cur.execute("SELECT COUNT(*) FROM smartcity.vehicle_position;")
            vp_count = int(cur.fetchone()[0])
            cur.execute(
                """
                SELECT hypertable_name, num_chunks
                FROM timescaledb_information.hypertables
                WHERE hypertable_schema = 'smartcity'
                ORDER BY hypertable_name
                """
            )
            hypertables = cur.fetchall()

        logger.info("Creating temporary unindexed bench_baseline tables...")
        conn.execute("DROP SCHEMA IF EXISTS bench_baseline CASCADE;")
        conn.execute("CREATE SCHEMA bench_baseline;")
        conn.execute(
            """
            CREATE TABLE bench_baseline.sensor_reading_plain AS
            SELECT ts, sensor_id, metric_type_id, value, data_quality, etl_run_id
            FROM smartcity.sensor_reading;
            """
        )
        conn.execute(
            """
            CREATE TABLE bench_baseline.vehicle_position_plain AS
            SELECT ts, vehicle_id, latitude, longitude,
                   speed_kmh, heading_deg, energy_level_pct, passenger_count
            FROM smartcity.vehicle_position;
            """
        )
        conn.execute("ANALYZE bench_baseline.sensor_reading_plain;")
        conn.execute("ANALYZE bench_baseline.vehicle_position_plain;")
        conn.execute("ANALYZE smartcity.sensor_reading;")
        conn.execute("ANALYZE smartcity.vehicle_position;")
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT materialization_hypertable_schema, materialization_hypertable_name
                FROM timescaledb_information.continuous_aggregates
                WHERE view_schema = 'smartcity' AND view_name = 'ca_air_quality_hourly'
                """
            )
            cagg_row = cur.fetchone()
            if cagg_row:
                conn.execute(f'ANALYZE "{cagg_row[0]}"."{cagg_row[1]}";')

        try:
            for item in BENCHMARKS:
                qid = item["id"]
                disable_idx = item["mode"] == "disable_indexes"
                with conn.transaction():
                    b_exec, b_plan, b_hits, b_reads, b_text = _run_explain(
                        conn, item["baseline_sql"], disable_indexes=disable_idx
                    )
                with conn.transaction():
                    o_exec, o_plan, o_hits, o_reads, o_text = _run_explain(
                        conn, item["optimized_sql"], disable_indexes=False
                    )
                o_val = o_exec if o_exec is not None else 0.0
                if b_exec is None:
                    speedup_str = f"> {15000 / o_val:.1f}x" if o_val > 0 else "N/A"
                    b_label = ">15000.00 (timeout)"
                    logger.info(
                        "%s: baseline=>15000ms (timeout), optimized=%.2f ms (%s)",
                        qid,
                        o_val,
                        speedup_str,
                    )
                else:
                    speedup = b_exec / o_val if o_val > 0 else 0.0
                    speedup_str = f"{speedup:.2f}x"
                    b_label = f"{b_exec:.2f}"
                    logger.info(
                        "%s: baseline=%.2f ms, optimized=%.2f ms (%s)",
                        qid,
                        b_exec,
                        o_val,
                        speedup_str,
                    )
                results.append(
                    {
                        "id": qid,
                        "title": item["title"],
                        "mode": item["mode"],
                        "baseline_exec_ms": b_exec,
                        "baseline_label": b_label,
                        "baseline_plan_ms": b_plan,
                        "baseline_hits": b_hits,
                        "baseline_reads": b_reads,
                        "baseline_plan": b_text,
                        "optimized_exec_ms": o_val,
                        "optimized_plan_ms": o_plan,
                        "optimized_hits": o_hits,
                        "optimized_reads": o_reads,
                        "optimized_plan": o_text,
                        "speedup_label": speedup_str,
                    }
                )
        finally:
            logger.info("Dropping temporary bench_baseline schema...")
            conn.execute("DROP SCHEMA IF EXISTS bench_baseline CASCADE;")

    now_iso = datetime.now(UTC).isoformat()
    lines: list[str] = [
        "# Neo-Sousse 2030 — Query Performance Benchmarks",
        "",
        "> **Methodology:** Generated automatically by `scripts/benchmark_queries.py` using live "
        "`EXPLAIN (ANALYZE, BUFFERS)` (1 warmup + 1 measured run per variant). Time-series-heavy "
        "queries (`Q1`, `I1`, `I4`, `TS-GPS`) compare unindexed plain heap copies "
        "(`bench_baseline.*`, dropped after completion) against TimescaleDB hypertables + "
        "`ca_air_quality_hourly` continuous aggregate. Other queries compare "
        "`enable_indexscan/bitmapscan/indexonlyscan = off` against "
        "the deployed indexed schema.",
        "",
        "## Environment & Dataset Scale",
        "",
        f"- **Captured at (UTC):** `{now_iso}`",
        f"- **PostgreSQL:** `{pg_version}`",
        f"- **TimescaleDB:** `{ts_version}`",
        f"- **`smartcity.sensor_reading` rows:** `{sr_count:,}`",
        f"- **`smartcity.vehicle_position` rows:** `{vp_count:,}`",
    ]
    for ht_name, n_chunks in hypertables:
        lines.append(f"- **Hypertable `smartcity.{ht_name}`:** `{n_chunks}` chunks")

    lines.extend(
        [
            "",
            "## Summary Comparison Table",
            "",
            "| Query | Description | Method | Baseline (ms) | Optimized (ms) "
            "| Speedup | Baseline Hits | Optimized Hits |",
            "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for r in results:
        lines.append(
            f"| **{r['id']}** | {r['title']} | `{r['mode']}` | "
            f"{r['baseline_label']} | {r['optimized_exec_ms']:.2f} | "
            f"**{r['speedup_label']}** | {r['baseline_hits']:,} | {r['optimized_hits']:,} |"
        )

    lines.extend(["", "## Detailed `EXPLAIN (ANALYZE, BUFFERS)` Plans", ""])
    for r in results:
        lines.extend(
            [
                f"### {r['id']} — {r['title']}",
                "",
                f"- **Baseline:** `{r['baseline_label']} ms` "
                f"(planning `{r['baseline_plan_ms']:.2f} ms`, shared hit `{r['baseline_hits']:,}`, "
                f"read `{r['baseline_reads']:,}`)",
                f"- **Optimized:** `{r['optimized_exec_ms']:.2f} ms` "
                f"(planning `{r['optimized_plan_ms']:.2f} ms`, "
                f"shared hit `{r['optimized_hits']:,}`, "
                f"read `{r['optimized_reads']:,}`)",
                "",
                "<details><summary>Baseline EXPLAIN plan</summary>",
                "",
                "```text",
                r["baseline_plan"],
                "```",
                "</details>",
                "",
                "<details><summary>Optimized EXPLAIN plan</summary>",
                "",
                "```text",
                r["optimized_plan"],
                "```",
                "</details>",
                "",
            ]
        )

    output_path.write_text("\n".join(lines), encoding="utf-8")
    logger.info("Wrote benchmark report to %s", output_path)
    return results


def main() -> None:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    results = run_benchmarks()
    print(f"Captured {len(results)} benchmark pairs -> {DOCS_DIR / 'benchmarks.md'}")


if __name__ == "__main__":
    main()
