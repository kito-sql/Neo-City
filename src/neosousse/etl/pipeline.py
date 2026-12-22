"""Idempotent Bronze -> Silver -> Gold ETL pipeline for Neo-Sousse 2030.

Supports Tier 1 mixed provenance via 5 distinct `ops.etl_run` pipelines:
1. `osm_territory_stations` (`real_open_data`): OSM Nominatim boundaries & stations.
2. `cited_emission_factors` (`real_open_data`): energy types + Ember/ADEME factors.
3. `neosousse_synthetic_private` (`synthetic_private`): non-public/PII domains,
   autonomous fleet, synthetic traffic/energy/waste telemetry, and dirty-row quarantine.
4. `open_meteo_cams_air_quality` (`modeled_cams`): unmodified Copernicus CAMS hourly
   pollutants mapped 1:1 to one primary air-quality sensor per district.
5. `open_meteo_solar_lighting_proxy` (`hybrid_proxy`): Open-Meteo solar/weather
   lighting proxy mapped 1:1 to one primary lighting sensor per district.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import psycopg
from psycopg.types.json import Jsonb

from neosousse.config import DATA_DIR, RAW_DATA_DIR
from neosousse.db import get_connection
from neosousse.etl.validators import (
    RejectRecord,
    parse_bool,
    parse_date,
    parse_float,
    parse_int,
    parse_timestamp,
    parse_uuid,
    validate_citizen_row,
    validate_intervention_row,
    validate_participation_row,
    validate_sensor_reading_row,
    validate_vehicle_position_row,
    validate_vehicle_trip_row,
)

logger = logging.getLogger(__name__)

PIPELINE_NAME = "neosousse_bronze_to_gold"
REAL_RAW_DIR = DATA_DIR / "raw" / "real"


@dataclass(slots=True)
class EtlRunResult:
    """Summary counters and provenance returned after an ETL execution."""

    etl_run_id: int
    pipeline_name: str
    source_kind: str
    status: str
    source_checksum: str
    rows_read: int = 0
    rows_loaded: int = 0
    rows_rejected: int = 0
    rows_duplicated: int = 0
    table_loaded: dict[str, int] = field(default_factory=dict)

    @property
    def reconciled(self) -> bool:
        """True when rows_read == rows_loaded + rows_rejected + rows_duplicated."""
        return self.rows_read == self.rows_loaded + self.rows_rejected + self.rows_duplicated


def compute_files_checksum(paths: list[Path]) -> str:
    """Compute a deterministic SHA-256 checksum over an ordered list of files."""
    digest = hashlib.sha256()
    for path in sorted(p for p in paths if p.exists() and p.is_file()):
        digest.update(path.name.encode("utf-8"))
        with path.open("rb") as fh:
            for chunk in iter(lambda: fh.read(65536), b""):
                digest.update(chunk)
    return digest.hexdigest()


def compute_source_checksum(raw_dir: Path) -> str:
    """Compute a deterministic SHA-256 checksum over all Bronze CSV/JSONL files."""
    files = sorted(
        p for p in raw_dir.iterdir() if p.is_file() and p.suffix.lower() in {".csv", ".jsonl"}
    )
    return compute_files_checksum(files)


def _read_csv(path: Path) -> list[tuple[int, dict[str, str]]]:
    with path.open("r", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        return [(idx, dict(row)) for idx, row in enumerate(reader, start=2)]


def _flush_rejects(
    conn: psycopg.Connection[Any], etl_run_id: int, rejects: list[RejectRecord]
) -> None:
    if not rejects:
        return
    with conn.cursor() as cur:
        cur.executemany(
            """
            INSERT INTO ops.etl_reject (
                etl_run_id, source_file, line_number, rule_code, error_detail, raw_payload
            ) VALUES (%s, %s, %s, %s, %s, %s)
            """,
            [
                (
                    etl_run_id,
                    r.source_file,
                    r.line_number,
                    r.rule_code,
                    r.error_detail,
                    Jsonb(r.raw_payload),
                )
                for r in rejects
            ],
        )


def _fetch_map(conn: psycopg.Connection[Any], sql: str) -> dict[Any, Any]:
    with conn.cursor() as cur:
        cur.execute(sql)
        return {row[0]: row[1] for row in cur.fetchall()}


def _start_etl_run(
    role: str,
    *,
    pipeline_name: str,
    source_kind: str,
    source_checksum: str,
    source_url: str | None = None,
    source_note: str | None = None,
) -> int:
    with get_connection(role, autocommit=True) as meta_conn:
        with meta_conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO ops.etl_run (
                    pipeline_name, started_at, status, source_checksum,
                    source_kind, source_url, source_note
                ) VALUES (%s, %s, 'running', %s, %s, %s, %s)
                RETURNING etl_run_id
                """,
                (
                    pipeline_name,
                    datetime.now(UTC),
                    source_checksum,
                    source_kind,
                    source_url,
                    source_note,
                ),
            )
            return int(cur.fetchone()[0])


def _finish_etl_run(
    conn: psycopg.Connection[Any],
    result: EtlRunResult,
    rejects: list[RejectRecord],
) -> None:
    _flush_rejects(conn, result.etl_run_id, rejects)
    final_status = "succeeded" if result.rows_rejected == 0 else "partial"
    result.status = final_status
    assert result.reconciled, (
        f"Reconciliation broken for {result.pipeline_name}: "
        f"{result.rows_read} != "
        f"{result.rows_loaded}+{result.rows_rejected}+{result.rows_duplicated}"
    )
    with conn.cursor() as cur:
        cur.execute(
            """
            UPDATE ops.etl_run
               SET finished_at     = %s,
                   status          = %s,
                   rows_read       = %s,
                   rows_loaded     = %s,
                   rows_rejected   = %s,
                   rows_duplicated = %s
             WHERE etl_run_id = %s
            """,
            (
                datetime.now(UTC),
                final_status,
                result.rows_read,
                result.rows_loaded,
                result.rows_rejected,
                result.rows_duplicated,
                result.etl_run_id,
            ),
        )


def _fail_etl_run(role: str, etl_run_id: int, exc: Exception) -> None:
    with get_connection(role, autocommit=True) as meta_conn:
        with meta_conn.cursor() as cur:
            cur.execute(
                """
                UPDATE ops.etl_run
                   SET finished_at   = %s,
                       status        = 'failed',
                       error_message = %s
                 WHERE etl_run_id = %s
                """,
                (datetime.now(UTC), str(exc)[:2000], etl_run_id),
            )


