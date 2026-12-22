"""Schema, trigger, exclusion, check, uniqueness, and Option-A isolation tests.

Every mutating test runs inside a rolled-back transaction (with savepoints for
expected rejections and SET CONSTRAINTS ALL IMMEDIATE for deferred triggers) so
the live seeded database is never modified.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import psycopg
from psycopg import errors as pg_errors

from tests.conftest import DATA_REJECTION_ERRORS, assert_pg_rejects


def _fetch_scalar(cur: psycopg.Cursor[Any], sql: str, params: tuple[Any, ...] = ()) -> Any:
    cur.execute(sql, params)
    row = cur.fetchone()
    assert row is not None, f"Expected row for query: {sql}"
    return row[0]


def _seed_valid_sensor_bundle(cur: psycopg.Cursor[Any]) -> dict[str, Any]:
    """Insert a fresh active sensor with an initial status row inside the caller txn."""
    district_id = _fetch_scalar(
        cur, "SELECT district_id FROM smartcity.district ORDER BY district_id LIMIT 1"
    )
    sensor_type_id = _fetch_scalar(
        cur, "SELECT sensor_type_id FROM smartcity.sensor_type WHERE code = 'air_quality'"
    )
    owner_id = _fetch_scalar(cur, "SELECT owner_id FROM smartcity.owner ORDER BY owner_id LIMIT 1")
    installed_at = datetime(2026, 1, 10, 8, 0, tzinfo=UTC)
    cur.execute(
        """
        INSERT INTO smartcity.sensor
            (sensor_type_id, owner_id, district_id, latitude,
                     longitude, installed_at, retired_at)
        VALUES (%s, %s, %s, 35.8256, 10.6369, %s, NULL)
        RETURNING sensor_id
        """,
        (sensor_type_id, owner_id, district_id, installed_at),
    )
    sensor_id = cur.fetchone()[0]
    cur.execute(
        """
        INSERT INTO smartcity.sensor_status_history
            (sensor_id, status, started_at, ended_at, reason)
        VALUES (%s, 'active', %s, NULL, 'Initial commissioning (test)')
        """,
        (sensor_id, installed_at),
    )
    return {
        "sensor_id": sensor_id,
        "sensor_type_id": sensor_type_id,
        "owner_id": owner_id,
        "district_id": district_id,
        "installed_at": installed_at,
    }


def _seed_two_certified_technicians(
    cur: psycopg.Cursor[Any],
    valid_from: datetime,
    valid_to: datetime,
) -> tuple[UUID, UUID]:
    """Insert two distinct active technicians with valid certifications."""
    body_id = _fetch_scalar(
        cur, "SELECT body_id FROM smartcity.certification_body ORDER BY body_id LIMIT 1"
    )
    tech_ids: list[UUID] = []
    for idx in (1, 2):
        cur.execute(
            """
            INSERT INTO smartcity.technician
                (badge_number, last_name, first_name, email, phone, is_active)
            VALUES (%s, %s, 'Tester', %s, %s, TRUE)
            RETURNING technician_id
            """,
            (
                f"TST-BADGE-{idx}-9999",
                f"Tech{idx}",
                f"pytest.tech{idx}@neosousse.invalid",
                f"+2169900000{idx}",
            ),
        )
        tid = cur.fetchone()[0]
        cur.execute(
            """
            INSERT INTO smartcity.technician_certification
                (technician_id, body_id, certificate_number, issued_at, expires_at)
            VALUES (%s, %s, %s, %s, %s)
            """,
            (tid, body_id, f"TST-CERT-{idx}-9999", valid_from.date(), valid_to.date()),
        )
        tech_ids.append(tid)
    return tech_ids[0], tech_ids[1]


def _get_or_create_cost_ref(
    cur: psycopg.Cursor[Any],
    sensor_type_id: int,
    valid_year: int,
) -> int:
    cur.execute(
        """
        SELECT cost_ref_id FROM smartcity.maintenance_cost_ref
        WHERE sensor_type_id = %s AND valid_year = %s
        LIMIT 1
        """,
        (sensor_type_id, valid_year),
    )
    row = cur.fetchone()
    if row is not None:
        return row[0]
    cur.execute(
        """
        INSERT INTO smartcity.maintenance_cost_ref
            (sensor_type_id, valid_year, avg_curative_cost_tnd, failure_co2_emission_kg, source)
        VALUES (%s, %s, 500.00, 12.50, 'pytest synthetic ref')
        RETURNING cost_ref_id
        """,
        (sensor_type_id, valid_year),
    )
    return cur.fetchone()[0]


def test_schema_table_counts(admin_conn: psycopg.Connection[Any]) -> None:
    """Verify canonical 29 smartcity tables + 3 ops tables exist."""
    with admin_conn.cursor() as cur:
        sc_tables = _fetch_scalar(
            cur,
            """
            SELECT COUNT(*) FROM information_schema.tables
            WHERE table_schema = 'smartcity' AND table_type = 'BASE TABLE'
            """,
        )
        ops_tables = _fetch_scalar(
            cur,
            """
            SELECT COUNT(*) FROM information_schema.tables
            WHERE table_schema = 'ops' AND table_type = 'BASE TABLE'
            """,
        )
    assert sc_tables == 29, f"Expected 29 smartcity base tables, found {sc_tables}"
    assert ops_tables == 3, f"Expected 3 ops base tables, found {ops_tables}"


def test_1_intervention_requires_performer_and_validator(
    admin_conn: psycopg.Connection[Any],
) -> None:
    """(1) Reject interventions with 0 or 1 technician; accept performer + distinct validator."""
    started = datetime(2026, 6, 15, 10, 0, tzinfo=UTC)
    with admin_conn.cursor() as cur:
        sensor = _seed_valid_sensor_bundle(cur)
        cost_ref_id = _get_or_create_cost_ref(cur, sensor["sensor_type_id"], 2026)
        t1, t2 = _seed_two_certified_technicians(
            cur, started - timedelta(days=30), started + timedelta(days=365)
        )

        # Negative: 0 technicians
        with assert_pg_rejects(admin_conn, DATA_REJECTION_ERRORS, check_deferred=True):
            cur.execute(
                """
                INSERT INTO smartcity.intervention
                    (sensor_id, cost_ref_id, nature, started_at, ended_at,
                     cost_tnd, co2_impact_kg, status, description)
                VALUES (%s, %s, 'predictive', %s, %s, 100.00, 1.0, 'validated', 'Zero techs')
                """,
                (sensor["sensor_id"], cost_ref_id, started, started + timedelta(hours=2)),
            )

        # Negative: 1 technician (performer only)
        with assert_pg_rejects(admin_conn, DATA_REJECTION_ERRORS, check_deferred=True):
            cur.execute(
                """
                INSERT INTO smartcity.intervention
                    (sensor_id, cost_ref_id, nature, started_at, ended_at,
                     cost_tnd, co2_impact_kg, status, description)
                VALUES (%s, %s, 'predictive', %s, %s, 100.00, 1.0, 'validated', 'Only performer')
                RETURNING intervention_id
                """,
                (sensor["sensor_id"], cost_ref_id, started, started + timedelta(hours=2)),
            )
            iid = cur.fetchone()[0]
            cur.execute(
                """
                INSERT INTO smartcity.intervention_technician
                    (intervention_id, technician_id, role, assigned_at)
                VALUES (%s, %s, 'performer', %s)
                """,
                (iid, t1, started),
            )

        # Negative: 1 technician (validator only)
        with assert_pg_rejects(admin_conn, DATA_REJECTION_ERRORS, check_deferred=True):
            cur.execute(
                """
                INSERT INTO smartcity.intervention
                    (sensor_id, cost_ref_id, nature, started_at, ended_at,
                     cost_tnd, co2_impact_kg, status, description)
                VALUES (%s, %s, 'predictive', %s, %s, 100.00, 1.0, 'validated', 'Only validator')
                RETURNING intervention_id
                """,
                (sensor["sensor_id"], cost_ref_id, started, started + timedelta(hours=2)),
            )
            iid = cur.fetchone()[0]
            cur.execute(
                """
                INSERT INTO smartcity.intervention_technician
                    (intervention_id, technician_id, role, assigned_at)
                VALUES (%s, %s, 'validator', %s)
                """,
                (iid, t2, started),
            )

        # Positive: distinct performer and validator
        with admin_conn.transaction():
            cur.execute(
                """
                INSERT INTO smartcity.intervention
                    (sensor_id, cost_ref_id, nature, started_at, ended_at,
                     cost_tnd, co2_impact_kg, status, description)
                VALUES (%s, %s, 'predictive', %s, %s, 100.00, 1.0, 'validated', 'Valid pair')
                RETURNING intervention_id
                """,
                (sensor["sensor_id"], cost_ref_id, started, started + timedelta(hours=2)),
            )
            iid = cur.fetchone()[0]
            cur.execute(
                """
                INSERT INTO smartcity.intervention_technician
                    (intervention_id, technician_id, role, assigned_at)
                VALUES (%s, %s, 'performer', %s), (%s, %s, 'validator', %s)
                """,
                (iid, t1, started, iid, t2, started + timedelta(hours=1)),
            )
            cur.execute("SET CONSTRAINTS ALL IMMEDIATE")


def test_2_same_technician_cannot_perform_and_validate(admin_conn: psycopg.Connection[Any]) -> None:
    """(2) Reject assigning the same technician as both performer and validator."""
    started = datetime(2026, 6, 15, 10, 0, tzinfo=UTC)
    with admin_conn.cursor() as cur:
        sensor = _seed_valid_sensor_bundle(cur)
        cost_ref_id = _get_or_create_cost_ref(cur, sensor["sensor_type_id"], 2026)
        t1, t2 = _seed_two_certified_technicians(
            cur, started - timedelta(days=30), started + timedelta(days=365)
        )

        with assert_pg_rejects(
            admin_conn,
            (
                pg_errors.UniqueViolation,
                pg_errors.RaiseException,
                pg_errors.CheckViolation,
                pg_errors.IntegrityError,
            ),
            check_deferred=True,
        ):
            cur.execute(
                """
                INSERT INTO smartcity.intervention
                    (sensor_id, cost_ref_id, nature, started_at, ended_at,
                     cost_tnd, co2_impact_kg, status, description)
                VALUES (%s, %s, 'corrective', %s, %s, 150.00, 2.0, 'validated', 'Self-validation')
                RETURNING intervention_id
                """,
                (sensor["sensor_id"], cost_ref_id, started, started + timedelta(hours=2)),
            )
            iid = cur.fetchone()[0]
            cur.execute(
                """
                INSERT INTO smartcity.intervention_technician
                    (intervention_id, technician_id, role, assigned_at)
                VALUES (%s, %s, 'performer', %s), (%s, %s, 'validator', %s)
                """,
                (iid, t1, started, iid, t1, started + timedelta(minutes=30)),
            )

        # Positive sanity check: two distinct techs succeed
        with admin_conn.transaction():
            cur.execute(
                """
                INSERT INTO smartcity.intervention
                    (sensor_id, cost_ref_id, nature, started_at, ended_at,
                     cost_tnd, co2_impact_kg, status, description)
                VALUES (%s, %s, 'corrective', %s, %s, 150.00, 2.0, 'validated', 'Distinct techs')
                RETURNING intervention_id
                """,
                (sensor["sensor_id"], cost_ref_id, started, started + timedelta(hours=2)),
            )
            iid = cur.fetchone()[0]
            cur.execute(
                """
                INSERT INTO smartcity.intervention_technician
                    (intervention_id, technician_id, role, assigned_at)
                VALUES (%s, %s, 'performer', %s), (%s, %s, 'validator', %s)
                """,
                (iid, t1, started, iid, t2, started + timedelta(minutes=30)),
            )
            cur.execute("SET CONSTRAINTS ALL IMMEDIATE")


def test_3_expired_technician_certification_rejected(admin_conn: psycopg.Connection[Any]) -> None:
    """(3) Reject intervention assignment when technician certification is expired."""
    started = datetime(2026, 6, 15, 10, 0, tzinfo=UTC)
    with admin_conn.cursor() as cur:
        sensor = _seed_valid_sensor_bundle(cur)
        cost_ref_id = _get_or_create_cost_ref(cur, sensor["sensor_type_id"], 2026)
        body_id = _fetch_scalar(
            cur, "SELECT body_id FROM smartcity.certification_body ORDER BY body_id LIMIT 1"
        )
        _, valid_tech = _seed_two_certified_technicians(
            cur, started - timedelta(days=30), started + timedelta(days=365)
        )

        cur.execute(
            """
            INSERT INTO smartcity.technician
                (badge_number, last_name, first_name, email, phone, is_active)
            VALUES ('TST-EXPIRED-001', 'Expired', 'Tech',
                    'expired.tech@neosousse.invalid', '+21699000111', TRUE)
            RETURNING technician_id
            """
        )
        expired_tech = cur.fetchone()[0]
        cur.execute(
            """
            INSERT INTO smartcity.technician_certification
                (technician_id, body_id, certificate_number, issued_at, expires_at)
            VALUES (%s, %s, 'TST-CERT-EXP-001', '2024-01-01', '2025-12-31')
            """,
            (expired_tech, body_id),
        )

        with assert_pg_rejects(admin_conn, DATA_REJECTION_ERRORS, check_deferred=True):
            cur.execute(
                """
                INSERT INTO smartcity.intervention
                    (sensor_id, cost_ref_id, nature, started_at, ended_at,
                     cost_tnd, co2_impact_kg, status, description)
                VALUES (%s, %s, 'predictive', %s, %s, 80.00, 1.0, 'validated', 'Expired cert')
                RETURNING intervention_id
                """,
                (sensor["sensor_id"], cost_ref_id, started, started + timedelta(hours=1)),
            )
            iid = cur.fetchone()[0]
            cur.execute(
                """
                INSERT INTO smartcity.intervention_technician
                    (intervention_id, technician_id, role, assigned_at)
                VALUES (%s, %s, 'performer', %s), (%s, %s, 'validator', %s)
                """,
                (iid, expired_tech, started, iid, valid_tech, started),
            )


def test_4_overlapping_sensor_status_history_rejected(admin_conn: psycopg.Connection[Any]) -> None:
    """(4) Reject overlapping sensor_status_history intervals; accept adjacent."""
    t0 = datetime(2026, 2, 1, 0, 0, tzinfo=UTC)
    with admin_conn.cursor() as cur:
        sensor = _seed_valid_sensor_bundle(cur)
        sid = sensor["sensor_id"]
        # Close initial row at t0 + 10 days
        cur.execute(
            """
            UPDATE smartcity.sensor_status_history
            SET ended_at = %s
            WHERE sensor_id = %s AND ended_at IS NULL
            """,
            (t0, sid),
        )
        cur.execute(
            """
            INSERT INTO smartcity.sensor_status_history
                    (sensor_id, status, started_at, ended_at, reason)
            VALUES (%s, 'maintenance', %s, %s, 'Window A')
            """,
            (sid, t0, t0 + timedelta(days=5)),
        )

        # Negative: overlapping window [t0+3d, t0+7d)
        with assert_pg_rejects(
            admin_conn, (pg_errors.ExclusionViolation, pg_errors.IntegrityError)
        ):
            cur.execute(
                """
                INSERT INTO smartcity.sensor_status_history
                    (sensor_id, status, started_at, ended_at, reason)
                VALUES (%s, 'out_of_service', %s, %s, 'Overlapping window')
                """,
                (sid, t0 + timedelta(days=3), t0 + timedelta(days=7)),
            )

        # Positive: adjacent window [t0+5d, t0+8d)
        with admin_conn.transaction():
            cur.execute(
                """
                INSERT INTO smartcity.sensor_status_history
                    (sensor_id, status, started_at, ended_at, reason)
                VALUES (%s, 'active', %s, %s, 'Adjacent window')
                """,
                (sid, t0 + timedelta(days=5), t0 + timedelta(days=8)),
            )


def test_5_two_open_sensor_status_rows_rejected(admin_conn: psycopg.Connection[Any]) -> None:
    """(5) Reject two open (ended_at IS NULL) status rows for the same sensor."""
    with admin_conn.cursor() as cur:
        sensor = _seed_valid_sensor_bundle(cur)
        sid = sensor["sensor_id"]

        with assert_pg_rejects(
            admin_conn,
            (pg_errors.UniqueViolation, pg_errors.ExclusionViolation, pg_errors.IntegrityError),
        ):
            cur.execute(
                """
                INSERT INTO smartcity.sensor_status_history
                    (sensor_id, status, started_at, ended_at, reason)
                VALUES (%s, 'maintenance', %s, NULL, 'Second open status')
                """,
                (sid, sensor["installed_at"] + timedelta(days=20)),
            )


def test_6_mismatched_metric_type_for_sensor_type_rejected(
    admin_conn: psycopg.Connection[Any],
) -> None:
    """(6) Reject sensor_reading with mismatched metric_type for sensor_type."""
    with admin_conn.cursor() as cur:
        sensor = _seed_valid_sensor_bundle(cur)  # air_quality sensor
        good_metric = _fetch_scalar(
            cur, "SELECT metric_type_id FROM smartcity.metric_type WHERE code = 'pm25'"
        )
        bad_metric = _fetch_scalar(
            cur, "SELECT metric_type_id FROM smartcity.metric_type WHERE code = 'vehicle_flow_h'"
        )
        ts = datetime(2026, 6, 15, 12, 0, tzinfo=UTC)

        with assert_pg_rejects(admin_conn, DATA_REJECTION_ERRORS):
            cur.execute(
                """
                INSERT INTO smartcity.sensor_reading
                    (ts, sensor_id, metric_type_id, value, data_quality)
                VALUES (%s, %s, %s, 42.0, 'valid')
                """,
                (ts, sensor["sensor_id"], bad_metric),
            )

        # Positive: matching metric
        with admin_conn.transaction():
            cur.execute(
                """
                INSERT INTO smartcity.sensor_reading
                    (ts, sensor_id, metric_type_id, value, data_quality)
                VALUES (%s, %s, %s, 18.5, 'valid')
                """,
                (ts, sensor["sensor_id"], good_metric),
            )


def test_7_vehicle_trip_arrived_before_departed_rejected(
    admin_conn: psycopg.Connection[Any],
) -> None:
    """(7) Reject vehicle_trip arrived_at <= departed_at; accept > departed_at."""
    with admin_conn.cursor() as cur:
        cur.execute(
            """
            SELECT v.vehicle_id, v.energy_type_id,
                   vf.factor_id AS vehicle_factor_id, bf.factor_id AS baseline_factor_id
            FROM smartcity.autonomous_vehicle v
            JOIN smartcity.emission_factor vf
              ON vf.energy_type_id = v.energy_type_id AND vf.valid_year = 2026
            JOIN smartcity.energy_type bet ON bet.code = 'thermal_reference'
            JOIN smartcity.emission_factor bf
              ON bf.energy_type_id = bet.energy_type_id AND bf.valid_year = 2026
            LIMIT 1
            """
        )
        vehicle_id, _, v_factor_id, b_factor_id = cur.fetchone()
        cur.execute("SELECT station_id FROM smartcity.urban_station ORDER BY station_id LIMIT 2")
        s1, s2 = [r[0] for r in cur.fetchall()]
        dep = datetime(2026, 6, 15, 9, 0, tzinfo=UTC)

        for bad_arr in (dep, dep - timedelta(minutes=10)):
            with assert_pg_rejects(
                admin_conn, (pg_errors.CheckViolation, pg_errors.RaiseException)
            ):
                cur.execute(
                    """
                    INSERT INTO smartcity.vehicle_trip
                        (vehicle_id, origin_station_id, destination_station_id,
                         departed_at, arrived_at,
                         distance_km, energy_consumed_kwh, total_passengers,
                         vehicle_factor_id, baseline_factor_id)
                    VALUES (%s, %s, %s, %s, %s, 4.2, 1.1, 3, %s, %s)
                    """,
                    (vehicle_id, s1, s2, dep, bad_arr, v_factor_id, b_factor_id),
                )

        # Positive
        with admin_conn.transaction():
            cur.execute(
                """
                INSERT INTO smartcity.vehicle_trip
                    (vehicle_id, origin_station_id, destination_station_id,
                         departed_at, arrived_at,
                     distance_km, energy_consumed_kwh, total_passengers,
                         vehicle_factor_id, baseline_factor_id)
                VALUES (%s, %s, %s, %s, %s, 4.2, 1.1, 3, %s, %s)
                """,
                (vehicle_id, s1, s2, dep, dep + timedelta(minutes=15), v_factor_id, b_factor_id),
            )


def test_8_unique_license_plate_email_certificate_number(
    admin_conn: psycopg.Connection[Any],
) -> None:
    """(8) Reject duplicate plate, citizen/tech email, and certificate_number."""
    with admin_conn.cursor() as cur:
        # Duplicate license_plate
        existing_plate, vtype_id, etype_id = cur.execute(
            "SELECT license_plate, vehicle_type_id, energy_type_id "
            "FROM smartcity.autonomous_vehicle LIMIT 1"
        ).fetchone()
        with assert_pg_rejects(admin_conn, pg_errors.UniqueViolation):
            cur.execute(
                """
                INSERT INTO smartcity.autonomous_vehicle
                    (license_plate, vehicle_type_id, energy_type_id,
                     status, commissioned_at, range_km)
                VALUES (%s, %s, %s, 'in_service', '2026-01-01', 200)
                """,
                (existing_plate, vtype_id, etype_id),
            )

        # Duplicate citizen email
        existing_citizen_email, district_id = cur.execute(
            "SELECT email, district_id FROM smartcity.citizen "
            "WHERE email IS NOT NULL LIMIT 1"
        ).fetchone()
        with assert_pg_rejects(admin_conn, pg_errors.UniqueViolation):
            cur.execute(
                """
                INSERT INTO smartcity.citizen
                    (analytic_pseudonym, last_name, first_name, address,
                     district_id, phone, email,
                     data_consent, consented_at, registered_at)
                VALUES ('PSEUDO-DUP-TEST-01', 'Dup', 'Citizen', 'Test St', %s, '+21699001122', %s,
                        FALSE, NULL, NOW())
                """,
                (district_id, existing_citizen_email),
            )

        # Duplicate technician email
        existing_tech_email = _fetch_scalar(
            cur, "SELECT email FROM smartcity.technician WHERE email IS NOT NULL LIMIT 1"
        )
        with assert_pg_rejects(admin_conn, pg_errors.UniqueViolation):
            cur.execute(
                """
                INSERT INTO smartcity.technician
                    (badge_number, last_name, first_name, email, phone, is_active)
                VALUES ('TST-DUP-BADGE-99', 'Dup', 'Tech', %s, '+21699002233', TRUE)
                """,
                (existing_tech_email,),
            )

        # Duplicate certificate_number
        existing_cert, tech_id, body_id = cur.execute(
            "SELECT certificate_number, technician_id, body_id "
            "FROM smartcity.technician_certification LIMIT 1"
        ).fetchone()
        with assert_pg_rejects(admin_conn, pg_errors.UniqueViolation):
            cur.execute(
                """
                INSERT INTO smartcity.technician_certification
                    (technician_id, body_id, certificate_number, issued_at, expires_at)
                VALUES (%s, %s, %s, '2026-01-01', '2028-01-01')
                """,
                (tech_id, body_id, existing_cert),
            )


def test_9_participation_outside_consultation_window_rejected(
    admin_conn: psycopg.Connection[Any],
) -> None:
    """(9) Reject consultation participation outside [opens_at, closes_at]."""
    with admin_conn.cursor() as cur:
        cid, opens_at, closes_at = cur.execute(
            "SELECT consultation_id, opens_at, closes_at "
            "FROM smartcity.consultation ORDER BY consultation_id LIMIT 1"
        ).fetchone()
        citizen_id = _fetch_scalar(
            cur,
            """
            SELECT c.citizen_id FROM smartcity.citizen c
            WHERE NOT EXISTS (
                SELECT 1 FROM smartcity.consultation_participation cp
                WHERE cp.citizen_id = c.citizen_id AND cp.consultation_id = %s
            )
            LIMIT 1
            """,
            (cid,),
        )

        for bad_ts in (opens_at - timedelta(hours=1), closes_at + timedelta(hours=1)):
            with assert_pg_rejects(admin_conn, DATA_REJECTION_ERRORS):
                cur.execute(
                    """
                    INSERT INTO smartcity.consultation_participation
                        (citizen_id, consultation_id, participated_at, channel, summary_opinion)
                    VALUES (%s, %s, %s, 'web', 'Outside window')
                    """,
                    (citizen_id, cid, bad_ts),
                )

        # Positive: inside window
        mid_ts = opens_at + (closes_at - opens_at) / 2
        with admin_conn.transaction():
            cur.execute(
                """
                INSERT INTO smartcity.consultation_participation
                    (citizen_id, consultation_id, participated_at, channel, summary_opinion)
                VALUES (%s, %s, %s, 'web', 'Inside window')
                """,
                (citizen_id, cid, mid_ts),
            )


def test_10_negative_cost_distance_and_oob_lat_lon_rejected(
    admin_conn: psycopg.Connection[Any],
) -> None:
    """(10) Reject negative cost_tnd, negative distance_km, and oob lat/lon."""
    with admin_conn.cursor() as cur:
        sensor = _seed_valid_sensor_bundle(cur)
        cost_ref_id = _get_or_create_cost_ref(cur, sensor["sensor_type_id"], 2026)

        # Negative cost_tnd
        with assert_pg_rejects(admin_conn, (pg_errors.CheckViolation, pg_errors.RaiseException)):
            cur.execute(
                """
                INSERT INTO smartcity.intervention
                    (sensor_id, cost_ref_id, nature, started_at, ended_at,
                     cost_tnd, co2_impact_kg, status, description)
                VALUES (%s, %s, 'predictive', '2026-06-15 10:00+00',
                        '2026-06-15 12:00+00', -10.00, 1.0, 'planned', 'Neg cost')
                """,
                (sensor["sensor_id"], cost_ref_id),
            )

        # Negative distance_km
        cur.execute(
            """
            SELECT v.vehicle_id, vf.factor_id, bf.factor_id
            FROM smartcity.autonomous_vehicle v
            JOIN smartcity.emission_factor vf
              ON vf.energy_type_id = v.energy_type_id AND vf.valid_year = 2026
            JOIN smartcity.energy_type bet ON bet.code = 'thermal_reference'
            JOIN smartcity.emission_factor bf
              ON bf.energy_type_id = bet.energy_type_id AND bf.valid_year = 2026
            LIMIT 1
            """
        )
        vid, vf_id, bf_id = cur.fetchone()
        s1, s2 = [
            r[0]
            for r in cur.execute(
                "SELECT station_id FROM smartcity.urban_station LIMIT 2"
            ).fetchall()
        ]
        with assert_pg_rejects(admin_conn, (pg_errors.CheckViolation, pg_errors.RaiseException)):
            cur.execute(
                """
                INSERT INTO smartcity.vehicle_trip
                    (vehicle_id, origin_station_id, destination_station_id,
                         departed_at, arrived_at,
                     distance_km, energy_consumed_kwh, total_passengers,
                         vehicle_factor_id, baseline_factor_id)
                VALUES (%s, %s, %s, '2026-06-15 09:00+00',
                        '2026-06-15 09:20+00', -3.5, 1.0, 2, %s, %s)
                """,
                (vid, s1, s2, vf_id, bf_id),
            )

        # Out-of-bounds latitude and longitude (Sousse bbox: lat 35.6..36.1, lon 10.4..10.8)
        for lat, lon in ((34.0, 10.6), (37.0, 10.6), (35.8, 9.5), (35.8, 12.0)):
            with assert_pg_rejects(
                admin_conn, (pg_errors.CheckViolation, pg_errors.RaiseException)
            ):
                cur.execute(
                    """
                    INSERT INTO smartcity.sensor
                        (sensor_type_id, owner_id, district_id, latitude,
                     longitude, installed_at, retired_at)
                    VALUES (%s, %s, %s, %s, %s, '2026-01-10 08:00+00', NULL)
                    """,
                    (sensor["sensor_type_id"], sensor["owner_id"], sensor["district_id"], lat, lon),
                )


def test_11_citizen_consent_requires_consented_at(admin_conn: psycopg.Connection[Any]) -> None:
    """(11) Reject data_consent=true with NULL consented_at; accept true+ts and false+NULL."""
    with admin_conn.cursor() as cur:
        district_id = _fetch_scalar(
            cur, "SELECT district_id FROM smartcity.district ORDER BY district_id LIMIT 1"
        )

        with assert_pg_rejects(admin_conn, (pg_errors.CheckViolation, pg_errors.RaiseException)):
            cur.execute(
                """
                INSERT INTO smartcity.citizen
                    (analytic_pseudonym, last_name, first_name, address,
                     district_id, phone, email,
                     data_consent, consented_at, registered_at)
                VALUES ('PSEUDO-CONSENT-BAD', 'NoTs', 'User', 'Test', %s, '+21699111222',
                        'bad.consent@neosousse.invalid', TRUE, NULL, NOW())
                """,
                (district_id,),
            )

        # Positive: consent=true with timestamp
        with admin_conn.transaction():
            cur.execute(
                """
                INSERT INTO smartcity.citizen
                    (analytic_pseudonym, last_name, first_name, address,
                     district_id, phone, email,
                     data_consent, consented_at, registered_at)
                VALUES ('PSEUDO-CONSENT-OK1', 'Ok', 'Yes', 'Test', %s, '+21699111223',
                        'ok.consent1@neosousse.invalid', TRUE, NOW(), NOW())
                """,
                (district_id,),
            )

        # Positive: consent=false with NULL timestamp
        with admin_conn.transaction():
            cur.execute(
                """
                INSERT INTO smartcity.citizen
                    (analytic_pseudonym, last_name, first_name, address,
                     district_id, phone, email,
                     data_consent, consented_at, registered_at)
                VALUES ('PSEUDO-CONSENT-OK2', 'Ok', 'No', 'Test', %s, '+21699111224',
                        'ok.consent2@neosousse.invalid', FALSE, NULL, NOW())
                """,
                (district_id,),
            )

        # Negative: consent=false with non-NULL consented_at
        with assert_pg_rejects(admin_conn, (pg_errors.CheckViolation, pg_errors.RaiseException)):
            cur.execute(
                """
                INSERT INTO smartcity.citizen
                    (analytic_pseudonym, last_name, first_name, address,
                     district_id, phone, email,
                     data_consent, consented_at, registered_at)
                VALUES ('PSEUDO-CONSENT-BAD2', 'Bad', 'NoWithTs', 'Test', %s, '+21699111225',
                        'bad.consent2@neosousse.invalid', FALSE, NOW(), NOW())
                """,
                (district_id,),
            )


def test_12_mismatched_cost_ref_and_emission_factor_rejected(
    admin_conn: psycopg.Connection[Any],
) -> None:
    """(12) Reject mismatched cost_ref and emission_factor."""
    with admin_conn.cursor() as cur:
        sensor = _seed_valid_sensor_bundle(cur)  # air_quality sensor
        other_stype = _fetch_scalar(
            cur, "SELECT sensor_type_id FROM smartcity.sensor_type WHERE code = 'traffic'"
        )
        wrong_type_ref = _get_or_create_cost_ref(cur, other_stype, 2026)
        wrong_year_ref = _get_or_create_cost_ref(cur, sensor["sensor_type_id"], 2025)

        for bad_ref in (wrong_type_ref, wrong_year_ref):
            with assert_pg_rejects(admin_conn, DATA_REJECTION_ERRORS, check_deferred=True):
                cur.execute(
                    """
                    INSERT INTO smartcity.intervention
                        (sensor_id, cost_ref_id, nature, started_at, ended_at,
                     cost_tnd, co2_impact_kg, status, description)
                    VALUES (%s, %s, 'planned', '2026-06-15 10:00+00',
                        '2026-06-15 12:00+00', 100.00, 1.0, 'cancelled', 'Bad ref')
                    """,
                    (sensor["sensor_id"], bad_ref),
                )

        # Mismatched emission_factor energy_type / year on vehicle_trip
        cur.execute(
            """
            SELECT v.vehicle_id, v.energy_type_id, vf.factor_id, bf.factor_id
            FROM smartcity.autonomous_vehicle v
            JOIN smartcity.emission_factor vf
              ON vf.energy_type_id = v.energy_type_id AND vf.valid_year = 2026
            JOIN smartcity.energy_type bet ON bet.code = 'thermal_reference'
            JOIN smartcity.emission_factor bf
              ON bf.energy_type_id = bet.energy_type_id AND bf.valid_year = 2026
            LIMIT 1
            """
        )
        vid, v_energy_id, good_vf, good_bf = cur.fetchone()
        wrong_energy_vf = _fetch_scalar(
            cur,
            """
            SELECT ef.factor_id
            FROM smartcity.emission_factor ef
            JOIN smartcity.energy_type et ON et.energy_type_id = ef.energy_type_id
            WHERE ef.energy_type_id <> %s
              AND et.code <> 'thermal_reference'
              AND ef.valid_year = 2026
            LIMIT 1
            """,
            (v_energy_id,),
        )
        wrong_year_vf = _fetch_scalar(
            cur,
            """
            SELECT factor_id FROM smartcity.emission_factor
            WHERE energy_type_id = %s AND valid_year = 2025
            LIMIT 1
            """,
            (v_energy_id,),
        )
        s1, s2 = [
            r[0]
            for r in cur.execute(
                "SELECT station_id FROM smartcity.urban_station LIMIT 2"
            ).fetchall()
        ]
        dep = datetime(2026, 6, 15, 9, 0, tzinfo=UTC)
        arr = dep + timedelta(minutes=15)

        for test_vf, test_bf in (
            (wrong_energy_vf, good_bf),
            (wrong_year_vf, good_bf),
            (good_vf, wrong_energy_vf),
        ):
            with assert_pg_rejects(admin_conn, DATA_REJECTION_ERRORS):
                cur.execute(
                    """
                    INSERT INTO smartcity.vehicle_trip
                        (vehicle_id, origin_station_id, destination_station_id,
                         departed_at, arrived_at,
                         distance_km, energy_consumed_kwh, total_passengers,
                         vehicle_factor_id, baseline_factor_id)
                    VALUES (%s, %s, %s, %s, %s, 5.0, 1.2, 4, %s, %s)
                    """,
                    (vid, s1, s2, dep, arr, test_vf, test_bf),
                )


def test_13_non_retired_sensor_without_initial_status_rejected(
    admin_conn: psycopg.Connection[Any],
) -> None:
    """(13) Reject non-retired sensor committed without initial status row."""
    with admin_conn.cursor() as cur:
        district_id = _fetch_scalar(
            cur, "SELECT district_id FROM smartcity.district ORDER BY district_id LIMIT 1"
        )
        stype_id = _fetch_scalar(
            cur, "SELECT sensor_type_id FROM smartcity.sensor_type ORDER BY sensor_type_id LIMIT 1"
        )
        owner_id = _fetch_scalar(
            cur, "SELECT owner_id FROM smartcity.owner ORDER BY owner_id LIMIT 1"
        )

        # Negative: insert sensor without status row and flush deferred constraints
        with assert_pg_rejects(admin_conn, DATA_REJECTION_ERRORS, check_deferred=True):
            cur.execute(
                """
                INSERT INTO smartcity.sensor
                    (sensor_type_id, owner_id, district_id, latitude,
                     longitude, installed_at, retired_at)
                VALUES (%s, %s, %s, 35.8256, 10.6369, '2026-01-10 08:00+00', NULL)
                """,
                (stype_id, owner_id, district_id),
            )

        # Positive: sensor + initial status row succeeds
        with admin_conn.transaction():
            cur.execute(
                """
                INSERT INTO smartcity.sensor
                    (sensor_type_id, owner_id, district_id, latitude,
                     longitude, installed_at, retired_at)
                VALUES (%s, %s, %s, 35.8256, 10.6369, '2026-01-10 08:00+00', NULL)
                RETURNING sensor_id
                """,
                (stype_id, owner_id, district_id),
            )
            sid = cur.fetchone()[0]
            cur.execute(
                """
                INSERT INTO smartcity.sensor_status_history
                    (sensor_id, status, started_at, ended_at, reason)
                VALUES (%s, 'active', '2026-01-10 08:00+00', NULL, 'Commissioned')
                """,
                (sid,),
            )
            cur.execute("SET CONSTRAINTS ALL IMMEDIATE")


def test_14_option_a_no_fk_from_citizen_to_sensor_or_vehicle_trip(
    admin_conn: psycopg.Connection[Any],
) -> None:
    """(14) Option A: zero FKs link citizen/eco_action to sensor or vehicle_trip."""
    with admin_conn.cursor() as cur:
        cur.execute(
            """
            SELECT src.relname AS source_table, tgt.relname AS target_table, con.conname
            FROM pg_constraint con
            JOIN pg_class src ON src.oid = con.conrelid
            JOIN pg_namespace sn ON sn.oid = src.relnamespace
            JOIN pg_class tgt ON tgt.oid = con.confrelid
            JOIN pg_namespace tn ON tn.oid = tgt.relnamespace
            WHERE con.contype = 'f'
              AND sn.nspname = 'smartcity'
              AND tn.nspname = 'smartcity'
              AND (
                  (src.relname IN ('citizen', 'citizen_eco_action')
                   AND tgt.relname IN ('sensor', 'vehicle_trip'))
                  OR
                  (src.relname IN ('sensor', 'vehicle_trip')
                   AND tgt.relname IN ('citizen', 'citizen_eco_action'))
              )
            """
        )
        violations = cur.fetchall()
    assert violations == [], f"Option A violated — unexpected FK(s): {violations}"


def test_15_etl_run_source_kind_constraint(admin_conn: psycopg.Connection[Any]) -> None:
    """(15) ops.etl_run.source_kind enforces Tier 1 provenance enum and summary view exists."""
    valid_kinds = (
        "real_api",
        "modeled_cams",
        "real_open_data",
        "hybrid_proxy",
        "synthetic_private",
    )
    with admin_conn.cursor() as cur:
        # Negative: invalid source_kind
        with assert_pg_rejects(admin_conn, pg_errors.CheckViolation):
            cur.execute(
                """
                INSERT INTO ops.etl_run (pipeline_name, status, source_kind)
                VALUES ('pytest_bad_kind', 'running', 'unknown_source')
                """
            )
        # Positive: all 5 allowed enum values
        with admin_conn.transaction():
            for kind in valid_kinds:
                cur.execute(
                    """
                    INSERT INTO ops.etl_run (pipeline_name, status, source_kind)
                    VALUES (%s, 'running', %s)
                    """,
                    (f"pytest_ok_{kind}", kind),
                )
        # Confirm provenance summary view is queryable
        cur.execute("SELECT COUNT(*) FROM ops.v_data_provenance_summary")
        assert int(cur.fetchone()[0]) >= 1
