"""Read-only PostgreSQL / TimescaleDB data-access layer for Neo-Sousse 2030 dashboard.

Security and privacy guarantees:
- Connects strictly via DASHBOARD_DATABASE_URL (role_dashboard / ns_dashboard).
- Never falls back to admin or superuser credentials.
- Pins default_transaction_read_only=on and TimeZone=Africa/Tunis on pooled connections.
- Never selects raw smartcity.citizen PII columns (reads pseudonymized views only).
- Redacts citizen PII payloads defensively when reading ops.etl_reject summaries.
- Binds all filter parameters via psycopg parameterized queries (%s).
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any
from urllib.parse import quote_plus
from zoneinfo import ZoneInfo

import pandas as pd
import psycopg
import streamlit as st
from dotenv import load_dotenv
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env", override=False)

TUNIS_TZ = ZoneInfo(os.getenv("APP_TIMEZONE", "Africa/Tunis"))
DATA_REPORTS_DIR = PROJECT_ROOT / os.getenv("DATA_REPORTS_DIR", "data/reports")

WINDOW_OPTIONS: dict[str, int] = {
    "Last 24 hours": 24,
    "Last 7 days": 24 * 7,
    "Last 30 days": 24 * 30,
    "Last 90 days": 24 * 90,
}

PII_PAYLOAD_KEYS = ("first_name", "last_name", "email", "phone", "address")


class DashboardConfigError(RuntimeError):
    """Raised when required read-only dashboard DB configuration is missing."""


@dataclass(frozen=True)
class GlobalFilters:
    """Shared filters controlled from the top header bar across all pages."""

    district_ids: tuple[int, ...]
    district_names: tuple[str, ...]
    ref_ts: datetime
    window_hours: int
    window_label: str
    is_all_districts: bool

    @property
    def start_ts(self) -> datetime:
        return self.ref_ts - timedelta(hours=self.window_hours)


def get_dashboard_dsn() -> str:
    """Return read-only DASHBOARD_DATABASE_URL or fail closed (no admin fallback)."""
    dsn = os.getenv("DASHBOARD_DATABASE_URL", "").strip()
    if dsn:
        return dsn
    host = os.getenv("POSTGRES_HOST", "").strip()
    port = os.getenv("POSTGRES_PORT", "5433").strip()
    db_name = quote_plus(os.getenv("POSTGRES_DB", "neosousse").strip())
    user = quote_plus(os.getenv("NS_DASHBOARD_USER", "").strip())
    password = quote_plus(os.getenv("NS_DASHBOARD_PASSWORD", "").strip())
    if host and user and password:
        return f"postgresql://{user}:{password}@{host}:{port}/{db_name}"
    raise DashboardConfigError(
        "DASHBOARD_DATABASE_URL is not configured. Copy .env.example to .env and ensure "
        "read-only role_dashboard credentials (ns_dashboard) are set."
    )


@st.cache_resource(show_spinner=False)
def _get_pool() -> ConnectionPool[psycopg.Connection[dict[str, Any]]]:
    """Create a shared read-only psycopg connection pool pinned to Africa/Tunis."""
    dsn = get_dashboard_dsn()
    return ConnectionPool(
        conninfo=dsn,
        min_size=1,
        max_size=6,
        timeout=10.0,
        open=True,
        kwargs={
            "row_factory": dict_row,
            "options": "-c default_transaction_read_only=on -c TimeZone=Africa/Tunis",
            "connect_timeout": 8,
        },
    )


def _normalize_df(df: pd.DataFrame) -> pd.DataFrame:
    """Convert Decimal object columns cleanly to float for ECharts/PyDeck."""
    if df.empty:
        return df
    for col in df.columns:
        if df[col].dtype == object:
            non_null = df[col].dropna()
            if not non_null.empty and all(isinstance(v, Decimal) for v in non_null):
                df[col] = df[col].apply(lambda x: float(x) if isinstance(x, Decimal) else x)
    return df


@st.cache_data(ttl=60, max_entries=250, show_spinner=False)
def query_df(sql: str, params: tuple[Any, ...] = ()) -> pd.DataFrame:
    """Execute a cached, read-only parameterized SELECT and return a DataFrame."""
    pool = _get_pool()
    with pool.connection() as conn, conn.cursor() as cur:
        cur.execute(sql, params or None)
        rows = cur.fetchall()
        if not rows:
            cols = [desc.name for desc in cur.description] if cur.description else []
            return pd.DataFrame(columns=cols)
        return _normalize_df(pd.DataFrame(rows))


def clear_all_caches() -> None:
    """Invalidate cached query data so the user can manually pull fresh results."""
    query_df.clear()


def _district_filter_list(district_ids: tuple[int, ...]) -> list[int]:
    return [int(d) for d in district_ids] if district_ids else [-1]


def extract_polygon_rings(geojson_obj: Any) -> list[list[list[float]]]:
    """Extract outer [lon, lat] rings from a GeoJSON Polygon or MultiPolygon."""
    if not isinstance(geojson_obj, dict):
        return []
    gtype = geojson_obj.get("type")
    coords = geojson_obj.get("coordinates", [])
    if gtype == "Polygon" and coords:
        return [coords[0]]
    if gtype == "MultiPolygon" and coords:
        return [poly[0] for poly in coords if poly]
    if gtype == "Feature" and isinstance(geojson_obj.get("geometry"), dict):
        return extract_polygon_rings(geojson_obj["geometry"])
    return []


# ---------------------------------------------------------------------------
# Identity, Territory & Reference Time Bounds
# ---------------------------------------------------------------------------


def get_db_identity() -> dict[str, str]:
    """Return active database user, database name, and read-only session status."""
    df = query_df(
        """
        SELECT
            current_user AS db_user,
            session_user AS session_user,
            current_database() AS db_name,
            current_setting('transaction_read_only') AS read_only
        """
    )
    if df.empty:
        return {
            "db_user": "unknown",
            "session_user": "unknown",
            "db_name": "unknown",
            "read_only": "on",
        }
    row = df.iloc[0]
    return {k: str(row[k]) for k in row.index}


def get_districts() -> pd.DataFrame:
    """Load the 6 Neo-Sousse districts including parsed boundary GeoJSON."""
    df = query_df(
        """
        SELECT
            district_id,
            code,
            name,
            is_metro_extension,
            area_km2,
            estimated_population,
            center_lat,
            center_lon,
            boundary_geojson
        FROM smartcity.district
        ORDER BY is_metro_extension, name
        """
    )
    if not df.empty and "boundary_geojson" in df.columns:
        df = df.copy()
        df["boundary_geojson"] = df["boundary_geojson"].apply(
            lambda g: json.loads(g) if isinstance(g, str) else g
        )
    return df


def get_reference_time_bounds() -> tuple[datetime, datetime]:
    """Return min/max sensor reading timestamps to anchor date filters."""
    df = query_df(
        """
        SELECT MIN(ts) AS min_ts, MAX(ts) AS max_ts
        FROM smartcity.sensor_reading
        """
    )
    now_tunis = datetime.now(TUNIS_TZ)
    if df.empty or pd.isna(df.iloc[0]["max_ts"]):
        return now_tunis - timedelta(days=90), now_tunis
    min_ts = pd.Timestamp(df.iloc[0]["min_ts"]).to_pydatetime().astimezone(TUNIS_TZ)
    max_ts = pd.Timestamp(df.iloc[0]["max_ts"]).to_pydatetime().astimezone(TUNIS_TZ)
    return min_ts, max_ts


def resolve_global_filters(
    selected_names: list[str] | None,
    ref_date: Any,
    window_label: str,
    districts_df: pd.DataFrame,
    max_ts: datetime,
) -> GlobalFilters:
    """Build a normalized GlobalFilters object from top-bar widget values."""
    all_names = districts_df["name"].tolist() if not districts_df.empty else []
    name_to_id = (
        dict(zip(districts_df["name"].tolist(), districts_df["district_id"].tolist(), strict=False))
        if not districts_df.empty
        else {}
    )
    chosen = [n for n in (selected_names or []) if n in all_names]
    is_all = len(chosen) == 0 or len(chosen) == len(all_names)
    effective_names = all_names if is_all else chosen
    effective_ids = tuple(int(name_to_id[n]) for n in effective_names if n in name_to_id)
    window_hours = WINDOW_OPTIONS.get(window_label, 24)

    if ref_date is None or ref_date == max_ts.date():
        ref_ts = max_ts
    else:
        ref_ts = datetime(
            ref_date.year, ref_date.month, ref_date.day, 23, 59, 59, 999999, tzinfo=TUNIS_TZ
        )

    return GlobalFilters(
        district_ids=effective_ids,
        district_names=tuple(effective_names),
        ref_ts=ref_ts.astimezone(UTC),
        window_hours=window_hours,
        window_label=window_label if window_label in WINDOW_OPTIONS else "Last 24 hours",
        is_all_districts=is_all,
    )


# ---------------------------------------------------------------------------
# Overview Executive Strip Queries
# ---------------------------------------------------------------------------


def get_sensor_network_status(
    start_ts: datetime,
    end_ts: datetime,
    district_ids: tuple[int, ...],
) -> pd.DataFrame:
    """Compute time-weighted SLA uptime per sensor type for the Overview card."""
    return query_df(
        """
        WITH intervals AS (
            SELECT
                st.code AS sensor_type_code,
                st.label AS sensor_type_label,
                h.status,
                GREATEST(
                    0.0,
                    EXTRACT(
                        EPOCH FROM (
                            LEAST(COALESCE(h.ended_at, %s), COALESCE(s.retired_at, %s), %s)
                            - GREATEST(h.started_at, s.installed_at, %s)
                        )
                    ) / 3600.0
                ) AS overlap_hours
            FROM smartcity.sensor s
            JOIN smartcity.sensor_type st ON st.sensor_type_id = s.sensor_type_id
            JOIN smartcity.sensor_status_history h ON h.sensor_id = s.sensor_id
            WHERE s.district_id = ANY(%s)
              AND h.started_at < %s
              AND COALESCE(h.ended_at, 'infinity'::timestamptz) > %s
              AND s.installed_at < %s
              AND COALESCE(s.retired_at, 'infinity'::timestamptz) > %s
        )
        SELECT
            sensor_type_code,
            sensor_type_label,
            ROUND(
                (100.0 * SUM(overlap_hours) FILTER (WHERE status = 'active')
                 / NULLIF(SUM(overlap_hours), 0))::numeric,
                1
            ) AS uptime_pct,
            ROUND(SUM(overlap_hours)::numeric, 1) AS monitored_hours
        FROM intervals
        GROUP BY sensor_type_code, sensor_type_label
        ORDER BY CASE sensor_type_code
            WHEN 'air_quality' THEN 1
            WHEN 'traffic' THEN 2
            WHEN 'energy' THEN 3
            WHEN 'waste' THEN 4
            WHEN 'lighting' THEN 5
            ELSE 9
        END
        """,
        (
            end_ts,
            end_ts,
            end_ts,
            start_ts,
            _district_filter_list(district_ids),
            end_ts,
            start_ts,
            end_ts,
            start_ts,
        ),
    )


def get_recent_activity(
    ref_ts: datetime,
    district_ids: tuple[int, ...],
    limit: int = 5,
) -> pd.DataFrame:
    """Return recent real events across air alerts, maintenance, and consultations (no PII)."""
    d_ids = _district_filter_list(district_ids)
    return query_df(
        """
        WITH alerts AS (
            SELECT
                ca.bucket AS event_ts,
                CASE
                    WHEN mt.crit_threshold IS NOT NULL AND ca.avg_value >= mt.crit_threshold
                        THEN 'bad'
                    ELSE 'warn'
                END AS tone,
                'Air threshold: ' || UPPER(mt.code) || ' '
                    || ROUND(ca.avg_value::numeric, 1)::text || ' ' || mt.unit AS title,
                d.name || ' (warn ' || mt.warn_threshold::text || ' ' || mt.unit || ')' AS detail,
                'air' AS category
            FROM smartcity.ca_air_quality_hourly ca
            JOIN smartcity.sensor s ON s.sensor_id = ca.sensor_id
            JOIN smartcity.sensor_type st ON st.sensor_type_id = s.sensor_type_id
            JOIN smartcity.metric_type mt ON mt.metric_type_id = ca.metric_type_id
            JOIN smartcity.district d ON d.district_id = s.district_id
            WHERE st.code = 'air_quality'
              AND s.district_id = ANY(%s)
              AND ca.bucket <= %s
              AND mt.warn_threshold IS NOT NULL
              AND ca.avg_value >= mt.warn_threshold
            ORDER BY ca.bucket DESC, ca.avg_value DESC
            LIMIT 4
        ),
        maint AS (
            SELECT
                COALESCE(i.ended_at, i.started_at) AS event_ts,
                'good' AS tone,
                INITCAP(i.nature) || ' maintenance ' || REPLACE(i.status, '_', ' ') AS title,
                d.name || ' · ' || st.label AS detail,
                'maintenance' AS category
            FROM smartcity.intervention i
            JOIN smartcity.sensor s ON s.sensor_id = i.sensor_id
            JOIN smartcity.sensor_type st ON st.sensor_type_id = s.sensor_type_id
            JOIN smartcity.district d ON d.district_id = s.district_id
            WHERE s.district_id = ANY(%s)
              AND i.status = 'validated'
              AND COALESCE(i.ended_at, i.started_at) <= %s
            ORDER BY COALESCE(i.ended_at, i.started_at) DESC
            LIMIT 4
        ),
        consult AS (
            SELECT
                MAX(cp.participated_at) AS event_ts,
                'info' AS tone,
                COUNT(*)::text || ' consultation responses logged' AS title,
                co.title AS detail,
                'citizen' AS category
            FROM smartcity.consultation_participation cp
            JOIN smartcity.consultation co ON co.consultation_id = cp.consultation_id
            JOIN smartcity.v_citizen_public_profile p ON p.citizen_id = cp.citizen_id
            WHERE p.data_consent = TRUE
              AND (co.district_id IS NULL OR co.district_id = ANY(%s))
              AND cp.participated_at <= %s
            GROUP BY co.consultation_id, co.title
            ORDER BY MAX(cp.participated_at) DESC
            LIMIT 2
        ),
        fleet_evt AS (
            SELECT
                t.arrived_at AS event_ts,
                'info' AS tone,
                'Eco-trip completed: ' || v.license_plate AS title,
                orig.name || ' → ' || dest.name AS detail,
                'fleet' AS category
            FROM smartcity.vehicle_trip t
            JOIN smartcity.autonomous_vehicle v ON v.vehicle_id = t.vehicle_id
            JOIN smartcity.urban_station orig ON orig.station_id = t.origin_station_id
            JOIN smartcity.urban_station dest ON dest.station_id = t.destination_station_id
            WHERE (orig.district_id = ANY(%s) OR dest.district_id = ANY(%s))
              AND t.arrived_at <= %s
            ORDER BY t.arrived_at DESC
            LIMIT 2
        ),
        combined AS (
            SELECT *, ROW_NUMBER() OVER (PARTITION BY category ORDER BY event_ts DESC) AS rn
            FROM (
                SELECT * FROM alerts
                UNION ALL SELECT * FROM maint
                UNION ALL SELECT * FROM consult
                UNION ALL SELECT * FROM fleet_evt
            ) u
        )
        SELECT event_ts, tone, title, detail, category
        FROM combined
        ORDER BY rn, event_ts DESC
        LIMIT %s
        """,
        (d_ids, ref_ts, d_ids, ref_ts, d_ids, ref_ts, d_ids, d_ids, ref_ts, int(limit)),
    )


def get_fleet_operations_preview(
    district_ids: tuple[int, ...],
    limit: int = 5,
) -> pd.DataFrame:
    """Return latest status and most recent corridor for autonomous vehicles."""
    d_ids = _district_filter_list(district_ids)
    return query_df(
        """
        WITH last_trip AS (
            SELECT DISTINCT ON (t.vehicle_id)
                t.vehicle_id,
                orig.code || ' → ' || dest.code AS corridor_label,
                orig.district_id AS orig_d,
                dest.district_id AS dest_d,
                t.departed_at
            FROM smartcity.vehicle_trip t
            JOIN smartcity.urban_station orig ON orig.station_id = t.origin_station_id
            JOIN smartcity.urban_station dest ON dest.station_id = t.destination_station_id
            ORDER BY t.vehicle_id, t.departed_at DESC
        ),
        ranked AS (
            SELECT
                v.license_plate,
                v.status,
                et.code AS energy_code,
                COALESCE(lt.corridor_label, '—') AS route_label,
                vp.energy_level_pct,
                ROW_NUMBER() OVER (PARTITION BY v.status ORDER BY v.license_plate) AS rn
            FROM smartcity.autonomous_vehicle v
            JOIN smartcity.energy_type et ON et.energy_type_id = v.energy_type_id
            LEFT JOIN last_trip lt ON lt.vehicle_id = v.vehicle_id
            LEFT JOIN LATERAL (
                SELECT energy_level_pct
                FROM smartcity.vehicle_position p
                WHERE p.vehicle_id = v.vehicle_id
                ORDER BY p.ts DESC
                LIMIT 1
            ) vp ON TRUE
            WHERE lt.vehicle_id IS NULL OR lt.orig_d = ANY(%s) OR lt.dest_d = ANY(%s)
        )
        SELECT license_plate, status, energy_code, route_label, energy_level_pct
        FROM ranked
        ORDER BY rn, CASE status
            WHEN 'in_service' THEN 1
            WHEN 'charging' THEN 2
            WHEN 'maintenance' THEN 3
            ELSE 4
        END, license_plate
        LIMIT %s
        """,
        (d_ids, d_ids, int(limit)),
    )


def get_environment_multi_series(
    ref_ts: datetime,
    hours: int,
    district_ids: tuple[int, ...],
) -> pd.DataFrame:
    """Hourly mean series for EAQI, PM2.5, and NO2 across selected districts."""
    return query_df(
        """
        SELECT
            ca.bucket,
            mt.code AS metric_code,
            ROUND(AVG(ca.avg_value)::numeric, 2) AS avg_value
        FROM smartcity.ca_air_quality_hourly ca
        JOIN smartcity.sensor s ON s.sensor_id = ca.sensor_id
        JOIN smartcity.sensor_type st ON st.sensor_type_id = s.sensor_type_id
        JOIN smartcity.metric_type mt ON mt.metric_type_id = ca.metric_type_id
        WHERE st.code = 'air_quality'
          AND mt.code IN ('aqi', 'pm25', 'no2')
          AND s.district_id = ANY(%s)
          AND ca.bucket > (%s - make_interval(hours => GREATEST(%s, 1)))
          AND ca.bucket <= %s
        GROUP BY ca.bucket, mt.code
        ORDER BY ca.bucket, mt.code
        """,
        (_district_filter_list(district_ids), ref_ts, int(hours), ref_ts),
    )


# ---------------------------------------------------------------------------
# Catalog / Ops helpers
# ---------------------------------------------------------------------------


def get_etl_runs() -> pd.DataFrame:
    return query_df(
        """
        SELECT
            etl_run_id,
            pipeline_name,
            source_kind,
            started_at,
            finished_at,
            status,
            rows_read,
            rows_loaded,
            rows_rejected,
            rows_duplicated,
            (rows_read = rows_loaded + rows_rejected + rows_duplicated) AS reconciled,
            LEFT(source_checksum, 12) AS checksum_prefix,
            source_url,
            source_note,
            error_message
        FROM ops.etl_run
        ORDER BY started_at DESC, etl_run_id DESC
        """
    )


def get_data_provenance_summary() -> pd.DataFrame:
    """Read live per-source provenance summary (zero PII)."""
    return query_df(
        """
        SELECT
            pipeline_name,
            source_kind,
            status,
            cumulative_rows_loaded,
            cumulative_rows_rejected,
            rows_loaded AS latest_rows_loaded,
            rows_duplicated AS latest_rows_duplicated,
            total_runs,
            source_url,
            source_note,
            finished_at
        FROM ops.v_data_provenance_summary
        ORDER BY source_kind, pipeline_name
        """
    )


def _redact_payload_json(raw: Any) -> str:
    """Defensively redact citizen PII keys before displaying reject payloads in UI."""
    try:
        obj = json.loads(raw) if isinstance(raw, str) else raw
    except (TypeError, json.JSONDecodeError):
        return "[unparseable payload]"
    if isinstance(obj, dict):
        cleaned = {
            k: ("[redacted]" if k.lower() in PII_PAYLOAD_KEYS else v) for k, v in obj.items()
        }
        return json.dumps(cleaned, ensure_ascii=False)
    return json.dumps(obj, ensure_ascii=False)


def get_etl_rejects_safe(limit: int = 200) -> pd.DataFrame:
    """Return quarantined rejects with citizen PII fields redacted in the UI."""
    df = query_df(
        """
        SELECT
            reject_id,
            etl_run_id,
            source_file,
            line_number,
            rule_code,
            error_detail,
            raw_payload::text AS raw_payload,
            created_at
        FROM ops.etl_reject
        WHERE source_file NOT ILIKE '%%citizen%%'
        ORDER BY created_at DESC, reject_id DESC
        LIMIT %s
        """,
        (int(limit),),
    )
    if not df.empty and "raw_payload" in df.columns:
        df = df.copy()
        df["raw_payload"] = df["raw_payload"].apply(_redact_payload_json)
    return df


def get_etl_reject_summary() -> pd.DataFrame:
    return query_df(
        """
        SELECT
            source_file,
            rule_code,
            COUNT(*) AS reject_count
        FROM ops.etl_reject
        GROUP BY source_file, rule_code
        ORDER BY reject_count DESC, source_file, rule_code
        """
    )


def get_periodic_reports() -> pd.DataFrame:
    return query_df(
        """
        SELECT
            report_id,
            report_type,
            period_start,
            period_end,
            generated_at,
            artifact_path,
            summary_json,
            etl_run_id
        FROM ops.periodic_report
        ORDER BY generated_at DESC, report_id DESC
        """
    )


def get_sql_view_definitions() -> pd.DataFrame:
    """Inspect live pg_views / pg_matviews / pg_proc definitions."""
    return query_df(
        """
        SELECT
            schemaname AS schema_name,
            viewname AS object_name,
            'VIEW' AS object_type,
            definition
        FROM pg_views
        WHERE schemaname IN ('smartcity', 'ops')
        UNION ALL
        SELECT
            schemaname AS schema_name,
            matviewname AS object_name,
            'MATERIALIZED VIEW' AS object_type,
            definition
        FROM pg_matviews
        WHERE schemaname IN ('smartcity', 'ops')
        UNION ALL
        SELECT
            n.nspname AS schema_name,
            p.proname || '(' || pg_get_function_identity_arguments(p.oid) || ')' AS object_name,
            'FUNCTION' AS object_type,
            pg_get_functiondef(p.oid) AS definition
        FROM pg_proc p
        JOIN pg_namespace n ON n.oid = p.pronamespace
        WHERE n.nspname = 'smartcity'
          AND p.proname LIKE %s
        ORDER BY schema_name, object_type DESC, object_name
        """,
        ("fn_%",),
    )


def get_accessible_relations() -> pd.DataFrame:
    """Audit live privileges for current_user across smartcity and ops schemas."""
    return query_df(
        """
        SELECT
            table_schema,
            table_name,
            table_type,
            has_table_privilege(
                current_user, quote_ident(table_schema) || '.' || quote_ident(table_name), 'SELECT'
            ) AS can_select,
            has_table_privilege(
                current_user, quote_ident(table_schema) || '.' || quote_ident(table_name), 'INSERT'
            ) AS can_insert,
            has_table_privilege(
                current_user, quote_ident(table_schema) || '.' || quote_ident(table_name), 'UPDATE'
            ) AS can_update,
            has_table_privilege(
                current_user, quote_ident(table_schema) || '.' || quote_ident(table_name), 'DELETE'
            ) AS can_delete
        FROM information_schema.tables
        WHERE table_schema IN ('smartcity', 'ops')
        ORDER BY table_schema, table_type, table_name
        """
    )


# ---------------------------------------------------------------------------
# Q1: Air Quality & Spatial Pollution
# ---------------------------------------------------------------------------


def get_q1_polluted_zones(ref_ts: datetime, hours: int = 24) -> pd.DataFrame:
    return query_df(
        "SELECT * FROM smartcity.fn_q1_polluted_zones(%s, %s)",
        (ref_ts, int(hours)),
    )


def get_air_sensor_window_stats(
    ref_ts: datetime,
    hours: int,
    metric_code: str,
    district_ids: tuple[int, ...],
) -> pd.DataFrame:
    """Aggregate pollutant metrics per air-quality sensor for PyDeck map layers."""
    return query_df(
        """
        SELECT
            s.sensor_id::text AS sensor_id,
            s.district_id,
            d.code AS district_code,
            d.name AS district_name,
            d.is_metro_extension,
            s.latitude,
            s.longitude,
            mt.code AS metric_code,
            mt.label AS metric_label,
            mt.unit,
            mt.warn_threshold,
            mt.crit_threshold,
            ROUND(AVG(ca.avg_value)::numeric, 2) AS avg_value,
            ROUND(MAX(ca.max_value)::numeric, 2) AS max_value,
            ROUND(MIN(ca.min_value)::numeric, 2) AS min_value,
            SUM(ca.reading_count)::bigint AS reading_count,
            COUNT(*) FILTER (
                WHERE mt.warn_threshold IS NOT NULL AND ca.avg_value >= mt.warn_threshold
            )::bigint AS warn_hours,
            COUNT(*) FILTER (
                WHERE mt.crit_threshold IS NOT NULL AND ca.avg_value >= mt.crit_threshold
            )::bigint AS crit_hours,
            COALESCE(sh.status, 'retired') AS current_status
        FROM smartcity.ca_air_quality_hourly ca
        JOIN smartcity.sensor s ON s.sensor_id = ca.sensor_id
        JOIN smartcity.sensor_type st ON st.sensor_type_id = s.sensor_type_id
        JOIN smartcity.metric_type mt ON mt.metric_type_id = ca.metric_type_id
        JOIN smartcity.district d ON d.district_id = s.district_id
        LEFT JOIN smartcity.sensor_status_history sh
               ON sh.sensor_id = s.sensor_id AND sh.ended_at IS NULL
        WHERE st.code = 'air_quality'
          AND mt.code = %s
          AND s.district_id = ANY(%s)
          AND ca.bucket > (%s - make_interval(hours => GREATEST(%s, 1)))
          AND ca.bucket <= %s
        GROUP BY
            s.sensor_id, s.district_id, d.code, d.name, d.is_metro_extension,
            s.latitude, s.longitude, mt.code, mt.label, mt.unit,
            mt.warn_threshold, mt.crit_threshold, sh.status
        ORDER BY avg_value DESC NULLS LAST
        """,
        (metric_code, _district_filter_list(district_ids), ref_ts, int(hours), ref_ts),
    )


def get_air_quality_hourly_series(
    ref_ts: datetime,
    hours: int,
    metric_code: str,
    district_ids: tuple[int, ...],
) -> pd.DataFrame:
    return query_df(
        """
        SELECT
            ca.bucket,
            d.name AS district_name,
            d.district_id,
            mt.code AS metric_code,
            mt.unit,
            mt.warn_threshold,
            mt.crit_threshold,
            ROUND(AVG(ca.avg_value)::numeric, 2) AS avg_value,
            ROUND(MAX(ca.max_value)::numeric, 2) AS max_value
        FROM smartcity.ca_air_quality_hourly ca
        JOIN smartcity.sensor s ON s.sensor_id = ca.sensor_id
        JOIN smartcity.sensor_type st ON st.sensor_type_id = s.sensor_type_id
        JOIN smartcity.metric_type mt ON mt.metric_type_id = ca.metric_type_id
        JOIN smartcity.district d ON d.district_id = s.district_id
        WHERE st.code = 'air_quality'
          AND mt.code = %s
          AND s.district_id = ANY(%s)
          AND ca.bucket > (%s - make_interval(hours => GREATEST(%s, 1)))
          AND ca.bucket <= %s
        GROUP BY
            ca.bucket, d.name, d.district_id, mt.code, mt.unit,
            mt.warn_threshold, mt.crit_threshold
        ORDER BY ca.bucket, d.name
        """,
        (metric_code, _district_filter_list(district_ids), ref_ts, int(hours), ref_ts),
    )


def get_air_exceedance_summary(
    ref_ts: datetime,
    hours: int,
    district_ids: tuple[int, ...],
) -> pd.DataFrame:
    return query_df(
        """
        SELECT
            d.name AS district_name,
            mt.code AS metric_code,
            mt.label AS metric_label,
            mt.unit,
            mt.warn_threshold,
            mt.crit_threshold,
            COUNT(*) FILTER (
                WHERE mt.warn_threshold IS NOT NULL AND ca.avg_value >= mt.warn_threshold
            )::bigint AS warn_hours,
            COUNT(*) FILTER (
                WHERE mt.crit_threshold IS NOT NULL AND ca.avg_value >= mt.crit_threshold
            )::bigint AS crit_hours,
            COUNT(*)::bigint AS total_sensor_hours
        FROM smartcity.ca_air_quality_hourly ca
        JOIN smartcity.sensor s ON s.sensor_id = ca.sensor_id
        JOIN smartcity.sensor_type st ON st.sensor_type_id = s.sensor_type_id
        JOIN smartcity.metric_type mt ON mt.metric_type_id = ca.metric_type_id
        JOIN smartcity.district d ON d.district_id = s.district_id
        WHERE st.code = 'air_quality'
          AND s.district_id = ANY(%s)
          AND ca.bucket > (%s - make_interval(hours => GREATEST(%s, 1)))
          AND ca.bucket <= %s
        GROUP BY d.name, mt.code, mt.label, mt.unit, mt.warn_threshold, mt.crit_threshold
        ORDER BY crit_hours DESC, warn_hours DESC, d.name, mt.code
        """,
        (_district_filter_list(district_ids), ref_ts, int(hours), ref_ts),
    )


def get_air_metric_catalog() -> pd.DataFrame:
    return query_df(
        """
        SELECT mt.code, mt.label, mt.unit, mt.warn_threshold, mt.crit_threshold
        FROM smartcity.metric_type mt
        JOIN smartcity.sensor_type st ON st.sensor_type_id = mt.sensor_type_id
        WHERE st.code = 'air_quality'
        ORDER BY CASE mt.code
            WHEN 'aqi' THEN 1
            WHEN 'pm25' THEN 2
            WHEN 'pm10' THEN 3
            WHEN 'no2' THEN 4
            WHEN 'o3' THEN 5
            WHEN 'co' THEN 6
            ELSE 9
        END
        """
    )


# ---------------------------------------------------------------------------
# Q2: Sensors & Availability
# ---------------------------------------------------------------------------


def get_q2_sensor_availability(start_ts: datetime, end_ts: datetime) -> pd.DataFrame:
    return query_df(
        "SELECT * FROM smartcity.fn_q2_sensor_availability(%s, %s)",
        (start_ts, end_ts),
    )


def get_sensors_current(district_ids: tuple[int, ...]) -> pd.DataFrame:
    return query_df(
        """
        SELECT
            sensor_id::text AS sensor_id,
            sensor_type_code,
            sensor_type_label,
            owner_type,
            owner_name,
            district_id,
            district_name,
            is_metro_extension,
            latitude,
            longitude,
            installed_at,
            retired_at,
            COALESCE(current_status, 'retired') AS current_status,
            status_started_at,
            status_reason
        FROM smartcity.v_sensor_current_status
        WHERE district_id = ANY(%s)
        ORDER BY district_name, sensor_type_code, owner_name
        """,
        (_district_filter_list(district_ids),),
    )


def get_sensor_status_history(
    start_ts: datetime,
    end_ts: datetime,
    district_ids: tuple[int, ...],
    limit: int = 250,
) -> pd.DataFrame:
    return query_df(
        """
        SELECT
            h.history_id,
            s.sensor_id::text AS sensor_id,
            LEFT(s.sensor_id::text, 8) AS sensor_short,
            st.code AS sensor_type_code,
            st.label AS sensor_type_label,
            o.owner_type,
            o.name AS owner_name,
            d.name AS district_name,
            h.status,
            h.started_at,
            COALESCE(h.ended_at, %s) AS effective_end,
            h.ended_at,
            ROUND(
                (EXTRACT(EPOCH FROM (
                    LEAST(COALESCE(h.ended_at, %s), %s) - GREATEST(h.started_at, %s)
                )) / 3600.0)::numeric,
                1
            ) AS overlap_hours,
            h.reason
        FROM smartcity.sensor_status_history h
        JOIN smartcity.sensor s ON s.sensor_id = h.sensor_id
        JOIN smartcity.sensor_type st ON st.sensor_type_id = s.sensor_type_id
        JOIN smartcity.owner o ON o.owner_id = s.owner_id
        JOIN smartcity.district d ON d.district_id = s.district_id
        WHERE s.district_id = ANY(%s)
          AND h.started_at < %s
          AND COALESCE(h.ended_at, 'infinity'::timestamptz) > %s
        ORDER BY h.started_at DESC
        LIMIT %s
        """,
        (
            end_ts,
            end_ts,
            end_ts,
            start_ts,
            _district_filter_list(district_ids),
            end_ts,
            start_ts,
            int(limit),
        ),
    )


# ---------------------------------------------------------------------------
# Q4 + I2 + I3: Maintenance, MTBF/MTTR & AI Validation
# ---------------------------------------------------------------------------


def get_q4_predictive_summary(ref_ts: datetime) -> pd.DataFrame:
    return query_df(
        "SELECT * FROM smartcity.fn_q4_predictive_interventions(%s)",
        (ref_ts,),
    )


def get_q4_predictive_breakdown(
    ref_ts: datetime,
    district_ids: tuple[int, ...],
) -> pd.DataFrame:
    """Break down predictive interventions by status for the Africa/Tunis month."""
    return query_df(
        """
        WITH bounds AS (
            SELECT
                date_trunc('month', %s AT TIME ZONE 'Africa/Tunis') AS m_start,
                date_trunc('month', %s AT TIME ZONE 'Africa/Tunis') + INTERVAL '1 month' AS m_end
        )
        SELECT
            ve.status,
            COUNT(*)::integer AS ops_count,
            ROUND(SUM(ve.cost_tnd)::numeric, 2) AS actual_cost_tnd,
            ROUND(SUM(ve.curative_ref_cost_tnd)::numeric, 2) AS ref_cost_tnd,
            ROUND(SUM(ve.savings_tnd)::numeric, 2) AS savings_tnd,
            ROUND(SUM(ve.co2_saved_kg)::numeric, 2) AS co2_saved_kg
        FROM bounds b
        JOIN smartcity.v_intervention_enriched ve
          ON ve.nature = 'predictive'
         AND ve.status <> 'cancelled'
         AND ve.district_id = ANY(%s)
         AND ve.started_at >= (b.m_start AT TIME ZONE 'Africa/Tunis')
         AND ve.started_at <  (b.m_end   AT TIME ZONE 'Africa/Tunis')
        GROUP BY ve.status
        ORDER BY ops_count DESC, ve.status
        """,
        (ref_ts, ref_ts, _district_filter_list(district_ids)),
    )


def get_q4_predictive_monthly(district_ids: tuple[int, ...]) -> pd.DataFrame:
    return query_df(
        """
        SELECT
            date_trunc('month', started_at_tunis) AS month_start_tunis,
            COUNT(*)::bigint AS predictive_count,
            COUNT(*) FILTER (WHERE status = 'validated')::bigint AS validated_count,
            ROUND(SUM(cost_tnd)::numeric, 2) AS total_actual_cost_tnd,
            ROUND(SUM(curative_ref_cost_tnd)::numeric, 2) AS total_curative_ref_cost_tnd,
            ROUND(SUM(savings_tnd)::numeric, 2) AS total_savings_tnd,
            ROUND(SUM(co2_saved_kg)::numeric, 3) AS total_co2_saved_kg,
            ROUND((100.0 * SUM(savings_tnd) / NULLIF(SUM(curative_ref_cost_tnd), 0))::numeric, 2)
                AS avg_savings_pct
        FROM smartcity.v_intervention_enriched
        WHERE nature = 'predictive'
          AND status <> 'cancelled'
          AND district_id = ANY(%s)
        GROUP BY date_trunc('month', started_at_tunis)
        ORDER BY month_start_tunis
        """,
        (_district_filter_list(district_ids),),
    )


def get_interventions_enriched(district_ids: tuple[int, ...], limit: int = 150) -> pd.DataFrame:
    return query_df(
        """
        SELECT
            intervention_id::text AS intervention_id,
            sensor_id::text AS sensor_id,
            sensor_type_code,
            sensor_type_label,
            district_id,
            district_name,
            nature,
            status,
            started_at,
            started_at_tunis,
            ended_at,
            duration_minutes,
            cost_tnd,
            curative_ref_cost_tnd,
            savings_tnd,
            co2_impact_kg,
            curative_ref_co2_kg,
            co2_saved_kg,
            performer_count,
            validator_count,
            total_technicians,
            ai_model_name,
            ai_model_version,
            ai_verdict,
            ai_confidence_score,
            description
        FROM smartcity.v_intervention_enriched
        WHERE district_id = ANY(%s)
        ORDER BY started_at DESC
        LIMIT %s
        """,
        (_district_filter_list(district_ids), int(limit)),
    )


def get_i2_maintenance_mtbf_roi() -> pd.DataFrame:
    return query_df("SELECT * FROM smartcity.v_i2_maintenance_mtbf_roi")


def get_i3_ai_validation_audit() -> pd.DataFrame:
    return query_df("SELECT * FROM smartcity.v_i3_ai_validation_audit")


# ---------------------------------------------------------------------------
# Q3: Citizens, Mobility & Consultations (STRICTLY PSEUDONYMIZED + CONSENTED)
# ---------------------------------------------------------------------------


def get_q3_top_eco_citizens(district_ids: tuple[int, ...]) -> pd.DataFrame:
    """Strictly pseudonymized leaderboard (analytic_pseudonym ONLY)."""
    return query_df(
        """
        SELECT
            engagement_rank,
            analytic_pseudonym,
            district_id,
            district_code,
            district_name,
            consultations_attended,
            consultation_points,
            eco_actions_count,
            eco_action_points,
            total_co2_saved_kg,
            low_carbon_pref_count,
            total_engagement_score,
            engagement_score_normalized
        FROM smartcity.v_q3_top_eco_citizens
        WHERE district_id = ANY(%s)
        ORDER BY engagement_rank, analytic_pseudonym
        """,
        (_district_filter_list(district_ids),),
    )


def get_citizen_consent_summary(district_ids: tuple[int, ...]) -> pd.DataFrame:
    """Aggregated consent stats from pseudonymized v_citizen_public_profile."""
    return query_df(
        """
        SELECT
            district_name,
            COUNT(*)::integer AS total_citizens,
            COUNT(*) FILTER (WHERE data_consent = TRUE)::integer AS consented_citizens,
            COUNT(*) FILTER (WHERE data_consent = FALSE)::integer AS non_consented_citizens
        FROM smartcity.v_citizen_public_profile
        WHERE district_id = ANY(%s)
        GROUP BY district_name
        ORDER BY district_name
        """,
        (_district_filter_list(district_ids),),
    )


def get_mobility_preferences_agg(district_ids: tuple[int, ...]) -> pd.DataFrame:
    """Aggregate mobility preferences for consented citizens only."""
    return query_df(
        """
        SELECT
            mt.code AS mobility_code,
            mt.label AS mobility_label,
            mt.is_low_carbon,
            COUNT(*)::integer AS preference_count,
            ROUND(AVG(cmp.priority)::numeric, 2) AS avg_priority,
            ROUND(AVG(cmp.weekly_frequency)::numeric, 2) AS avg_weekly_freq,
            SUM(cmp.weekly_frequency)::bigint AS total_weekly_trips
        FROM smartcity.citizen_mobility_preference cmp
        JOIN smartcity.v_citizen_public_profile p ON p.citizen_id = cmp.citizen_id
        JOIN smartcity.mobility_type mt ON mt.mobility_type_id = cmp.mobility_type_id
        WHERE p.data_consent = TRUE
          AND p.district_id = ANY(%s)
        GROUP BY mt.code, mt.label, mt.is_low_carbon
        ORDER BY preference_count DESC, mt.label
        """,
        (_district_filter_list(district_ids),),
    )


def get_consultation_participation_agg(
    district_ids: tuple[int, ...],
    start_ts: datetime | None = None,
    end_ts: datetime | None = None,
) -> pd.DataFrame:
    """Aggregated consultation participation for consented citizens only."""
    d_ids = _district_filter_list(district_ids)
    if start_ts is not None and end_ts is not None:
        return query_df(
            """
            SELECT
                co.consultation_id::text AS consultation_id,
                co.title,
                co.theme,
                COALESCE(d.name, 'City-wide') AS district_name,
                cp.channel,
                DATE_TRUNC('week', cp.participated_at AT TIME ZONE 'Africa/Tunis')::date
                    AS week_start,
                COUNT(cp.participation_id)::integer AS participation_count
            FROM smartcity.consultation_participation cp
            JOIN smartcity.v_citizen_public_profile p ON p.citizen_id = cp.citizen_id
            JOIN smartcity.consultation co ON co.consultation_id = cp.consultation_id
            LEFT JOIN smartcity.district d ON d.district_id = co.district_id
            WHERE p.data_consent = TRUE
              AND p.district_id = ANY(%s)
              AND cp.participated_at >= %s
              AND cp.participated_at <= %s
            GROUP BY
                co.consultation_id, co.title, co.theme, d.name, cp.channel,
                DATE_TRUNC('week', cp.participated_at AT TIME ZONE 'Africa/Tunis')::date
            ORDER BY week_start, co.title
            """,
            (d_ids, start_ts, end_ts),
        )
    return query_df(
        """
        SELECT
            co.consultation_id::text AS consultation_id,
            co.title,
            co.theme,
            COALESCE(d.name, 'City-wide') AS district_name,
            cp.channel,
            DATE_TRUNC('week', cp.participated_at AT TIME ZONE 'Africa/Tunis')::date AS week_start,
            COUNT(cp.participation_id)::integer AS participation_count
        FROM smartcity.consultation_participation cp
        JOIN smartcity.v_citizen_public_profile p ON p.citizen_id = cp.citizen_id
        JOIN smartcity.consultation co ON co.consultation_id = cp.consultation_id
        LEFT JOIN smartcity.district d ON d.district_id = co.district_id
        WHERE p.data_consent = TRUE
          AND p.district_id = ANY(%s)
        GROUP BY
            co.consultation_id, co.title, co.theme, d.name, cp.channel,
            DATE_TRUNC('week', cp.participated_at AT TIME ZONE 'Africa/Tunis')::date
        ORDER BY week_start, co.title
        """,
        (d_ids,),
    )


def get_eco_actions_breakdown(district_ids: tuple[int, ...]) -> pd.DataFrame:
    """Aggregate citizen eco-action CO2 savings for consented citizens only."""
    return query_df(
        """
        SELECT
            ea.action_type,
            ea.validation_source,
            COUNT(*)::integer AS action_count,
            ROUND(SUM(ea.co2_saved_kg)::numeric, 2) AS total_co2_saved_kg,
            SUM(ea.awarded_points)::bigint AS total_points
        FROM smartcity.citizen_eco_action ea
        JOIN smartcity.v_citizen_public_profile p ON p.citizen_id = ea.citizen_id
        WHERE p.data_consent = TRUE
          AND p.district_id = ANY(%s)
        GROUP BY ea.action_type, ea.validation_source
        ORDER BY total_co2_saved_kg DESC
        """,
        (_district_filter_list(district_ids),),
    )


# ---------------------------------------------------------------------------
# Q5 + I5: Autonomous Vehicles, Emission Factors & Corridors
# ---------------------------------------------------------------------------


def get_latest_vehicle_positions() -> pd.DataFrame:
    """Latest telemetry ping per autonomous vehicle."""
    return query_df(
        """
        SELECT DISTINCT ON (v.vehicle_id)
            v.vehicle_id::text AS vehicle_id,
            v.license_plate,
            vt.label AS vehicle_type_label,
            et.code AS energy_type_code,
            et.label AS energy_type_label,
            et.is_renewable,
            v.status,
            v.range_km,
            vp.ts,
            vp.latitude,
            vp.longitude,
            vp.speed_kmh,
            vp.heading_deg,
            vp.energy_level_pct,
            vp.passenger_count
        FROM smartcity.autonomous_vehicle v
        JOIN smartcity.vehicle_type vt ON vt.vehicle_type_id = v.vehicle_type_id
        JOIN smartcity.energy_type et ON et.energy_type_id = v.energy_type_id
        LEFT JOIN smartcity.vehicle_position vp ON vp.vehicle_id = v.vehicle_id
        ORDER BY v.vehicle_id, vp.ts DESC NULLS LAST
        """
    )


def get_urban_stations(district_ids: tuple[int, ...] | None = None) -> pd.DataFrame:
    if district_ids:
        return query_df(
            """
            SELECT
                us.station_id, us.code, us.name, us.district_id,
                d.name AS district_name, us.latitude, us.longitude
            FROM smartcity.urban_station us
            JOIN smartcity.district d ON d.district_id = us.district_id
            WHERE us.district_id = ANY(%s)
            ORDER BY d.name, us.name
            """,
            (_district_filter_list(district_ids),),
        )
    return query_df(
        """
        SELECT
            us.station_id, us.code, us.name, us.district_id,
            d.name AS district_name, us.latitude, us.longitude
        FROM smartcity.urban_station us
        JOIN smartcity.district d ON d.district_id = us.district_id
        ORDER BY d.name, us.name
        """
    )


def get_fleet_kpis(
    district_ids: tuple[int, ...] | None = None,
    start_ts: datetime | None = None,
    end_ts: datetime | None = None,
) -> pd.DataFrame:
    """Compute trip KPIs with distance-weighted CO2 savings efficiency."""
    clauses: list[str] = []
    params: list[Any] = []
    if district_ids:
        d_ids = _district_filter_list(district_ids)
        clauses.append("(origin_district_id = ANY(%s) OR destination_district_id = ANY(%s))")
        params.extend([d_ids, d_ids])
    if start_ts is not None and end_ts is not None:
        clauses.append("departed_at >= %s AND departed_at <= %s")
        params.extend([start_ts, end_ts])
    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    return query_df(
        f"""
        SELECT
            COUNT(*)::integer AS total_trips,
            ROUND(COALESCE(SUM(distance_km), 0)::numeric, 1) AS total_distance_km,
            ROUND(COALESCE(SUM(co2_saved_kg), 0)::numeric, 2) AS total_co2_saved_kg,
            ROUND(
                (COALESCE(SUM(co2_saved_kg), 0) * 1000.0
                 / NULLIF(SUM(distance_km), 0))::numeric,
                1
            ) AS weighted_co2_saved_g_km,
            COALESCE(SUM(total_passengers), 0)::bigint AS total_passengers
        FROM smartcity.v_vehicle_trip_enriched
        {where_sql}
        """,
        tuple(params),
    )


def get_q5_top_trips(
    limit: int = 50,
    order_by: str = "total",
    district_ids: tuple[int, ...] | None = None,
    start_ts: datetime | None = None,
    end_ts: datetime | None = None,
) -> pd.DataFrame:
    order_clause = (
        "co2_saved_g_per_km DESC, co2_saved_kg DESC"
        if order_by == "efficiency"
        else "co2_saved_kg DESC, departed_at DESC"
    )
    clauses: list[str] = []
    params: list[Any] = []
    if district_ids:
        d_ids = _district_filter_list(district_ids)
        clauses.append("(origin_district_id = ANY(%s) OR destination_district_id = ANY(%s))")
        params.extend([d_ids, d_ids])
    if start_ts is not None and end_ts is not None:
        clauses.append("departed_at >= %s AND departed_at <= %s")
        params.extend([start_ts, end_ts])
    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    params.append(int(limit))
    return query_df(
        f"""
        SELECT
            license_plate,
            vehicle_type_label,
            energy_type_label,
            is_renewable,
            corridor_code,
            corridor_label,
            origin_district_name,
            destination_district_name,
            departed_at,
            arrived_at,
            duration_seconds,
            distance_km,
            energy_consumed_kwh,
            total_passengers,
            vehicle_g_co2_per_km,
            baseline_g_co2_per_km,
            co2_saved_kg,
            co2_saved_g_per_km,
            co2_saved_per_passenger_kg
        FROM smartcity.v_vehicle_trip_enriched
        {where_sql}
        ORDER BY {order_clause}
        LIMIT %s
        """,
        tuple(params),
    )


def get_q5_corridors_with_coords(
    district_ids: tuple[int, ...] | None = None,
) -> pd.DataFrame:
    if district_ids:
        d_ids = _district_filter_list(district_ids)
        return query_df(
            """
            SELECT
                c.*,
                orig.latitude AS orig_lat,
                orig.longitude AS orig_lon,
                dest.latitude AS dest_lat,
                dest.longitude AS dest_lon
            FROM smartcity.v_q5_top_co2_corridors c
            JOIN smartcity.urban_station orig ON orig.station_id = c.origin_station_id
            JOIN smartcity.urban_station dest ON dest.station_id = c.destination_station_id
            WHERE c.origin_district_id = ANY(%s) OR c.destination_district_id = ANY(%s)
            ORDER BY c.corridor_rank, c.corridor_code
            """,
            (d_ids, d_ids),
        )
    return query_df(
        """
        SELECT
            c.*,
            orig.latitude AS orig_lat,
            orig.longitude AS orig_lon,
            dest.latitude AS dest_lat,
            dest.longitude AS dest_lon
        FROM smartcity.v_q5_top_co2_corridors c
        JOIN smartcity.urban_station orig ON orig.station_id = c.origin_station_id
        JOIN smartcity.urban_station dest ON dest.station_id = c.destination_station_id
        ORDER BY c.corridor_rank, c.corridor_code
        """
    )


def get_fleet_daily_co2_trend(
    ref_ts: datetime, hours: int, district_ids: tuple[int, ...]
) -> pd.DataFrame:
    return query_df(
        """
        SELECT
            DATE_TRUNC('day', departed_at AT TIME ZONE 'Africa/Tunis')::date AS trip_date,
            COUNT(*)::integer AS trip_count,
            ROUND(SUM(distance_km)::numeric, 2) AS total_distance_km,
            SUM(total_passengers)::integer AS total_passengers,
            ROUND(SUM(co2_saved_kg)::numeric, 2) AS co2_saved_kg
        FROM smartcity.v_vehicle_trip_enriched
        WHERE (origin_district_id = ANY(%s) OR destination_district_id = ANY(%s))
          AND departed_at > (%s - make_interval(hours => GREATEST(%s, 24)))
          AND departed_at <= %s
        GROUP BY DATE_TRUNC('day', departed_at AT TIME ZONE 'Africa/Tunis')::date
        ORDER BY trip_date
        """,
        (
            _district_filter_list(district_ids),
            _district_filter_list(district_ids),
            ref_ts,
            int(hours),
            ref_ts,
        ),
    )


def get_emission_factors() -> pd.DataFrame:
    return query_df(
        """
        SELECT
            et.code AS energy_code,
            et.label AS energy_label,
            et.is_renewable,
            ef.valid_year,
            ef.g_co2_per_km,
            ef.source
        FROM smartcity.emission_factor ef
        JOIN smartcity.energy_type et ON et.energy_type_id = ef.energy_type_id
        ORDER BY ef.valid_year DESC, ef.g_co2_per_km
        """
    )


def get_i5_corridor_prioritization(
    district_names: tuple[str, ...] | None = None,
) -> pd.DataFrame:
    if district_names:
        names = list(district_names)
        return query_df(
            """
            SELECT *
            FROM smartcity.v_i5_corridor_prioritization
            WHERE origin_district_name = ANY(%s) OR destination_district_name = ANY(%s)
            ORDER BY priority_rank, corridor_code
            """,
            (names, names),
        )
    return query_df(
        "SELECT * FROM smartcity.v_i5_corridor_prioritization ORDER BY priority_rank, corridor_code"
    )


# ---------------------------------------------------------------------------
# I1 + I4 + I6: Cross-Domain Sustainability, Lag & Anomalies
# ---------------------------------------------------------------------------


def get_i1_traffic_pollution_lag(district_ids: tuple[int, ...]) -> pd.DataFrame:
    return query_df(
        """
        SELECT *
        FROM smartcity.v_i1_traffic_pollution_lag
        WHERE district_id = ANY(%s)
        ORDER BY district_name, lag_hours
        """,
        (_district_filter_list(district_ids),),
    )


def get_i4_sensor_anomalies(
    district_ids: tuple[int, ...],
    anomaly_types: tuple[str, ...] | None = None,
    limit: int = 400,
) -> pd.DataFrame:
    d_ids = _district_filter_list(district_ids)
    if anomaly_types:
        return query_df(
            """
            SELECT
                bucket,
                sensor_id::text AS sensor_id,
                sensor_type_code,
                metric_code,
                unit,
                district_id,
                district_name,
                value,
                rolling_mean,
                rolling_stddev,
                z_score,
                rolling_samples,
                anomaly_type
            FROM smartcity.v_i4_sensor_anomalies
            WHERE district_id = ANY(%s)
              AND anomaly_type = ANY(%s)
            ORDER BY bucket DESC, ABS(COALESCE(z_score, 0)) DESC
            LIMIT %s
            """,
            (d_ids, list(anomaly_types), int(limit)),
        )
    return query_df(
        """
        SELECT
            bucket,
            sensor_id::text AS sensor_id,
            sensor_type_code,
            metric_code,
            unit,
            district_id,
            district_name,
            value,
            rolling_mean,
            rolling_stddev,
            z_score,
            rolling_samples,
            anomaly_type
        FROM smartcity.v_i4_sensor_anomalies
        WHERE district_id = ANY(%s)
        ORDER BY bucket DESC, ABS(COALESCE(z_score, 0)) DESC
        LIMIT %s
        """,
        (d_ids, int(limit)),
    )


def get_i4_anomaly_counts(district_ids: tuple[int, ...]) -> pd.DataFrame:
    return query_df(
        """
        SELECT
            anomaly_type,
            district_name,
            COUNT(*)::integer AS anomaly_count,
            COUNT(DISTINCT sensor_id)::integer AS distinct_sensors
        FROM smartcity.v_i4_sensor_anomalies
        WHERE district_id = ANY(%s)
        GROUP BY anomaly_type, district_name
        ORDER BY anomaly_count DESC
        """,
        (_district_filter_list(district_ids),),
    )


def get_i6_sustainability_index(district_ids: tuple[int, ...]) -> pd.DataFrame:
    return query_df(
        """
        SELECT *
        FROM smartcity.v_i6_district_sustainability_index
        WHERE district_id = ANY(%s)
        ORDER BY sustainability_rank, district_name
        """,
        (_district_filter_list(district_ids),),
    )