def _bulk_copy_dedup_readings(
    conn: psycopg.Connection[Any],
    etl_run_id: int,
    rows: list[tuple[Any, ...]],
) -> tuple[int, int]:
    """Load validated sensor readings idempotently via temp staging + COPY."""
    if not rows:
        return 0, 0
    with conn.cursor() as cur:
        cur.execute("DROP TABLE IF EXISTS pg_temp.stg_sensor_reading")
        cur.execute(
            """
            CREATE TEMP TABLE stg_sensor_reading (
                ts              TIMESTAMPTZ      NOT NULL,
                sensor_id       UUID             NOT NULL,
                metric_type_id  SMALLINT         NOT NULL,
                value           DOUBLE PRECISION NOT NULL,
                data_quality    VARCHAR(20)      NOT NULL
            ) ON COMMIT DROP
            """
        )
        with cur.copy(
            "COPY stg_sensor_reading "
            "(ts, sensor_id, metric_type_id, value, data_quality) FROM STDIN"
        ) as cp:
            for r in rows:
                cp.write_row(r)
        cur.execute(
            """
            INSERT INTO smartcity.sensor_reading (
                ts, sensor_id, metric_type_id, value, data_quality, etl_run_id
            )
            SELECT ts, sensor_id, metric_type_id, value, data_quality, %s
              FROM stg_sensor_reading
            ON CONFLICT (sensor_id, metric_type_id, ts) DO NOTHING
            """,
            (etl_run_id,),
        )
        loaded = max(0, cur.rowcount)
    return loaded, len(rows) - loaded


def _bulk_copy_dedup_positions(
    conn: psycopg.Connection[Any],
    rows: list[tuple[Any, ...]],
) -> tuple[int, int]:
    """Load validated vehicle GPS pings idempotently via temp staging + COPY."""
    if not rows:
        return 0, 0
    with conn.cursor() as cur:
        cur.execute("DROP TABLE IF EXISTS pg_temp.stg_vehicle_position")
        cur.execute(
            """
            CREATE TEMP TABLE stg_vehicle_position (
                ts                TIMESTAMPTZ      NOT NULL,
                vehicle_id        UUID             NOT NULL,
                latitude          DOUBLE PRECISION NOT NULL,
                longitude         DOUBLE PRECISION NOT NULL,
                speed_kmh         NUMERIC(6, 2)    NOT NULL,
                heading_deg       NUMERIC(5, 2),
                energy_level_pct  NUMERIC(5, 2)    NOT NULL,
                passenger_count   SMALLINT         NOT NULL
            ) ON COMMIT DROP
            """
        )
        with cur.copy(
            """
            COPY stg_vehicle_position (
                ts, vehicle_id, latitude, longitude, speed_kmh,
                heading_deg, energy_level_pct, passenger_count
            ) FROM STDIN
            """
        ) as cp:
            for r in rows:
                cp.write_row(r)
        cur.execute(
            """
            INSERT INTO smartcity.vehicle_position (
                ts, vehicle_id, latitude, longitude, speed_kmh,
                heading_deg, energy_level_pct, passenger_count
            )
            SELECT ts, vehicle_id, latitude, longitude, speed_kmh,
                   heading_deg, energy_level_pct, passenger_count
              FROM stg_vehicle_position
            ON CONFLICT (vehicle_id, ts) DO NOTHING
            """
        )
        loaded = max(0, cur.rowcount)
    return loaded, len(rows) - loaded


def _insert_counted(
    conn: psycopg.Connection[Any],
    sql: str,
    rows: list[tuple[Any, ...]],
) -> tuple[int, int]:
    """Execute ON CONFLICT DO NOTHING inserts and return `(loaded, duplicated)`."""
    if not rows:
        return 0, 0
    loaded = 0
    with conn.cursor() as cur:
        for r in rows:
            cur.execute(sql, r)
            if cur.rowcount > 0:
                loaded += cur.rowcount
    return loaded, len(rows) - loaded


def _record_result(
    result: EtlRunResult, table: str, read_n: int, loaded: int, rej: int, dup: int
) -> None:
    assert read_n == loaded + rej + dup, (
        f"Reconciliation mismatch in {table}: read={read_n} != {loaded}+{rej}+{dup}"
    )
    result.rows_read += read_n
    result.rows_loaded += loaded
    result.rows_rejected += rej
    result.rows_duplicated += dup
    result.table_loaded[table] = loaded


def _load_districts_and_stations(
    conn: psycopg.Connection[Any],
    districts_csv: Path,
    stations_csv: Path,
    result: EtlRunResult,
) -> tuple[dict[str, int], dict[str, int]]:
    rows = _read_csv(districts_csv)
    params = [
        (
            r["code"].strip(),
            r["name"].strip(),
            bool(parse_bool(r["is_metro_extension"])),
            parse_float(r["area_km2"]),
            parse_int(r["estimated_population"]),
            parse_float(r["center_lat"]),
            parse_float(r["center_lon"]),
            Jsonb(json.loads(r["boundary_geojson"])) if r["boundary_geojson"].strip() else None,
        )
        for _, r in rows
    ]
    ld, dp = _insert_counted(
        conn,
        """
        INSERT INTO smartcity.district (
            code, name, is_metro_extension, area_km2,
            estimated_population, center_lat, center_lon, boundary_geojson
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (code) DO NOTHING
        """,
        params,
    )
    _record_result(result, "district", len(rows), ld, 0, dp)
    district_id_by_code = _fetch_map(conn, "SELECT code, district_id FROM smartcity.district")

    rows = _read_csv(stations_csv)
    params = [
        (
            r["code"].strip(),
            r["name"].strip(),
            district_id_by_code[r["district_code"].strip()],
            parse_float(r["latitude"]),
            parse_float(r["longitude"]),
        )
        for _, r in rows
    ]
    ld, dp = _insert_counted(
        conn,
        """
        INSERT INTO smartcity.urban_station (code, name, district_id, latitude, longitude)
        VALUES (%s, %s, %s, %s, %s)
        ON CONFLICT (code) DO NOTHING
        """,
        params,
    )
    _record_result(result, "urban_station", len(rows), ld, 0, dp)
    station_id_by_code = _fetch_map(conn, "SELECT code, station_id FROM smartcity.urban_station")
    return district_id_by_code, station_id_by_code


