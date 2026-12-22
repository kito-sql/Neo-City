"""Business queries (Q1-Q5) and innovative analytical views (I1-I6) verification tests."""

from __future__ import annotations

import math
from datetime import UTC, datetime, timedelta
from typing import Any

import pandas as pd
import psycopg


def _load_df(
    conn: psycopg.Connection[dict[str, Any]], sql: str, params: tuple[Any, ...] = ()
) -> pd.DataFrame:
    with conn.cursor() as cur:
        cur.execute(sql, params)
        rows = cur.fetchall()
    return pd.DataFrame(rows)


def _get_latest_reading_ts(conn: psycopg.Connection[dict[str, Any]]) -> datetime:
    with conn.cursor() as cur:
        cur.execute("SELECT MAX(ts) AS max_ts FROM smartcity.sensor_reading")
        row = cur.fetchone()
    assert row is not None and row["max_ts"] is not None, "sensor_reading is empty"
    return row["max_ts"]


def test_q1_polluted_zones(admin_dict_conn: psycopg.Connection[dict[str, Any]]) -> None:
    """Q1 returns non-empty, finite pollution rankings for the last 24h."""
    ref_ts = _get_latest_reading_ts(admin_dict_conn)
    df = _load_df(
        admin_dict_conn,
        "SELECT * FROM smartcity.fn_q1_polluted_zones(%s, %s)",
        (ref_ts, 24),
    )
    assert not df.empty, "fn_q1_polluted_zones returned no rows"
    assert len(df) == 6, f"Expected 6 districts in Q1, got {len(df)}"
    numeric_cols = df.select_dtypes(include="number").columns
    assert len(numeric_cols) >= 1
    for col in numeric_cols:
        vals = df[col].dropna()
        assert all(math.isfinite(float(v)) for v in vals), f"Non-finite values in Q1 column {col}"
    assert int(df.iloc[0]["pollution_rank"]) == 1


def test_q2_sensor_availability(admin_dict_conn: psycopg.Connection[dict[str, Any]]) -> None:
    """Q2 returns time-weighted SLA availability bounded in [0, 100]."""
    ref_ts = _get_latest_reading_ts(admin_dict_conn)
    start_ts = ref_ts - timedelta(days=30)
    df = _load_df(
        admin_dict_conn,
        "SELECT * FROM smartcity.fn_q2_sensor_availability(%s, %s)",
        (start_ts, ref_ts),
    )
    assert not df.empty, "fn_q2_sensor_availability returned no rows"
    assert len(df) == 6, f"Expected 6 districts in Q2, got {len(df)}"
    for col in ("snapshot_availability_pct", "sla_availability_pct"):
        vals = df[col].dropna().astype(float)
        assert ((vals >= 0.0) & (vals <= 100.0)).all(), (
            f"Q2 {col} outside [0, 100]: min={vals.min()}, max={vals.max()}"
        )
    for _, row in df.iterrows():
        parts = (
            float(row["active_hours"])
            + float(row["maintenance_hours"])
            + float(row["out_of_service_hours"])
        )
        assert math.isclose(parts, float(row["total_monitored_hours"]), rel_tol=1e-4, abs_tol=0.05)


def test_q3_top_eco_citizens_pseudonymized(
    admin_dict_conn: psycopg.Connection[dict[str, Any]],
) -> None:
    """Q3 returns non-empty eco-citizen rankings using analytic_pseudonym with zero PII cols."""
    df = _load_df(admin_dict_conn, "SELECT * FROM smartcity.v_q3_top_eco_citizens")
    assert not df.empty, "v_q3_top_eco_citizens returned no rows"
    assert "analytic_pseudonym" in df.columns
    forbidden = {"first_name", "last_name", "address", "phone", "email"}
    assert forbidden.isdisjoint({c.lower() for c in df.columns}), (
        f"PII columns leaked in Q3: {df.columns}"
    )


