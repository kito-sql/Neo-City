"""ETL pipeline idempotency, ops.etl_run reconciliation, and ops.etl_reject tests."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import psycopg

BUSINESS_TABLES = (
    "district",
    "urban_station",
    "sensor_type",
    "metric_type",
    "owner",
    "sensor",
    "sensor_status_history",
    "sensor_reading",
    "specialty",
    "certification_body",
    "technician",
    "technician_certification",
    "maintenance_cost_ref",
    "ai_model",
    "intervention",
    "intervention_technician",
    "ai_validation",
    "citizen",
    "mobility_type",
    "citizen_mobility_preference",
    "consultation",
    "consultation_participation",
    "citizen_eco_action",
    "vehicle_type",
    "energy_type",
    "emission_factor",
    "autonomous_vehicle",
    "vehicle_position",
    "vehicle_trip",
)


def _snapshot_counts(conn: psycopg.Connection[Any]) -> dict[str, int]:
    counts: dict[str, int] = {}
    with conn.cursor() as cur:
        for tbl in BUSINESS_TABLES:
            cur.execute(f"SELECT COUNT(*) FROM smartcity.{tbl}")
            counts[tbl] = int(cur.fetchone()[0])
    return counts


def _run_etl_pipeline(repo_root: Path) -> None:
    """Invoke the ETL pipeline CLI module without regenerating raw files."""
    env = os.environ.copy()
    existing_pp = env.get("PYTHONPATH", "")
    src_path = str(repo_root / "src")
    env["PYTHONPATH"] = f"{src_path}{os.pathsep}{existing_pp}" if existing_pp else src_path
    proc = subprocess.run(
        [sys.executable, "-m", "neosousse.etl.pipeline"],
        cwd=str(repo_root),
        env=env,
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    assert proc.returncode == 0, (
        f"ETL pipeline failed (exit={proc.returncode}):\n"
        f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    )


def test_etl_double_run_idempotency(
    admin_conn: psycopg.Connection[Any],
    repo_root: Path,
) -> None:
    """Running the ETL pipeline twice must add zero duplicate rows on the 2nd run."""
    counts_initial = _snapshot_counts(admin_conn)
    with admin_conn.cursor() as cur:
        cur.execute("SELECT COALESCE(MAX(etl_run_id), 0) FROM ops.etl_run")
        run_id_initial = int(cur.fetchone()[0])
    admin_conn.commit()

    run_id_before_run2 = run_id_initial
    try:
        _run_etl_pipeline(repo_root)
        counts_after_run1 = _snapshot_counts(admin_conn)
        with admin_conn.cursor() as cur:
            cur.execute("SELECT COALESCE(MAX(etl_run_id), 0) FROM ops.etl_run")
            run_id_before_run2 = int(cur.fetchone()[0])
        admin_conn.commit()

        _run_etl_pipeline(repo_root)
        counts_after_run2 = _snapshot_counts(admin_conn)

        diffs = {
            tbl: (counts_after_run1[tbl], counts_after_run2[tbl])
            for tbl in BUSINESS_TABLES
            if counts_after_run1[tbl] != counts_after_run2[tbl]
        }
        assert not diffs, f"Non-idempotent row count changes on 2nd ETL run: {diffs}"

        # Verify ops.etl_run entries from the 2nd run loaded 0 new business rows
        with admin_conn.cursor() as cur:
            cur.execute(
                """
                SELECT etl_run_id, pipeline_name, status,
                       rows_read, rows_loaded, rows_rejected, rows_duplicated
                FROM ops.etl_run
                WHERE etl_run_id > %s
                ORDER BY etl_run_id
                """,
                (run_id_before_run2,),
            )
            run2_rows = cur.fetchall()

        assert run2_rows, "Expected at least one ops.etl_run record from the 2nd ETL run"
        assert len(run2_rows) == 5, (
            f"Expected 5 Tier 1 sub-pipeline runs on 2nd pass, got {len(run2_rows)}"
        )
        for row in run2_rows:
            etl_run_id, pipeline_name, status, r_read, r_loaded, r_rejected, r_dup = row
            assert r_read == r_loaded + r_rejected + r_dup, (
                f"Reconciliation mismatch for run {etl_run_id} ({pipeline_name}): "
                f"{r_read} != {r_loaded} + {r_rejected} + {r_dup}"
            )
            assert r_loaded == 0, (
                f"Expected 0 rows_loaded on idempotent 2nd run for {pipeline_name}, got {r_loaded}"
            )
            assert status in ("succeeded", "partial"), (
                f"Unexpected ETL status {status!r} for run {etl_run_id}"
            )
        admin_conn.commit()
    finally:
        # Remove only zero-load test runs so ops.etl_run/ops.etl_reject stay clean
        # when running against an already-bootstrapped database.
        with admin_conn.cursor() as cur:
            if counts_initial["sensor_reading"] > 0:
                cur.execute(
                    "DELETE FROM ops.etl_run WHERE etl_run_id > %s AND rows_loaded = 0",
                    (run_id_initial,),
                )
        admin_conn.commit()


def test_etl_run_reconciliation_all_runs(
    admin_dict_conn: psycopg.Connection[dict[str, Any]],
) -> None:
    """Every recorded ops.etl_run row must reconcile and carry valid source_kind."""
    valid_kinds = {
        "real_api",
        "modeled_cams",
        "real_open_data",
        "hybrid_proxy",
        "synthetic_private",
    }
    with admin_dict_conn.cursor() as cur:
        cur.execute(
            """
            SELECT etl_run_id, pipeline_name, source_kind, status,
                   rows_read, rows_loaded, rows_rejected, rows_duplicated,
                   source_checksum, finished_at
            FROM ops.etl_run
            ORDER BY etl_run_id
            """
        )
        runs = cur.fetchall()

    assert runs, "Expected non-empty ops.etl_run history"
    for run in runs:
        total = run["rows_loaded"] + run["rows_rejected"] + run["rows_duplicated"]
        assert run["rows_read"] == total, (
            f"ops.etl_run #{run['etl_run_id']} ({run['pipeline_name']}): "
            f"rows_read={run['rows_read']} != {total}"
        )
        assert run["rows_read"] >= 0
        assert run["finished_at"] is not None
        assert run["source_checksum"]
        assert run["source_kind"] in valid_kinds


def test_data_provenance_summary_tier1(
    admin_dict_conn: psycopg.Connection[dict[str, Any]],
) -> None:
    """ops.v_data_provenance_summary exposes all 5 Tier 1 pipelines with cited URLs."""
    expected = {
        ("osm_territory_stations", "real_open_data"),
        ("cited_emission_factors", "real_open_data"),
        ("open_meteo_cams_air_quality", "modeled_cams"),
        ("open_meteo_solar_lighting_proxy", "hybrid_proxy"),
        ("neosousse_synthetic_private", "synthetic_private"),
    }
    with admin_dict_conn.cursor() as cur:
        cur.execute("SELECT * FROM ops.v_data_provenance_summary")
        rows = cur.fetchall()

    found = {(r["pipeline_name"], r["source_kind"]): r for r in rows}
    missing = expected.difference(found.keys())
    assert not missing, f"Missing Tier 1 pipeline(s) in provenance summary: {missing}"
    for key in expected:
        row = found[key]
        assert int(row["cumulative_rows_loaded"]) > 0, f"Zero loaded rows for {key}"
        if row["source_kind"] != "synthetic_private":
            assert row["source_url"], f"Missing source_url citation for non-synthetic {key}"


def test_etl_reject_contains_dirty_data_rules(
    admin_dict_conn: psycopg.Connection[dict[str, Any]],
) -> None:
    """ops.etl_reject must contain quarantined dirty rows with valid payloads and rule codes."""
    with admin_dict_conn.cursor() as cur:
        cur.execute(
            """
            SELECT rule_code, COUNT(*) AS cnt
            FROM ops.etl_reject
            GROUP BY rule_code
            ORDER BY cnt DESC
            """
        )
        by_rule = {row["rule_code"]: row["cnt"] for row in cur.fetchall()}

        cur.execute(
            """
            SELECT reject_id, source_file, rule_code, error_detail, raw_payload
            FROM ops.etl_reject
            LIMIT 50
            """
        )
        samples = cur.fetchall()

    assert by_rule, "Expected rejected dirty records in ops.etl_reject"
    assert sum(by_rule.values()) > 0
    expected_core_rules = {
        "RANGE_VIOLATION",
        "METRIC_SENSOR_MISMATCH",
        "FUTURE_TIMESTAMP",
        "GEO_BOUNDS_VIOLATION",
        "MALFORMED_ROW",
        "INVALID_EMAIL",
        "INVALID_TEMPORAL_ORDER",
    }
    missing = expected_core_rules.difference(by_rule.keys())
    assert not missing, f"Missing expected quarantine rule_code values in ops.etl_reject: {missing}"

    # Verify structural quality of quarantined rows
    for sample in samples:
        assert sample["source_file"]
        assert sample["rule_code"]
        assert sample["error_detail"]
        payload = sample["raw_payload"]
        if isinstance(payload, str):
            json.loads(payload)
        else:
            assert payload is not None