def _load_energy_and_factors(
    conn: psycopg.Connection[Any],
    energy_csv: Path,
    factors_csv: Path,
    result: EtlRunResult,
) -> tuple[dict[str, int], dict[tuple[int, int], int]]:
    rows = _read_csv(energy_csv)
    params = [
        (r["code"].strip(), r["label"].strip(), bool(parse_bool(r["is_renewable"])))
        for _, r in rows
    ]
    ld, dp = _insert_counted(
        conn,
        """
        INSERT INTO smartcity.energy_type (code, label, is_renewable)
        VALUES (%s, %s, %s)
        ON CONFLICT (code) DO NOTHING
        """,
        params,
    )
    _record_result(result, "energy_type", len(rows), ld, 0, dp)
    energy_id_by_code = _fetch_map(conn, "SELECT code, energy_type_id FROM smartcity.energy_type")

    rows = _read_csv(factors_csv)
    params = [
        (
            energy_id_by_code[r["energy_type_code"].strip()],
            parse_int(r["valid_year"]),
            parse_float(r["g_co2_per_km"]),
            r["source"].strip(),
        )
        for _, r in rows
    ]
    ld, dp = _insert_counted(
        conn,
        """
        INSERT INTO smartcity.emission_factor (energy_type_id, valid_year, g_co2_per_km, source)
        VALUES (%s, %s, %s, %s)
        ON CONFLICT (energy_type_id, valid_year) DO NOTHING
        """,
        params,
    )
    _record_result(result, "emission_factor", len(rows), ld, 0, dp)
    with conn.cursor() as cur:
        cur.execute("SELECT energy_type_id, valid_year, factor_id FROM smartcity.emission_factor")
        factor_id_by_key = {(int(a), int(b)): int(c) for a, b, c in cur.fetchall()}
    return energy_id_by_code, factor_id_by_key


def _primary_sensor_by_district(
    conn: psycopg.Connection[Any], sensor_type_code: str
) -> dict[str, str]:
    """Deterministically pick 1 primary sensor per district for model/proxy feeds."""
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT DISTINCT ON (d.code) d.code, s.sensor_id::text
            FROM smartcity.sensor s
            JOIN smartcity.sensor_type st ON st.sensor_type_id = s.sensor_type_id
            JOIN smartcity.district d     ON d.district_id = s.district_id
            WHERE st.code = %s
              AND s.retired_at IS NULL
            ORDER BY d.code, s.sensor_id
            """,
            (sensor_type_code,),
        )
        return {code: sid for code, sid in cur.fetchall()}


def _load_district_reading_jsonl(
    conn: psycopg.Connection[Any],
    *,
    etl_run_id: int,
    jsonl_path: Path,
    sensor_type_code: str,
    result: EtlRunResult,
    rejects: list[RejectRecord],
) -> None:
    sensor_by_district = _primary_sensor_by_district(conn, sensor_type_code)
    sensor_type_by_id = {
        str(k): int(v)
        for k, v in _fetch_map(
            conn, "SELECT sensor_id, sensor_type_id FROM smartcity.sensor"
        ).items()
    }
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT code, metric_type_id, sensor_type_id, min_valid_value, max_valid_value
              FROM smartcity.metric_type
            """
        )
        metric_info_by_code = {
            c: (int(mid), int(stid), float(mn), float(mx))
            for c, mid, stid, mn, mx in cur.fetchall()
        }

    max_allowed_ts = datetime.now(UTC) + timedelta(hours=2)
    read_n = 0
    rej_n = 0
    dup_n = 0
    valid_rows: list[tuple[Any, ...]] = []
    seen_keys: set[tuple[str, int, datetime]] = set()
    with jsonl_path.open("r", encoding="utf-8") as fh:
        for ln, line in enumerate(fh, start=1):
            text = line.strip()
            if not text:
                continue
            read_n += 1
            raw_obj = json.loads(text)
            d_code = str(raw_obj.get("district_code") or "").strip()
            if d_code not in sensor_by_district:
                rejects.append(
                    RejectRecord(
                        jsonl_path.name,
                        ln,
                        "UNKNOWN_FK",
                        f"No primary {sensor_type_code} sensor for district {d_code}",
                        raw_obj,
                    )
                )
                rej_n += 1
                continue
            mapped = {
                "ts": raw_obj["ts"],
                "sensor_id": sensor_by_district[d_code],
                "metric_code": raw_obj["metric_code"],
                "value": raw_obj["value"],
                "data_quality": raw_obj.get("data_quality", "valid"),
            }
            tup, err = validate_sensor_reading_row(
                mapped,
                source_file=jsonl_path.name,
                line_number=ln,
                sensor_type_by_id=sensor_type_by_id,
                metric_info_by_code=metric_info_by_code,
                max_allowed_ts=max_allowed_ts,
            )
            if err is not None:
                rejects.append(err)
                rej_n += 1
                continue
            assert tup is not None
            pk = (tup[1], tup[2], tup[0])
            if pk in seen_keys:
                dup_n += 1
                continue
            seen_keys.add(pk)
            valid_rows.append(tup)

    ld, db_dup = _bulk_copy_dedup_readings(conn, etl_run_id, valid_rows)
    _record_result(result, f"sensor_reading[{sensor_type_code}]", read_n, ld, rej_n, dup_n + db_dup)