def test_q4_predictive_interventions_crosscheck_pandas(
    admin_dict_conn: psycopg.Connection[dict[str, Any]],
) -> None:
    """Q4 count, validated count, savings TND, and CO2 saved match independent pandas math."""
    ref_ts = datetime.now(UTC)
    q4_df = _load_df(
        admin_dict_conn,
        "SELECT * FROM smartcity.fn_q4_predictive_interventions(%s)",
        (ref_ts,),
    )
    assert len(q4_df) == 1, (
        f"Expected 1 summary row from fn_q4_predictive_interventions, got {len(q4_df)}"
    )
    q4_row = q4_df.iloc[0]

    # Independent pandas cross-check from raw base tables using Africa/Tunis month bounds
    raw_df = _load_df(
        admin_dict_conn,
        """
        SELECT
            i.intervention_id,
            i.nature,
            i.status,
            i.cost_tnd::float8 AS cost_tnd,
            i.co2_impact_kg::float8 AS co2_impact_kg,
            i.started_at,
            mcr.avg_curative_cost_tnd::float8 AS avg_curative_cost_tnd,
            mcr.failure_co2_emission_kg::float8 AS failure_co2_emission_kg
        FROM smartcity.intervention i
        JOIN smartcity.maintenance_cost_ref mcr ON mcr.cost_ref_id = i.cost_ref_id
        """,
    )
    assert not raw_df.empty
    ref_tunis = pd.Timestamp(ref_ts).tz_convert("Africa/Tunis")
    started_tunis = pd.to_datetime(raw_df["started_at"], utc=True).dt.tz_convert("Africa/Tunis")
    in_month = (started_tunis.dt.year == ref_tunis.year) & (
        started_tunis.dt.month == ref_tunis.month
    )
    # SQL contract: nature='predictive' AND status <> 'cancelled'
    pred = raw_df[
        in_month & (raw_df["nature"] == "predictive") & (raw_df["status"] != "cancelled")
    ].copy()
    assert not pred.empty, (
        "Expected non-cancelled predictive interventions in current Africa/Tunis month"
    )

    expected_count = len(pred)
    expected_validated = int((pred["status"] == "validated").sum())
    expected_savings = float((pred["avg_curative_cost_tnd"] - pred["cost_tnd"]).sum())
    expected_co2_saved = float((pred["failure_co2_emission_kg"] - pred["co2_impact_kg"]).sum())

    assert int(q4_row["predictive_count"]) == expected_count
    assert int(q4_row["validated_count"]) == expected_validated
    assert math.isclose(
        float(q4_row["total_savings_tnd"]), expected_savings, rel_tol=1e-4, abs_tol=0.05
    )
    assert math.isclose(
        float(q4_row["total_co2_saved_kg"]), expected_co2_saved, rel_tol=1e-4, abs_tol=0.05
    )


def test_q5_top_co2_trips_crosscheck_pandas(
    admin_dict_conn: psycopg.Connection[dict[str, Any]],
) -> None:
    """Q5 top CO2 saved calculation matches independent Python/pandas computation."""
    q5_trips = _load_df(admin_dict_conn, "SELECT * FROM smartcity.v_q5_top_co2_trips")
    q5_corridors = _load_df(admin_dict_conn, "SELECT * FROM smartcity.v_q5_top_co2_corridors")
    assert not q5_trips.empty, "v_q5_top_co2_trips returned no rows"
    assert not q5_corridors.empty, "v_q5_top_co2_corridors returned no rows"

    raw_trips = _load_df(
        admin_dict_conn,
        """
        SELECT
            t.trip_id,
            t.distance_km::float8 AS distance_km,
            vf.g_co2_per_km::float8 AS vehicle_g_co2_per_km,
            bf.g_co2_per_km::float8 AS baseline_g_co2_per_km
        FROM smartcity.vehicle_trip t
        JOIN smartcity.emission_factor vf ON vf.factor_id = t.vehicle_factor_id
        JOIN smartcity.emission_factor bf ON bf.factor_id = t.baseline_factor_id
        """,
    )
    raw_trips["expected_co2_saved_kg"] = (
        (raw_trips["baseline_g_co2_per_km"] - raw_trips["vehicle_g_co2_per_km"])
        * raw_trips["distance_km"]
        / 1000.0
    )
    expected_top = raw_trips.sort_values("expected_co2_saved_kg", ascending=False).head(10)

    co2_col = next(
        (c for c in q5_trips.columns if "co2" in c.lower() and "saved" in c.lower()),
        None,
    )
    assert co2_col is not None, (
        f"Expected co2 saved column in Q5 trips, got {list(q5_trips.columns)}"
    )
    assert "trip_id" in q5_trips.columns

    merged = q5_trips.head(10).merge(
        expected_top[["trip_id", "expected_co2_saved_kg"]], on="trip_id", how="inner"
    )
    assert len(merged) == min(10, len(q5_trips)), "Q5 top 10 trip_ids disagree with pandas top 10"
    for _, row in merged.iterrows():
        assert math.isclose(
            float(row[co2_col]),
            float(row["expected_co2_saved_kg"]),
            rel_tol=1e-4,
            abs_tol=0.01,
        ), (
            f"CO2 mismatch on trip_id={row['trip_id']}: "
            f"SQL={row[co2_col]} vs pandas={row['expected_co2_saved_kg']}"
        )

    # Cross-check aggregate corridor total CO2 saved against raw trips sum
    assert math.isclose(
        float(q5_corridors["total_co2_saved_kg"].astype(float).sum()),
        float(raw_trips["expected_co2_saved_kg"].sum()),
        rel_tol=1e-3,
        abs_tol=0.5,
    )


def test_i1_traffic_pollution_lag_positive_corr(
    admin_dict_conn: psycopg.Connection[dict[str, Any]],
) -> None:
    """I1 detects positive NO2 lag-1/2h correlation on unmodified real CAMS air quality."""
    df = _load_df(admin_dict_conn, "SELECT * FROM smartcity.v_i1_traffic_pollution_lag")
    assert not df.empty, "v_i1_traffic_pollution_lag returned no rows"
    by_lag = df.groupby("lag_hours")[["corr_flow_pm25", "corr_flow_no2"]].apply(
        lambda g: g.astype(float).mean()
    )
    # On unmodified regional CAMS data, NO2 reflects local diurnal traffic peaking at 1-2h,
    # while coastal PM2.5 is driven primarily by regional meteorology (values stay bounded).
    assert float(by_lag["corr_flow_no2"].max()) > 0.15
    assert int(by_lag["corr_flow_no2"].idxmax()) in (1, 2)
    pm25_vals = df["corr_flow_pm25"].dropna().astype(float)
    assert not pm25_vals.empty
    assert ((pm25_vals >= -1.0) & (pm25_vals <= 1.0)).all()


def test_i2_maintenance_mtbf_roi(admin_dict_conn: psycopg.Connection[dict[str, Any]]) -> None:
    """I2 returns non-empty, coherent maintenance MTBF/ROI metrics."""
    df = _load_df(admin_dict_conn, "SELECT * FROM smartcity.v_i2_maintenance_mtbf_roi")
    assert not df.empty, "v_i2_maintenance_mtbf_roi returned no rows"
    for col in df.select_dtypes(include="number").columns:
        vals = df[col].dropna().astype(float)
        assert all(math.isfinite(v) for v in vals), f"Non-finite values in I2 column {col}"


def test_i3_ai_validation_audit(admin_dict_conn: psycopg.Connection[dict[str, Any]]) -> None:
    """I3 returns non-empty AI verdict vs human validator audit with non-trivial disagreements."""
    df = _load_df(admin_dict_conn, "SELECT * FROM smartcity.v_i3_ai_validation_audit")
    assert not df.empty, "v_i3_ai_validation_audit returned no rows"
    assert len(df) >= 2, "Expected non-trivial I3 confusion matrix / audit buckets"
    assert int(df["true_positives"].sum()) > 0
    disagreements = (
        int(df["false_positives"].sum())
        + int(df["false_negatives"].sum())
        + int(df["manual_review_count"].sum())
    )
    assert disagreements > 0, "Expected non-trivial AI vs human disagreements in I3"


def test_i4_sensor_anomalies_real_data(
    admin_dict_conn: psycopg.Connection[dict[str, Any]],
) -> None:
    """I4 detects real rolling Z-score spikes; frozen_sensor may be 0 on unmodified CAMS data."""
    df = _load_df(admin_dict_conn, "SELECT * FROM smartcity.v_i4_sensor_anomalies")
    assert not df.empty, "v_i4_sensor_anomalies returned no rows"
    allowed_types = {"frozen_sensor", "high_spike", "low_spike"}
    found_types = set(df["anomaly_type"].dropna().unique())
    assert found_types.issubset(allowed_types), f"Unexpected anomaly types: {found_types}"
    assert "high_spike" in found_types, "Expected rolling high_spike anomalies in I4"
    assert "low_spike" in found_types, "Expected rolling low_spike anomalies in I4"
    for col in ("z_score", "rolling_stddev"):
        vals = df[col].dropna().astype(float)
        assert all(math.isfinite(v) for v in vals), f"Non-finite values in I4 column {col}"
    assert (df["rolling_stddev"].dropna().astype(float) >= 0.0).all()


def test_i5_corridor_prioritization(admin_dict_conn: psycopg.Connection[dict[str, Any]]) -> None:
    """I5 returns non-empty, finite corridor prioritization scores."""
    df = _load_df(admin_dict_conn, "SELECT * FROM smartcity.v_i5_corridor_prioritization")
    assert not df.empty, "v_i5_corridor_prioritization returned no rows"
    for col in df.select_dtypes(include="number").columns:
        vals = df[col].dropna().astype(float)
        assert all(math.isfinite(v) for v in vals), f"Non-finite values in I5 column {col}"


def test_i6_district_sustainability_index(
    admin_dict_conn: psycopg.Connection[dict[str, Any]],
) -> None:
    """I6 returns all 6 districts with finite sustainability index scores."""
    df = _load_df(admin_dict_conn, "SELECT * FROM smartcity.v_i6_district_sustainability_index")
    assert len(df) == 6, f"Expected 6 districts in I6, got {len(df)}"
    for col in df.select_dtypes(include="number").columns:
        vals = df[col].dropna().astype(float)
        assert all(math.isfinite(v) for v in vals), f"Non-finite values in I6 column {col}"