def _load_synthetic_core(
    conn: psycopg.Connection[Any],
    raw_dir: Path,
    etl_run_id: int,
    result: EtlRunResult,
    rejects: list[RejectRecord],
    *,
    district_id_by_code: dict[str, int],
    station_id_by_code: dict[str, int],
    energy_id_by_code: dict[str, int],
    factor_id_by_key: dict[tuple[int, int], int],
) -> None:
    max_allowed_ts = datetime.now(UTC) + timedelta(hours=2)

    # Sensor metadata + status history (same tx for DEFERRABLE trigger)
    rows = _read_csv(raw_dir / "sensor_types.csv")
    params = [
        (r["code"].strip(), r["label"].strip(), r["description"].strip() or None) for _, r in rows
    ]
    ld, dp = _insert_counted(
        conn,
        """
        INSERT INTO smartcity.sensor_type (code, label, description)
        VALUES (%s, %s, %s)
        ON CONFLICT (code) DO NOTHING
        """,
        params,
    )
    _record_result(result, "sensor_type", len(rows), ld, 0, dp)
    st_id_by_code = _fetch_map(conn, "SELECT code, sensor_type_id FROM smartcity.sensor_type")

    rows = _read_csv(raw_dir / "metric_types.csv")
    params = [
        (
            st_id_by_code[r["sensor_type_code"].strip()],
            r["code"].strip(),
            r["label"].strip(),
            r["unit"].strip(),
            parse_float(r["min_valid_value"]),
            parse_float(r["max_valid_value"]),
            parse_float(r["warn_threshold"]),
            parse_float(r["crit_threshold"]),
        )
        for _, r in rows
    ]
    ld, dp = _insert_counted(
        conn,
        """
        INSERT INTO smartcity.metric_type (
            sensor_type_id, code, label, unit,
            min_valid_value, max_valid_value, warn_threshold, crit_threshold
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (code) DO NOTHING
        """,
        params,
    )
    _record_result(result, "metric_type", len(rows), ld, 0, dp)

    rows = _read_csv(raw_dir / "owners.csv")
    params = [
        (
            r["owner_type"].strip(),
            r["name"].strip(),
            r["address"].strip() or None,
            r["phone"].strip() or None,
            r["email"].strip() or None,
        )
        for _, r in rows
    ]
    ld, dp = _insert_counted(
        conn,
        """
        INSERT INTO smartcity.owner (owner_type, name, address, phone, email)
        VALUES (%s, %s, %s, %s, %s)
        ON CONFLICT (email) DO NOTHING
        """,
        params,
    )
    _record_result(result, "owner", len(rows), ld, 0, dp)
    owner_id_by_email = {
        k: str(v)
        for k, v in _fetch_map(conn, "SELECT email, owner_id FROM smartcity.owner").items()
    }

    rows = _read_csv(raw_dir / "sensors.csv")
    params = [
        (
            parse_uuid(r["sensor_id"]),
            st_id_by_code[r["sensor_type_code"].strip()],
            owner_id_by_email[r["owner_email"].strip()],
            district_id_by_code[r["district_code"].strip()],
            parse_float(r["latitude"]),
            parse_float(r["longitude"]),
            parse_timestamp(r["installed_at"]),
            parse_timestamp(r["retired_at"]) if r["retired_at"].strip() else None,
        )
        for _, r in rows
    ]
    ld, dp = _insert_counted(
        conn,
        """
        INSERT INTO smartcity.sensor (
            sensor_id, sensor_type_id, owner_id, district_id,
            latitude, longitude, installed_at, retired_at
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (sensor_id) DO NOTHING
        """,
        params,
    )
    _record_result(result, "sensor", len(rows), ld, 0, dp)

    rows = _read_csv(raw_dir / "sensor_status_history.csv")
    params = [
        (
            parse_uuid(r["sensor_id"]),
            r["status"].strip(),
            parse_timestamp(r["started_at"]),
            parse_timestamp(r["ended_at"]) if r["ended_at"].strip() else None,
            r["reason"].strip() or None,
        )
        for _, r in rows
    ]
    ld, dp = _insert_counted(
        conn,
        """
        INSERT INTO smartcity.sensor_status_history (
            sensor_id, status, started_at, ended_at, reason
        )
        SELECT %s::uuid, %s, %s, %s, %s
         WHERE NOT EXISTS (
             SELECT 1
               FROM smartcity.sensor_status_history h
              WHERE h.sensor_id = %s::uuid
                AND h.started_at = %s
         )
        """,
        [(p[0], p[1], p[2], p[3], p[4], p[0], p[2]) for p in params],
    )
    _record_result(result, "sensor_status_history", len(rows), ld, 0, dp)
    conn.commit()

    # Maintenance, certifications & AI models
    rows = _read_csv(raw_dir / "specialties.csv")
    params = [(r["code"].strip(), r["label"].strip()) for _, r in rows]
    ld, dp = _insert_counted(
        conn,
        (
            "INSERT INTO smartcity.specialty (code, label) "
            "VALUES (%s, %s) ON CONFLICT (code) DO NOTHING"
        ),
        params,
    )
    _record_result(result, "specialty", len(rows), ld, 0, dp)
    spec_id_by_code = _fetch_map(conn, "SELECT code, specialty_id FROM smartcity.specialty")

    rows = _read_csv(raw_dir / "certification_bodies.csv")
    params = [
        (r["name"].strip(), spec_id_by_code[r["specialty_code"].strip()], r["country"].strip())
        for _, r in rows
    ]
    ld, dp = _insert_counted(
        conn,
        """
        INSERT INTO smartcity.certification_body (name, specialty_id, country)
        VALUES (%s, %s, %s)
        ON CONFLICT (name) DO NOTHING
        """,
        params,
    )
    _record_result(result, "certification_body", len(rows), ld, 0, dp)
    body_id_by_name = _fetch_map(conn, "SELECT name, body_id FROM smartcity.certification_body")

    rows = _read_csv(raw_dir / "technicians.csv")
    params = [
        (
            r["badge_number"].strip(),
            r["last_name"].strip(),
            r["first_name"].strip(),
            r["email"].strip(),
            r["phone"].strip() or None,
            bool(parse_bool(r["is_active"])),
        )
        for _, r in rows
    ]
    ld, dp = _insert_counted(
        conn,
        """
        INSERT INTO smartcity.technician (
            badge_number, last_name, first_name, email, phone, is_active
        ) VALUES (%s, %s, %s, %s, %s, %s)
        ON CONFLICT (badge_number) DO NOTHING
        """,
        params,
    )
    _record_result(result, "technician", len(rows), ld, 0, dp)
    tech_id_by_badge = {
        k: str(v)
        for k, v in _fetch_map(
            conn, "SELECT badge_number, technician_id FROM smartcity.technician"
        ).items()
    }

    rows = _read_csv(raw_dir / "technician_certifications.csv")
    params = [
        (
            tech_id_by_badge[r["badge_number"].strip()],
            body_id_by_name[r["body_name"].strip()],
            r["certificate_number"].strip(),
            parse_date(r["issued_at"]),
            parse_date(r["expires_at"]),
        )
        for _, r in rows
    ]
    ld, dp = _insert_counted(
        conn,
        """
        INSERT INTO smartcity.technician_certification (
            technician_id, body_id, certificate_number, issued_at, expires_at
        ) VALUES (%s, %s, %s, %s, %s)
        ON CONFLICT (certificate_number) DO NOTHING
        """,
        params,
    )
    _record_result(result, "technician_certification", len(rows), ld, 0, dp)

    rows = _read_csv(raw_dir / "maintenance_cost_ref.csv")
    params = [
        (
            st_id_by_code[r["sensor_type_code"].strip()],
            parse_int(r["valid_year"]),
            parse_float(r["avg_curative_cost_tnd"]),
            parse_float(r["failure_co2_emission_kg"]),
            r["source"].strip(),
        )
        for _, r in rows
    ]
    ld, dp = _insert_counted(
        conn,
        """
        INSERT INTO smartcity.maintenance_cost_ref (
            sensor_type_id, valid_year, avg_curative_cost_tnd,
            failure_co2_emission_kg, source
        ) VALUES (%s, %s, %s, %s, %s)
        ON CONFLICT (sensor_type_id, valid_year) DO NOTHING
        """,
        params,
    )
    _record_result(result, "maintenance_cost_ref", len(rows), ld, 0, dp)
    with conn.cursor() as cur:
        cur.execute(
            "SELECT sensor_type_id, valid_year, cost_ref_id FROM smartcity.maintenance_cost_ref"
        )
        cost_ref_by_key = {(int(a), int(b)): int(c) for a, b, c in cur.fetchall()}

    rows = _read_csv(raw_dir / "ai_models.csv")
    params = [
        (
            r["name"].strip(),
            r["version"].strip(),
            r["task_type"].strip(),
            parse_timestamp(r["deployed_at"]),
            bool(parse_bool(r["is_active"])),
        )
        for _, r in rows
    ]
    ld, dp = _insert_counted(
        conn,
        """
        INSERT INTO smartcity.ai_model (name, version, task_type, deployed_at, is_active)
        VALUES (%s, %s, %s, %s, %s)
        ON CONFLICT (name, version) DO NOTHING
        """,
        params,
    )
    _record_result(result, "ai_model", len(rows), ld, 0, dp)
    with conn.cursor() as cur:
        cur.execute("SELECT name, version, ai_model_id FROM smartcity.ai_model")
        ai_model_id_by_key = {(a, b): int(c) for a, b, c in cur.fetchall()}

    sensor_type_by_id = {
        str(k): int(v)
        for k, v in _fetch_map(
            conn, "SELECT sensor_id, sensor_type_id FROM smartcity.sensor"
        ).items()
    }

    int_rows = _read_csv(raw_dir / "interventions.csv")
    int_params: list[tuple[Any, ...]] = []
    seen_int_ids: set[str] = set()
    int_rej = 0
    int_dup = 0
    for ln, raw in int_rows:
        tup, err = validate_intervention_row(
            raw,
            source_file="interventions.csv",
            line_number=ln,
            sensor_type_by_id=sensor_type_by_id,
            sensor_type_id_by_code=st_id_by_code,
            cost_ref_by_key=cost_ref_by_key,
        )
        if err is not None:
            rejects.append(err)
            int_rej += 1
            continue
        assert tup is not None
        if tup[0] in seen_int_ids:
            int_dup += 1
            continue
        seen_int_ids.add(tup[0])
        int_params.append(tup)
    ld, db_dup = _insert_counted(
        conn,
        """
        INSERT INTO smartcity.intervention (
            intervention_id, sensor_id, cost_ref_id, nature, started_at,
            ended_at, cost_tnd, co2_impact_kg, status, description
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (intervention_id) DO NOTHING
        """,
        int_params,
    )
    _record_result(result, "intervention", len(int_rows), ld, int_rej, int_dup + db_dup)

    rows = _read_csv(raw_dir / "intervention_technicians.csv")
    it_params = [
        (
            parse_uuid(r["intervention_id"]),
            tech_id_by_badge[r["badge_number"].strip()],
            r["role"].strip(),
            parse_timestamp(r["assigned_at"]),
            r["comment"].strip() or None,
        )
        for _, r in rows
    ]
    ld, dp = _insert_counted(
        conn,
        """
        INSERT INTO smartcity.intervention_technician (
            intervention_id, technician_id, role, assigned_at, comment
        ) VALUES (%s, %s, %s, %s, %s)
        ON CONFLICT (intervention_id, technician_id) DO NOTHING
        """,
        it_params,
    )
    _record_result(result, "intervention_technician", len(rows), ld, 0, dp)
    conn.commit()

    ai_path = raw_dir / "ai_validations.jsonl"
    ai_read = 0
    ai_params: list[tuple[Any, ...]] = []
    with ai_path.open("r", encoding="utf-8") as fh:
        for line in fh:
            text = line.strip()
            if not text:
                continue
            ai_read += 1
            obj = json.loads(text)
            ai_params.append(
                (
                    parse_uuid(obj["ai_validation_id"]),
                    parse_uuid(obj["intervention_id"]),
                    ai_model_id_by_key[(obj["ai_model_name"], obj["ai_model_version"])],
                    parse_timestamp(obj["evaluated_at"]),
                    obj["verdict"],
                    parse_float(obj["confidence_score"]),
                    obj.get("explanation"),
                )
            )
    ld, dp = _insert_counted(
        conn,
        """
        INSERT INTO smartcity.ai_validation (
            ai_validation_id, intervention_id, ai_model_id,
            evaluated_at, verdict, confidence_score, explanation
        ) VALUES (%s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (ai_validation_id) DO NOTHING
        """,
        ai_params,
    )
    _record_result(result, "ai_validation", ai_read, ld, 0, dp)

    # Citizens, mobility & consultations (Option A: zero FK to sensor/vehicle_trip)
    cit_rows = _read_csv(raw_dir / "citizens.csv")
    cit_params: list[tuple[Any, ...]] = []
    seen_emails: set[str] = set()
    seen_cids: set[str] = set()
    cit_rej = 0
    cit_dup = 0
    for ln, raw in cit_rows:
        tup, err = validate_citizen_row(
            raw,
            source_file="citizens.csv",
            line_number=ln,
            district_id_by_code=district_id_by_code,
        )
        if err is not None:
            rejects.append(err)
            cit_rej += 1
            continue
        assert tup is not None
        cid, email = tup[0], tup[7]
        if cid in seen_cids or email in seen_emails:
            cit_dup += 1
            continue
        seen_cids.add(cid)
        seen_emails.add(email)
        cit_params.append(tup)
    ld, db_dup = _insert_counted(
        conn,
        """
        INSERT INTO smartcity.citizen (
            citizen_id, analytic_pseudonym, last_name, first_name, address,
            district_id, phone, email, data_consent, consented_at, registered_at
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (citizen_id) DO NOTHING
        """,
        cit_params,
    )
    _record_result(result, "citizen", len(cit_rows), ld, cit_rej, cit_dup + db_dup)
    known_citizen_ids = {
        str(k) for k in _fetch_map(conn, "SELECT citizen_id, 1 FROM smartcity.citizen")
    }

    rows = _read_csv(raw_dir / "mobility_types.csv")
    params = [
        (r["code"].strip(), r["label"].strip(), bool(parse_bool(r["is_low_carbon"])))
        for _, r in rows
    ]
    ld, dp = _insert_counted(
        conn,
        """
        INSERT INTO smartcity.mobility_type (code, label, is_low_carbon)
        VALUES (%s, %s, %s)
        ON CONFLICT (code) DO NOTHING
        """,
        params,
    )
    _record_result(result, "mobility_type", len(rows), ld, 0, dp)
    mob_id_by_code = _fetch_map(conn, "SELECT code, mobility_type_id FROM smartcity.mobility_type")

    rows = _read_csv(raw_dir / "citizen_mobility_preferences.csv")
    params = [
        (
            parse_uuid(r["citizen_id"]),
            mob_id_by_code[r["mobility_type_code"].strip()],
            parse_int(r["priority"]),
            parse_int(r["weekly_frequency"]),
        )
        for _, r in rows
    ]
    ld, dp = _insert_counted(
        conn,
        """
        INSERT INTO smartcity.citizen_mobility_preference (
            citizen_id, mobility_type_id, priority, weekly_frequency
        ) VALUES (%s, %s, %s, %s)
        ON CONFLICT (citizen_id, mobility_type_id) DO NOTHING
        """,
        params,
    )
    _record_result(result, "citizen_mobility_preference", len(rows), ld, 0, dp)

    rows = _read_csv(raw_dir / "consultations.csv")
    params = [
        (
            parse_uuid(r["consultation_id"]),
            r["title"].strip(),
            r["theme"].strip(),
            district_id_by_code[r["district_code"].strip()] if r["district_code"].strip() else None,
            parse_timestamp(r["opens_at"]),
            parse_timestamp(r["closes_at"]),
            parse_int(r["engagement_points"]),
            parse_float(r["estimated_co2_impact_kg"]),
        )
        for _, r in rows
    ]
    ld, dp = _insert_counted(
        conn,
        """
        INSERT INTO smartcity.consultation (
            consultation_id, title, theme, district_id, opens_at,
            closes_at, engagement_points, estimated_co2_impact_kg
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (consultation_id) DO NOTHING
        """,
        params,
    )
    _record_result(result, "consultation", len(rows), ld, 0, dp)
    with conn.cursor() as cur:
        cur.execute("SELECT consultation_id, opens_at, closes_at FROM smartcity.consultation")
        consultation_windows = {str(cid): (op, cl) for cid, op, cl in cur.fetchall()}

    part_rows = _read_csv(raw_dir / "consultation_participations.csv")
    part_params: list[tuple[Any, ...]] = []
    seen_part_pairs: set[tuple[str, str]] = set()
    part_rej = 0
    part_dup = 0
    for ln, raw in part_rows:
        tup, err = validate_participation_row(
            raw,
            source_file="consultation_participations.csv",
            line_number=ln,
            known_citizen_ids=known_citizen_ids,
            consultation_windows=consultation_windows,
        )
        if err is not None:
            rejects.append(err)
            part_rej += 1
            continue
        assert tup is not None
        pair = (tup[1], tup[2])
        if pair in seen_part_pairs:
            part_dup += 1
            continue
        seen_part_pairs.add(pair)
        part_params.append(tup)
    ld, db_dup = _insert_counted(
        conn,
        """
        INSERT INTO smartcity.consultation_participation (
            participation_id, citizen_id, consultation_id,
            participated_at, channel, summary_opinion
        ) VALUES (%s, %s, %s, %s, %s, %s)
        ON CONFLICT (participation_id) DO NOTHING
        """,
        part_params,
    )
    _record_result(
        result, "consultation_participation", len(part_rows), ld, part_rej, part_dup + db_dup
    )

    rows = _read_csv(raw_dir / "citizen_eco_actions.csv")
    params = [
        (
            parse_uuid(r["action_id"]),
            parse_uuid(r["citizen_id"]),
            r["action_type"].strip(),
            parse_timestamp(r["performed_at"]),
            parse_float(r["co2_saved_kg"]),
            parse_int(r["awarded_points"]),
            r["validation_source"].strip(),
        )
        for _, r in rows
    ]
    ld, dp = _insert_counted(
        conn,
        """
        INSERT INTO smartcity.citizen_eco_action (
            action_id, citizen_id, action_type, performed_at,
            co2_saved_kg, awarded_points, validation_source
        ) VALUES (%s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (action_id) DO NOTHING
        """,
        params,
    )
    _record_result(result, "citizen_eco_action", len(rows), ld, 0, dp)

    # Autonomous vehicles & trips
    rows = _read_csv(raw_dir / "vehicle_types.csv")
    params = [
        (r["code"].strip(), r["label"].strip(), parse_int(r["passenger_capacity"]))
        for _, r in rows
    ]
    ld, dp = _insert_counted(
        conn,
        """
        INSERT INTO smartcity.vehicle_type (code, label, passenger_capacity)
        VALUES (%s, %s, %s)
        ON CONFLICT (code) DO NOTHING
        """,
        params,
    )
    _record_result(result, "vehicle_type", len(rows), ld, 0, dp)
    vt_id_by_code = _fetch_map(conn, "SELECT code, vehicle_type_id FROM smartcity.vehicle_type")

    rows = _read_csv(raw_dir / "autonomous_vehicles.csv")
    params = [
        (
            r["license_plate"].strip(),
            vt_id_by_code[r["vehicle_type_code"].strip()],
            energy_id_by_code[r["energy_type_code"].strip()],
            r["status"].strip(),
            parse_date(r["commissioned_at"]),
            parse_float(r["range_km"]),
        )
        for _, r in rows
    ]
    ld, dp = _insert_counted(
        conn,
        """
        INSERT INTO smartcity.autonomous_vehicle (
            license_plate, vehicle_type_id, energy_type_id,
            status, commissioned_at, range_km
        ) VALUES (%s, %s, %s, %s, %s, %s)
        ON CONFLICT (license_plate) DO NOTHING
        """,
        params,
    )
    _record_result(result, "autonomous_vehicle", len(rows), ld, 0, dp)
    with conn.cursor() as cur:
        cur.execute(
            "SELECT license_plate, vehicle_id, energy_type_id FROM smartcity.autonomous_vehicle"
        )
        vehicle_info_by_plate = {pl: (str(vid), int(eid)) for pl, vid, eid in cur.fetchall()}
        vehicle_id_by_plate = {pl: v[0] for pl, v in vehicle_info_by_plate.items()}

    trip_rows = _read_csv(raw_dir / "vehicle_trips.csv")
    trip_params: list[tuple[Any, ...]] = []
    seen_trip_ids: set[str] = set()
    trip_rej = 0
    trip_dup = 0
    for ln, raw in trip_rows:
        tup, err = validate_vehicle_trip_row(
            raw,
            source_file="vehicle_trips.csv",
            line_number=ln,
            vehicle_info_by_plate=vehicle_info_by_plate,
            station_id_by_code=station_id_by_code,
            energy_id_by_code=energy_id_by_code,
            factor_id_by_key=factor_id_by_key,
        )
        if err is not None:
            rejects.append(err)
            trip_rej += 1
            continue
        assert tup is not None
        if tup[0] in seen_trip_ids:
            trip_dup += 1
            continue
        seen_trip_ids.add(tup[0])
        trip_params.append(tup)
    ld, db_dup = _insert_counted(
        conn,
        """
        INSERT INTO smartcity.vehicle_trip (
            trip_id, vehicle_id, origin_station_id, destination_station_id,
            departed_at, arrived_at, distance_km, energy_consumed_kwh,
            total_passengers, vehicle_factor_id, baseline_factor_id
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (trip_id) DO NOTHING
        """,
        trip_params,
    )
    _record_result(result, "vehicle_trip", len(trip_rows), ld, trip_rej, trip_dup + db_dup)
    conn.commit()

    # Synthetic sensor readings (traffic, energy, waste + dirty quarantine demo batch)
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT code, metric_type_id, sensor_type_id, min_valid_value, max_valid_value
              FROM smartcity.metric_type
            """
        )
        metric_info_by_code = {
            c: (int(mid), int(stid), float(mn), float(mx))
            for c, mid, stid, mn, mx in cur.fetchall()
        }

    sr_path = raw_dir / "sensor_reading.jsonl"
    sr_read = 0
    sr_rej = 0
    sr_dup = 0
    sr_valid: list[tuple[Any, ...]] = []
    seen_sr_keys: set[tuple[str, int, datetime]] = set()
    with sr_path.open("r", encoding="utf-8") as fh:
        for ln, line in enumerate(fh, start=1):
            text = line.strip()
            if not text:
                continue
            sr_read += 1
            try:
                raw_obj = json.loads(text)
                if not isinstance(raw_obj, dict):
                    raise ValueError("JSON root is not an object")
            except (json.JSONDecodeError, ValueError) as exc:
                rejects.append(
                    RejectRecord(
                        "sensor_reading.jsonl",
                        ln,
                        "MALFORMED_ROW",
                        f"JSON parse error: {exc}",
                        {"raw_line": text[:500]},
                    )
                )
                sr_rej += 1
                continue
            tup, err = validate_sensor_reading_row(
                raw_obj,
                source_file="sensor_reading.jsonl",
                line_number=ln,
                sensor_type_by_id=sensor_type_by_id,
                metric_info_by_code=metric_info_by_code,
                max_allowed_ts=max_allowed_ts,
            )
            if err is not None:
                rejects.append(err)
                sr_rej += 1
                continue
            assert tup is not None
            pk_key = (tup[1], tup[2], tup[0])
            if pk_key in seen_sr_keys:
                sr_dup += 1
                continue
            seen_sr_keys.add(pk_key)
            sr_valid.append(tup)
    ld, db_dup = _bulk_copy_dedup_readings(conn, etl_run_id, sr_valid)
    _record_result(result, "sensor_reading", sr_read, ld, sr_rej, sr_dup + db_dup)
    conn.commit()

    # Synthetic vehicle GPS pings
    vp_path = raw_dir / "vehicle_position.jsonl"
    vp_read = 0
    vp_rej = 0
    vp_dup = 0
    vp_valid: list[tuple[Any, ...]] = []
    seen_vp_keys: set[tuple[str, datetime]] = set()
    with vp_path.open("r", encoding="utf-8") as fh:
        for ln, line in enumerate(fh, start=1):
            text = line.strip()
            if not text:
                continue
            vp_read += 1
            try:
                raw_obj = json.loads(text)
                if not isinstance(raw_obj, dict):
                    raise ValueError("JSON root is not an object")
            except (json.JSONDecodeError, ValueError) as exc:
                rejects.append(
                    RejectRecord(
                        "vehicle_position.jsonl",
                        ln,
                        "MALFORMED_ROW",
                        f"JSON parse error: {exc}",
                        {"raw_line": text[:500]},
                    )
                )
                vp_rej += 1
                continue
            tup, err = validate_vehicle_position_row(
                raw_obj,
                source_file="vehicle_position.jsonl",
                line_number=ln,
                vehicle_id_by_plate=vehicle_id_by_plate,
                max_allowed_ts=max_allowed_ts,
            )
            if err is not None:
                rejects.append(err)
                vp_rej += 1
                continue
            assert tup is not None
            pk_key = (tup[1], tup[0])
            if pk_key in seen_vp_keys:
                vp_dup += 1
                continue
            seen_vp_keys.add(pk_key)
            vp_valid.append(tup)
    ld, db_dup = _bulk_copy_dedup_positions(conn, vp_valid)
    _record_result(result, "vehicle_position", vp_read, ld, vp_rej, vp_dup + db_dup)


def run_tier1_etl_pipeline(
    raw_dir: Path = RAW_DATA_DIR,
    real_dir: Path = REAL_RAW_DIR,
    *,
    role: str = "etl",
) -> list[EtlRunResult]:
    """Execute 5 provenance-tagged idempotent ETL sub-pipelines (Tier 1)."""
    osm_manifest = json.loads((real_dir / "osm_manifest.json").read_text(encoding="utf-8"))
    ef_manifest = json.loads(
        (real_dir / "reference_factors_manifest.json").read_text(encoding="utf-8")
    )
    om_manifest = json.loads((real_dir / "open_meteo_manifest.json").read_text(encoding="utf-8"))

    results: list[EtlRunResult] = []

    # 1) OSM Territory & Stations (real_open_data)
    d_csv = real_dir / "districts_osm.csv"
    s_csv = real_dir / "urban_stations_osm.csv"
    r1_id = _start_etl_run(
        role,
        pipeline_name="osm_territory_stations",
        source_kind="real_open_data",
        source_checksum=compute_files_checksum([d_csv, s_csv]),
        source_url=osm_manifest["primary_endpoint"],
        source_note=osm_manifest["note"],
    )
    r1 = EtlRunResult(r1_id, "osm_territory_stations", "real_open_data", "running", "")
    try:
        with get_connection(role, autocommit=False) as conn:
            district_map, station_map = _load_districts_and_stations(conn, d_csv, s_csv, r1)
            _finish_etl_run(conn, r1, [])
            conn.commit()
    except Exception as exc:
        _fail_etl_run(role, r1_id, exc)
        raise
    results.append(r1)

    # 2) Cited Emission Factors (real_open_data)
    e_csv = raw_dir / "energy_types.csv"
    f_csv = real_dir / "emission_factors_cited.csv"
    ef_urls = " | ".join(ef_manifest["source_urls"].values())
    r2_id = _start_etl_run(
        role,
        pipeline_name="cited_emission_factors",
        source_kind="real_open_data",
        source_checksum=compute_files_checksum([e_csv, f_csv]),
        source_url=ef_urls,
        source_note=ef_manifest["note"],
    )
    r2 = EtlRunResult(r2_id, "cited_emission_factors", "real_open_data", "running", "")
    try:
        with get_connection(role, autocommit=False) as conn:
            energy_map, factor_map = _load_energy_and_factors(conn, e_csv, f_csv, r2)
            _finish_etl_run(conn, r2, [])
            conn.commit()
    except Exception as exc:
        _fail_etl_run(role, r2_id, exc)
        raise
    results.append(r2)

    # 3) Synthetic / Private Operational Domains (synthetic_private)
    syn_files = [
        p
        for p in raw_dir.iterdir()
        if p.is_file()
        and p.suffix.lower() in {".csv", ".jsonl"}
        and p.name
        not in {"districts.csv", "urban_stations.csv", "energy_types.csv", "emission_factors.csv"}
    ]
    r3_chk = compute_files_checksum(syn_files)
    r3_id = _start_etl_run(
        role,
        pipeline_name="neosousse_synthetic_private",
        source_kind="synthetic_private",
        source_checksum=r3_chk,
        source_url=None,
        source_note=(
            "Synthetic non-public/PII domains (citizens, technicians, maintenance, "
            "autonomous fleet, traffic/energy/waste IoT) plus ~2% dirty quarantine demo rows."
        ),
    )
    r3 = EtlRunResult(r3_id, "neosousse_synthetic_private", "synthetic_private", "running", r3_chk)
    r3_rejects: list[RejectRecord] = []
    try:
        with get_connection(role, autocommit=False) as conn:
            _load_synthetic_core(
                conn,
                raw_dir,
                r3_id,
                r3,
                r3_rejects,
                district_id_by_code=district_map,
                station_id_by_code=station_map,
                energy_id_by_code=energy_map,
                factor_id_by_key=factor_map,
            )
            _finish_etl_run(conn, r3, r3_rejects)
            conn.commit()
    except Exception as exc:
        _fail_etl_run(role, r3_id, exc)
        raise
    results.append(r3)

    # 4) Open-Meteo Copernicus CAMS Air Quality (modeled_cams)
    aq_path = real_dir / "cams_air_quality_by_district.jsonl"
    r4_chk = compute_files_checksum([aq_path])
    r4_id = _start_etl_run(
        role,
        pipeline_name="open_meteo_cams_air_quality",
        source_kind="modeled_cams",
        source_checksum=r4_chk,
        source_url=om_manifest["air_quality"]["endpoint"],
        source_note=om_manifest["air_quality"]["note"],
    )
    r4 = EtlRunResult(r4_id, "open_meteo_cams_air_quality", "modeled_cams", "running", r4_chk)
    r4_rejects: list[RejectRecord] = []
    try:
        with get_connection(role, autocommit=False) as conn:
            _load_district_reading_jsonl(
                conn,
                etl_run_id=r4_id,
                jsonl_path=aq_path,
                sensor_type_code="air_quality",
                result=r4,
                rejects=r4_rejects,
            )
            _finish_etl_run(conn, r4, r4_rejects)
            conn.commit()
    except Exception as exc:
        _fail_etl_run(role, r4_id, exc)
        raise
    results.append(r4)

    # 5) Open-Meteo Weather / Solar Lighting Proxy (hybrid_proxy)
    wx_path = real_dir / "open_meteo_lighting_proxy_by_district.jsonl"
    r5_chk = compute_files_checksum([wx_path])
    r5_id = _start_etl_run(
        role,
        pipeline_name="open_meteo_solar_lighting_proxy",
        source_kind="hybrid_proxy",
        source_checksum=r5_chk,
        source_url=om_manifest["lighting_proxy"]["endpoint"],
        source_note=(
            f"{om_manifest['lighting_proxy']['note']} "
            f"Formula: {om_manifest['lighting_proxy']['formula']}"
        ),
    )
    r5 = EtlRunResult(r5_id, "open_meteo_solar_lighting_proxy", "hybrid_proxy", "running", r5_chk)
    r5_rejects: list[RejectRecord] = []
    try:
        with get_connection(role, autocommit=False) as conn:
            _load_district_reading_jsonl(
                conn,
                etl_run_id=r5_id,
                jsonl_path=wx_path,
                sensor_type_code="lighting",
                result=r5,
                rejects=r5_rejects,
            )
            _finish_etl_run(conn, r5, r5_rejects)
            conn.commit()
    except Exception as exc:
        _fail_etl_run(role, r5_id, exc)
        raise
    results.append(r5)

    for res in results:
        logger.info(
            "ETL #%d [%s | %s] %s: read=%d loaded=%d rejected=%d duplicated=%d",
            res.etl_run_id,
            res.pipeline_name,
            res.source_kind,
            res.status,
            res.rows_read,
            res.rows_loaded,
            res.rows_rejected,
            res.rows_duplicated,
        )
    return results


def run_etl_pipeline(
    raw_dir: Path = RAW_DATA_DIR,
    *,
    role: str = "etl",
    pipeline_name: str = PIPELINE_NAME,
    real_dir: Path = REAL_RAW_DIR,
) -> EtlRunResult:
    """Run the ETL pipeline (auto-selects Tier 1 provenance mode when real caches exist)."""
    if (real_dir / "open_meteo_manifest.json").exists() and (
        real_dir / "osm_manifest.json"
    ).exists():
        sub_results = run_tier1_etl_pipeline(raw_dir=raw_dir, real_dir=real_dir, role=role)
        agg = EtlRunResult(
            etl_run_id=sub_results[-1].etl_run_id,
            pipeline_name="tier1_combined",
            source_kind="mixed",
            status="partial" if any(r.rows_rejected > 0 for r in sub_results) else "succeeded",
            source_checksum=compute_source_checksum(raw_dir),
            rows_read=sum(r.rows_read for r in sub_results),
            rows_loaded=sum(r.rows_loaded for r in sub_results),
            rows_rejected=sum(r.rows_rejected for r in sub_results),
            rows_duplicated=sum(r.rows_duplicated for r in sub_results),
        )
        for r in sub_results:
            agg.table_loaded.update(r.table_loaded)
        return agg

    # Legacy single-source synthetic fallback
    checksum = compute_source_checksum(raw_dir)
    run_id = _start_etl_run(
        role,
        pipeline_name=pipeline_name,
        source_kind="synthetic_private",
        source_checksum=checksum,
        source_note="Legacy full-synthetic fallback (no data/raw/real/ manifests found).",
    )
    res = EtlRunResult(run_id, pipeline_name, "synthetic_private", "running", checksum)
    rejects: list[RejectRecord] = []
    try:
        with get_connection(role, autocommit=False) as conn:
            d_map, s_map = _load_districts_and_stations(
                conn, raw_dir / "districts.csv", raw_dir / "urban_stations.csv", res
            )
            e_map, f_map = _load_energy_and_factors(
                conn, raw_dir / "energy_types.csv", raw_dir / "emission_factors.csv", res
            )
            _load_synthetic_core(
                conn,
                raw_dir,
                run_id,
                res,
                rejects,
                district_id_by_code=d_map,
                station_id_by_code=s_map,
                energy_id_by_code=e_map,
                factor_id_by_key=f_map,
            )
            _finish_etl_run(conn, res, rejects)
            conn.commit()
    except Exception as exc:
        _fail_etl_run(role, run_id, exc)
        raise
    return res


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run the Neo-Sousse 2030 Bronze -> Gold ETL pipeline."
    )
    parser.add_argument("--raw-dir", type=Path, default=RAW_DATA_DIR)
    parser.add_argument("--real-dir", type=Path, default=REAL_RAW_DIR)
    parser.add_argument("--role", default="etl")
    args = parser.parse_args()
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    res = run_etl_pipeline(raw_dir=args.raw_dir, role=args.role, real_dir=args.real_dir)
    print(
        json.dumps(
            {
                "etl_run_id": res.etl_run_id,
                "pipeline_name": res.pipeline_name,
                "source_kind": res.source_kind,
                "status": res.status,
                "rows_read": res.rows_read,
                "rows_loaded": res.rows_loaded,
                "rows_rejected": res.rows_rejected,
                "rows_duplicated": res.rows_duplicated,
                "reconciled": res.reconciled,
                "source_checksum": res.source_checksum,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
