-- =============================================================================
-- Neo-Sousse 2030 — 04_views_business_queries.sql
-- Purpose : Helper views, TimescaleDB continuous aggregate, and Q1–Q5 views /
--           parameterized functions. All calendar-month boundaries use
--           Africa/Tunis timezone (UTC+1, no DST).
-- Safe to re-run (idempotent).
-- =============================================================================

-- -----------------------------------------------------------------------------
-- 1. Core Helper Views
-- -----------------------------------------------------------------------------

CREATE OR REPLACE VIEW smartcity.v_sensor_current_status AS
SELECT
    s.sensor_id,
    s.sensor_type_id,
    st.code                  AS sensor_type_code,
    st.label                 AS sensor_type_label,
    s.owner_id,
    o.owner_type,
    o.name                   AS owner_name,
    s.district_id,
    d.code                   AS district_code,
    d.name                   AS district_name,
    d.is_metro_extension,
    s.latitude,
    s.longitude,
    s.installed_at,
    s.retired_at,
    h.status                 AS current_status,
    h.started_at             AS status_started_at,
    h.reason                 AS status_reason
FROM smartcity.sensor s
JOIN smartcity.sensor_type st ON st.sensor_type_id = s.sensor_type_id
JOIN smartcity.owner o        ON o.owner_id = s.owner_id
JOIN smartcity.district d     ON d.district_id = s.district_id
LEFT JOIN smartcity.sensor_status_history h
       ON h.sensor_id = s.sensor_id AND h.ended_at IS NULL;

CREATE OR REPLACE VIEW smartcity.v_intervention_enriched AS
WITH tech_counts AS (
    SELECT
        intervention_id,
        COUNT(*) FILTER (WHERE role = 'performer')::integer AS performer_count,
        COUNT(*) FILTER (WHERE role = 'validator')::integer AS validator_count,
        COUNT(*)::integer                                   AS total_technicians
    FROM smartcity.intervention_technician
    GROUP BY intervention_id
),
latest_ai AS (
    SELECT DISTINCT ON (av.intervention_id)
        av.intervention_id,
        av.ai_model_id,
        am.name             AS ai_model_name,
        am.version          AS ai_model_version,
        av.evaluated_at     AS ai_evaluated_at,
        av.verdict          AS ai_verdict,
        av.confidence_score AS ai_confidence_score
    FROM smartcity.ai_validation av
    JOIN smartcity.ai_model am ON am.ai_model_id = av.ai_model_id
    ORDER BY av.intervention_id, av.evaluated_at DESC
)
SELECT
    i.intervention_id,
    i.sensor_id,
    s.sensor_type_id,
    st.code                                                        AS sensor_type_code,
    st.label                                                       AS sensor_type_label,
    s.district_id,
    d.code                                                         AS district_code,
    d.name                                                         AS district_name,
    i.cost_ref_id,
    cr.valid_year                                                  AS cost_ref_year,
    i.nature,
    i.status,
    i.started_at,
    (i.started_at AT TIME ZONE 'Africa/Tunis')                     AS started_at_tunis,
    i.ended_at,
    ROUND((EXTRACT(EPOCH FROM (i.ended_at - i.started_at)) / 60.0)::numeric, 2)
                                                                   AS duration_minutes,
    i.cost_tnd,
    cr.avg_curative_cost_tnd                                       AS curative_ref_cost_tnd,
    (cr.avg_curative_cost_tnd - i.cost_tnd)                        AS savings_tnd,
    i.co2_impact_kg,
    cr.failure_co2_emission_kg                                     AS curative_ref_co2_kg,
    (cr.failure_co2_emission_kg - i.co2_impact_kg)                 AS co2_saved_kg,
    i.description,
    COALESCE(tc.performer_count, 0)                                AS performer_count,
    COALESCE(tc.validator_count, 0)                                AS validator_count,
    COALESCE(tc.total_technicians, 0)                              AS total_technicians,
    ai.ai_model_id,
    ai.ai_model_name,
    ai.ai_model_version,
    ai.ai_evaluated_at,
    ai.ai_verdict,
    ai.ai_confidence_score
FROM smartcity.intervention i
JOIN smartcity.sensor s                ON s.sensor_id = i.sensor_id
JOIN smartcity.sensor_type st          ON st.sensor_type_id = s.sensor_type_id
JOIN smartcity.district d              ON d.district_id = s.district_id
JOIN smartcity.maintenance_cost_ref cr ON cr.cost_ref_id = i.cost_ref_id
LEFT JOIN tech_counts tc               ON tc.intervention_id = i.intervention_id
LEFT JOIN latest_ai ai                 ON ai.intervention_id = i.intervention_id;

CREATE OR REPLACE VIEW smartcity.v_vehicle_trip_enriched AS
SELECT
    t.trip_id,
    t.vehicle_id,
    v.license_plate,
    vt.code                                                        AS vehicle_type_code,
    vt.label                                                       AS vehicle_type_label,
    vt.passenger_capacity,
    et.code                                                        AS energy_type_code,
    et.label                                                       AS energy_type_label,
    et.is_renewable,
    t.origin_station_id,
    orig.code                                                      AS origin_station_code,
    orig.name                                                      AS origin_station_name,
    orig.district_id                                               AS origin_district_id,
    od.code                                                        AS origin_district_code,
    od.name                                                        AS origin_district_name,
    t.destination_station_id,
    dest.code                                                      AS destination_station_code,
    dest.name                                                      AS destination_station_name,
    dest.district_id                                               AS destination_district_id,
    dd.code                                                        AS destination_district_code,
    dd.name                                                        AS destination_district_name,
    (orig.code || '->' || dest.code)                               AS corridor_code,
    (orig.name || ' -> ' || dest.name)                             AS corridor_label,
    t.departed_at,
    t.arrived_at,
    ROUND(EXTRACT(EPOCH FROM (t.arrived_at - t.departed_at))::numeric, 1)
                                                                   AS duration_seconds,
    t.distance_km,
    t.energy_consumed_kwh,
    t.total_passengers,
    vf.valid_year                                                  AS emission_factor_year,
    vf.g_co2_per_km                                                AS vehicle_g_co2_per_km,
    bf.g_co2_per_km                                                AS baseline_g_co2_per_km,
    ROUND((t.distance_km * vf.g_co2_per_km / 1000.0)::numeric, 4)  AS actual_co2_kg,
    ROUND((t.distance_km * bf.g_co2_per_km / 1000.0)::numeric, 4)  AS baseline_co2_kg,
    ROUND((t.distance_km * (bf.g_co2_per_km - vf.g_co2_per_km) / 1000.0)::numeric, 4)
                                                                   AS co2_saved_kg,
    ROUND((bf.g_co2_per_km - vf.g_co2_per_km)::numeric, 3)         AS co2_saved_g_per_km,
    ROUND((t.distance_km * (bf.g_co2_per_km - vf.g_co2_per_km) / 1000.0 / NULLIF(t.total_passengers, 0))::numeric, 4)
                                                                   AS co2_saved_per_passenger_kg
FROM smartcity.vehicle_trip t
JOIN smartcity.autonomous_vehicle v ON v.vehicle_id = t.vehicle_id
JOIN smartcity.vehicle_type vt      ON vt.vehicle_type_id = v.vehicle_type_id
JOIN smartcity.energy_type et       ON et.energy_type_id = v.energy_type_id
JOIN smartcity.urban_station orig   ON orig.station_id = t.origin_station_id
JOIN smartcity.district od          ON od.district_id = orig.district_id
JOIN smartcity.urban_station dest   ON dest.station_id = t.destination_station_id
JOIN smartcity.district dd          ON dd.district_id = dest.district_id
JOIN smartcity.emission_factor vf   ON vf.factor_id = t.vehicle_factor_id
JOIN smartcity.emission_factor bf   ON bf.factor_id = t.baseline_factor_id;

-- Pseudonymized public profile (ZERO raw PII columns exposed — Tunisia Law 2004-63 / INPDP)
CREATE OR REPLACE VIEW smartcity.v_citizen_public_profile AS
SELECT
    c.citizen_id,
    c.analytic_pseudonym,
    c.district_id,
    d.code              AS district_code,
    d.name              AS district_name,
    d.is_metro_extension,
    c.data_consent,
    c.consented_at,
    c.registered_at
FROM smartcity.citizen c
JOIN smartcity.district d ON d.district_id = c.district_id;

-- Pseudonymized citizen engagement score (consented citizens only; ZERO raw PII)
CREATE OR REPLACE VIEW smartcity.v_citizen_engagement_score AS
WITH consult_agg AS (
    SELECT
        cp.citizen_id,
        COUNT(*)::integer                               AS consultations_attended,
        COALESCE(SUM(co.engagement_points), 0)::integer AS consultation_points
    FROM smartcity.consultation_participation cp
    JOIN smartcity.consultation co ON co.consultation_id = cp.consultation_id
    GROUP BY cp.citizen_id
),
eco_agg AS (
    SELECT
        ea.citizen_id,
        COUNT(*)::integer                             AS eco_actions_count,
        COALESCE(SUM(ea.awarded_points), 0)::integer  AS eco_action_points,
        COALESCE(SUM(ea.co2_saved_kg), 0)::numeric(12, 3) AS total_co2_saved_kg
    FROM smartcity.citizen_eco_action ea
    GROUP BY ea.citizen_id
),
pref_agg AS (
    SELECT
        cmp.citizen_id,
        COUNT(*) FILTER (WHERE mt.is_low_carbon)::integer AS low_carbon_pref_count
    FROM smartcity.citizen_mobility_preference cmp
    JOIN smartcity.mobility_type mt ON mt.mobility_type_id = cmp.mobility_type_id
    GROUP BY cmp.citizen_id
),
scored AS (
    SELECT
        c.analytic_pseudonym,
        c.district_id,
        d.code                                          AS district_code,
        d.name                                          AS district_name,
        COALESCE(ca.consultations_attended, 0)          AS consultations_attended,
        COALESCE(ca.consultation_points, 0)             AS consultation_points,
        COALESCE(ea.eco_actions_count, 0)               AS eco_actions_count,
        COALESCE(ea.eco_action_points, 0)               AS eco_action_points,
        COALESCE(ea.total_co2_saved_kg, 0)::numeric(12, 3) AS total_co2_saved_kg,
        COALESCE(pa.low_carbon_pref_count, 0)           AS low_carbon_pref_count,
        (
            COALESCE(ca.consultation_points, 0)
            + COALESCE(ea.eco_action_points, 0)
            + COALESCE(pa.low_carbon_pref_count, 0) * 5
        )::integer                                      AS total_engagement_score
    FROM smartcity.citizen c
    JOIN smartcity.district d ON d.district_id = c.district_id
    LEFT JOIN consult_agg ca  ON ca.citizen_id = c.citizen_id
    LEFT JOIN eco_agg ea      ON ea.citizen_id = c.citizen_id
    LEFT JOIN pref_agg pa     ON pa.citizen_id = c.citizen_id
    WHERE c.data_consent = TRUE
)
SELECT
    s.*,
    ROUND(
        (PERCENT_RANK() OVER (ORDER BY s.total_engagement_score) * 100.0)::numeric,
        2
    ) AS engagement_score_normalized
FROM scored s;

-- -----------------------------------------------------------------------------
-- 2. TimescaleDB Continuous Aggregate: ca_air_quality_hourly
--    Stores hourly aggregates per (sensor_id, metric_type_id) over valid and
--    recalibrated readings (single-table definition required by TimescaleDB;
--    covers all sensor types so Q1, I1, and I4 all benefit from it).
--    Real-time aggregation (materialized_only = false) keeps the latest hour live.
-- -----------------------------------------------------------------------------
CREATE MATERIALIZED VIEW IF NOT EXISTS smartcity.ca_air_quality_hourly
WITH (timescaledb.continuous, timescaledb.materialized_only = false) AS
SELECT
    time_bucket('1 hour', ts) AS bucket,
    sensor_id,
    metric_type_id,
    AVG(value)                AS avg_value,
    MIN(value)                AS min_value,
    MAX(value)                AS max_value,
    COUNT(*)::integer         AS reading_count
FROM smartcity.sensor_reading
WHERE data_quality IN ('valid', 'recalibrated')
GROUP BY time_bucket('1 hour', ts), sensor_id, metric_type_id
WITH NO DATA;

SELECT add_continuous_aggregate_policy(
    'smartcity.ca_air_quality_hourly',
    start_offset      => INTERVAL '95 days',
    end_offset        => INTERVAL '1 hour',
    schedule_interval => INTERVAL '1 hour',
    if_not_exists     => TRUE
);

-- -----------------------------------------------------------------------------
-- 3. Business Queries Q1–Q5
-- -----------------------------------------------------------------------------

-- Q1: Most polluted districts over a rolling window (default: last 24h)
CREATE OR REPLACE FUNCTION smartcity.fn_q1_polluted_zones(
    p_ref_ts TIMESTAMPTZ DEFAULT now(),
    p_hours  INTEGER     DEFAULT 24
)
RETURNS TABLE (
    district_id         SMALLINT,
    district_code       VARCHAR(32),
    district_name       VARCHAR(100),
    is_metro_extension  BOOLEAN,
    avg_pm25            NUMERIC(10, 2),
    max_pm25            NUMERIC(10, 2),
    avg_pm10            NUMERIC(10, 2),
    avg_no2             NUMERIC(10, 2),
    avg_o3              NUMERIC(10, 2),
    avg_co              NUMERIC(10, 3),
    avg_aqi             NUMERIC(10, 2),
    max_aqi             NUMERIC(10, 2),
    reading_count       BIGINT,
    exceedance_hours    BIGINT,
    pollution_rank      BIGINT
)
LANGUAGE sql
STABLE
AS $$
    WITH windowed AS (
        SELECT
            d.district_id,
            d.code  AS district_code,
            d.name  AS district_name,
            d.is_metro_extension,
            mt.code AS metric_code,
            mt.warn_threshold,
            ca.avg_value,
            ca.max_value,
            ca.reading_count
        FROM smartcity.ca_air_quality_hourly ca
        JOIN smartcity.sensor s       ON s.sensor_id = ca.sensor_id
        JOIN smartcity.sensor_type st ON st.sensor_type_id = s.sensor_type_id
        JOIN smartcity.metric_type mt ON mt.metric_type_id = ca.metric_type_id
        JOIN smartcity.district d     ON d.district_id = s.district_id
        WHERE st.code = 'air_quality'
          AND ca.bucket >= (p_ref_ts - make_interval(hours => GREATEST(p_hours, 1)))
          AND ca.bucket <= p_ref_ts
    ),
    agg AS (
        SELECT
            district_id,
            district_code,
            district_name,
            is_metro_extension,
            ROUND((AVG(avg_value) FILTER (WHERE metric_code = 'pm25'))::numeric, 2) AS avg_pm25,
            ROUND((MAX(max_value) FILTER (WHERE metric_code = 'pm25'))::numeric, 2) AS max_pm25,
            ROUND((AVG(avg_value) FILTER (WHERE metric_code = 'pm10'))::numeric, 2) AS avg_pm10,
            ROUND((AVG(avg_value) FILTER (WHERE metric_code = 'no2'))::numeric, 2)  AS avg_no2,
            ROUND((AVG(avg_value) FILTER (WHERE metric_code = 'o3'))::numeric, 2)   AS avg_o3,
            ROUND((AVG(avg_value) FILTER (WHERE metric_code = 'co'))::numeric, 3)   AS avg_co,
            ROUND((AVG(avg_value) FILTER (WHERE metric_code = 'aqi'))::numeric, 2)  AS avg_aqi,
            ROUND((MAX(max_value) FILTER (WHERE metric_code = 'aqi'))::numeric, 2)  AS max_aqi,
            COALESCE(SUM(reading_count), 0)::bigint                                 AS reading_count,
            COUNT(*) FILTER (
                WHERE warn_threshold IS NOT NULL AND avg_value >= warn_threshold
            )::bigint                                                               AS exceedance_hours
        FROM windowed
        GROUP BY district_id, district_code, district_name, is_metro_extension
    )
    SELECT
        district_id,
        district_code,
        district_name,
        is_metro_extension,
        avg_pm25,
        max_pm25,
        avg_pm10,
        avg_no2,
        avg_o3,
        avg_co,
        avg_aqi,
        max_aqi,
        reading_count,
        exceedance_hours,
        DENSE_RANK() OVER (ORDER BY COALESCE(avg_aqi, avg_pm25, 0) DESC) AS pollution_rank
    FROM agg
    ORDER BY pollution_rank, district_name;
$$;

CREATE OR REPLACE VIEW smartcity.v_q1_polluted_zones_24h AS
SELECT * FROM smartcity.fn_q1_polluted_zones(now(), 24);

-- Q2: True time-weighted SLA sensor availability per district vs snapshot rate
CREATE OR REPLACE FUNCTION smartcity.fn_q2_sensor_availability(
    p_start TIMESTAMPTZ DEFAULT (now() - INTERVAL '30 days'),
    p_end   TIMESTAMPTZ DEFAULT now()
)
RETURNS TABLE (
    district_id                SMALLINT,
    district_code              VARCHAR(32),
    district_name              VARCHAR(100),
    is_metro_extension         BOOLEAN,
    total_sensors              INTEGER,
    snapshot_active_sensors    INTEGER,
    snapshot_availability_pct  NUMERIC(6, 2),
    total_monitored_hours      NUMERIC(12, 2),
    active_hours               NUMERIC(12, 2),
    maintenance_hours          NUMERIC(12, 2),
    out_of_service_hours       NUMERIC(12, 2),
    sla_availability_pct       NUMERIC(6, 2)
)
LANGUAGE sql
STABLE
AS $$
    WITH snap AS (
        SELECT
            s.district_id,
            COUNT(*)::integer AS total_sensors,
            COUNT(*) FILTER (
                WHERE EXISTS (
                    SELECT 1
                      FROM smartcity.sensor_status_history sh
                     WHERE sh.sensor_id = s.sensor_id
                       AND sh.ended_at IS NULL
                       AND sh.status = 'active'
                )
            )::integer AS snapshot_active_sensors
        FROM smartcity.sensor s
        WHERE s.installed_at <= p_end
          AND (s.retired_at IS NULL OR s.retired_at > p_start)
        GROUP BY s.district_id
    ),
    intervals AS (
        SELECT
            s.district_id,
            h.status,
            GREATEST(
                0.0,
                EXTRACT(
                    EPOCH FROM (
                        LEAST(COALESCE(h.ended_at, p_end), COALESCE(s.retired_at, p_end), p_end)
                        - GREATEST(h.started_at, s.installed_at, p_start)
                    )
                ) / 3600.0
            ) AS overlap_hours
        FROM smartcity.sensor s
        JOIN smartcity.sensor_status_history h ON h.sensor_id = s.sensor_id
        WHERE h.started_at < p_end
          AND COALESCE(h.ended_at, 'infinity'::timestamptz) > p_start
          AND s.installed_at < p_end
          AND COALESCE(s.retired_at, 'infinity'::timestamptz) > p_start
    ),
    durations AS (
        SELECT
            district_id,
            SUM(overlap_hours)                                              AS total_hours,
            SUM(overlap_hours) FILTER (WHERE status = 'active')             AS active_hours,
            SUM(overlap_hours) FILTER (WHERE status = 'maintenance')        AS maintenance_hours,
            SUM(overlap_hours) FILTER (WHERE status = 'out_of_service')     AS out_of_service_hours
        FROM intervals
        GROUP BY district_id
    )
    SELECT
        d.district_id,
        d.code                                                              AS district_code,
        d.name                                                              AS district_name,
        d.is_metro_extension,
        COALESCE(sn.total_sensors, 0)                                       AS total_sensors,
        COALESCE(sn.snapshot_active_sensors, 0)                             AS snapshot_active_sensors,
        ROUND(
            (100.0 * COALESCE(sn.snapshot_active_sensors, 0)
             / NULLIF(sn.total_sensors, 0))::numeric,
            2
        )                                                                   AS snapshot_availability_pct,
        ROUND(COALESCE(du.total_hours, 0)::numeric, 2)                      AS total_monitored_hours,
        ROUND(COALESCE(du.active_hours, 0)::numeric, 2)                     AS active_hours,
        ROUND(COALESCE(du.maintenance_hours, 0)::numeric, 2)                AS maintenance_hours,
        ROUND(COALESCE(du.out_of_service_hours, 0)::numeric, 2)             AS out_of_service_hours,
        ROUND(
            (100.0 * COALESCE(du.active_hours, 0)
             / NULLIF(du.total_hours, 0))::numeric,
            2
        )                                                                   AS sla_availability_pct
    FROM smartcity.district d
    LEFT JOIN snap sn      ON sn.district_id = d.district_id
    LEFT JOIN durations du ON du.district_id = d.district_id
    ORDER BY sla_availability_pct DESC NULLS LAST, d.name;
$$;

CREATE OR REPLACE VIEW smartcity.v_q2_sensor_availability_30d AS
SELECT * FROM smartcity.fn_q2_sensor_availability(now() - INTERVAL '30 days', now());

-- Q3: Most engaged eco-citizens (strictly pseudonymized, consented only)
CREATE OR REPLACE VIEW smartcity.v_q3_top_eco_citizens AS
SELECT
    DENSE_RANK() OVER (
        ORDER BY total_co2_saved_kg DESC, total_engagement_score DESC
    ) AS engagement_rank,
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
FROM smartcity.v_citizen_engagement_score
ORDER BY engagement_rank, analytic_pseudonym;

-- Q4: Predictive interventions in the Africa/Tunis calendar month of p_ref_ts
CREATE OR REPLACE FUNCTION smartcity.fn_q4_predictive_interventions(
    p_ref_ts TIMESTAMPTZ DEFAULT now()
)
RETURNS TABLE (
    month_start_tunis            TIMESTAMP,
    month_end_tunis              TIMESTAMP,
    predictive_count             BIGINT,
    validated_count              BIGINT,
    total_actual_cost_tnd        NUMERIC(14, 2),
    total_curative_ref_cost_tnd  NUMERIC(14, 2),
    total_savings_tnd            NUMERIC(14, 2),
    total_co2_impact_kg          NUMERIC(14, 3),
    total_curative_co2_ref_kg    NUMERIC(14, 3),
    total_co2_saved_kg           NUMERIC(14, 3),
    avg_savings_pct              NUMERIC(6, 2)
)
LANGUAGE sql
STABLE
AS $$
    WITH bounds AS (
        SELECT
            date_trunc('month', p_ref_ts AT TIME ZONE 'Africa/Tunis')                     AS m_start_local,
            date_trunc('month', p_ref_ts AT TIME ZONE 'Africa/Tunis') + INTERVAL '1 month' AS m_end_local
    )
    SELECT
        b.m_start_local                                                                 AS month_start_tunis,
        b.m_end_local                                                                   AS month_end_tunis,
        COUNT(ve.intervention_id)::bigint                                               AS predictive_count,
        COUNT(ve.intervention_id) FILTER (WHERE ve.status = 'validated')::bigint        AS validated_count,
        COALESCE(SUM(ve.cost_tnd), 0)::numeric(14, 2)                                   AS total_actual_cost_tnd,
        COALESCE(SUM(ve.curative_ref_cost_tnd), 0)::numeric(14, 2)                      AS total_curative_ref_cost_tnd,
        COALESCE(SUM(ve.savings_tnd), 0)::numeric(14, 2)                                AS total_savings_tnd,
        COALESCE(SUM(ve.co2_impact_kg), 0)::numeric(14, 3)                              AS total_co2_impact_kg,
        COALESCE(SUM(ve.curative_ref_co2_kg), 0)::numeric(14, 3)                        AS total_curative_co2_ref_kg,
        COALESCE(SUM(ve.co2_saved_kg), 0)::numeric(14, 3)                               AS total_co2_saved_kg,
        ROUND(
            (100.0 * SUM(ve.savings_tnd) / NULLIF(SUM(ve.curative_ref_cost_tnd), 0))::numeric,
            2
        )                                                                               AS avg_savings_pct
    FROM bounds b
    LEFT JOIN smartcity.v_intervention_enriched ve
           ON ve.nature = 'predictive'
          AND ve.status <> 'cancelled'
          AND ve.started_at >= (b.m_start_local AT TIME ZONE 'Africa/Tunis')
          AND ve.started_at <  (b.m_end_local   AT TIME ZONE 'Africa/Tunis')
    GROUP BY b.m_start_local, b.m_end_local;
$$;

CREATE OR REPLACE VIEW smartcity.v_q4_predictive_interventions_current_month AS
SELECT * FROM smartcity.fn_q4_predictive_interventions(now());

CREATE OR REPLACE VIEW smartcity.v_q4_predictive_interventions_monthly AS
SELECT
    date_trunc('month', started_at_tunis)                                 AS month_start_tunis,
    COUNT(*)::bigint                                                      AS predictive_count,
    COUNT(*) FILTER (WHERE status = 'validated')::bigint                  AS validated_count,
    SUM(cost_tnd)::numeric(14, 2)                                         AS total_actual_cost_tnd,
    SUM(curative_ref_cost_tnd)::numeric(14, 2)                            AS total_curative_ref_cost_tnd,
    SUM(savings_tnd)::numeric(14, 2)                                      AS total_savings_tnd,
    SUM(co2_saved_kg)::numeric(14, 3)                                     AS total_co2_saved_kg,
    ROUND((100.0 * SUM(savings_tnd) / NULLIF(SUM(curative_ref_cost_tnd), 0))::numeric, 2)
                                                                          AS avg_savings_pct
FROM smartcity.v_intervention_enriched
WHERE nature = 'predictive'
  AND status <> 'cancelled'
GROUP BY date_trunc('month', started_at_tunis)
ORDER BY month_start_tunis DESC;

-- Q5a: Autonomous vehicle trips ranked by CO2 reduction (absolute kg & efficiency g/km)
CREATE OR REPLACE VIEW smartcity.v_q5_top_co2_trips AS
SELECT
    DENSE_RANK() OVER (ORDER BY co2_saved_kg DESC, distance_km DESC)       AS rank_total_co2,
    DENSE_RANK() OVER (ORDER BY co2_saved_g_per_km DESC, co2_saved_kg DESC) AS rank_efficiency_g_km,
    trip_id,
    vehicle_id,
    license_plate,
    vehicle_type_code,
    vehicle_type_label,
    energy_type_code,
    energy_type_label,
    is_renewable,
    origin_station_id,
    origin_station_code,
    origin_station_name,
    origin_district_name,
    destination_station_id,
    destination_station_code,
    destination_station_name,
    destination_district_name,
    corridor_code,
    corridor_label,
    departed_at,
    arrived_at,
    duration_seconds,
    distance_km,
    energy_consumed_kwh,
    total_passengers,
    emission_factor_year,
    vehicle_g_co2_per_km,
    baseline_g_co2_per_km,
    actual_co2_kg,
    baseline_co2_kg,
    co2_saved_kg,
    co2_saved_g_per_km,
    co2_saved_per_passenger_kg
FROM smartcity.v_vehicle_trip_enriched
ORDER BY rank_total_co2, departed_at DESC;

-- Q5b: Autonomous corridors ranked by aggregate CO2 saved
CREATE OR REPLACE VIEW smartcity.v_q5_top_co2_corridors AS
WITH agg AS (
    SELECT
        origin_station_id,
        origin_station_code,
        origin_station_name,
        origin_district_id,
        origin_district_code,
        origin_district_name,
        destination_station_id,
        destination_station_code,
        destination_station_name,
        destination_district_id,
        destination_district_code,
        destination_district_name,
        corridor_code,
        corridor_label,
        COUNT(*)::integer                             AS trip_count,
        ROUND(SUM(distance_km)::numeric, 2)           AS total_distance_km,
        SUM(total_passengers)::integer                AS total_passengers,
        ROUND(SUM(energy_consumed_kwh)::numeric, 2)   AS total_energy_kwh,
        ROUND(SUM(actual_co2_kg)::numeric, 3)         AS total_actual_co2_kg,
        ROUND(SUM(baseline_co2_kg)::numeric, 3)       AS total_baseline_co2_kg,
        ROUND(SUM(co2_saved_kg)::numeric, 3)          AS total_co2_saved_kg,
        ROUND(AVG(co2_saved_g_per_km)::numeric, 2)    AS avg_co2_saved_g_per_km,
        ROUND(AVG(co2_saved_kg)::numeric, 4)          AS avg_co2_saved_per_trip_kg
    FROM smartcity.v_vehicle_trip_enriched
    GROUP BY
        origin_station_id, origin_station_code, origin_station_name,
        origin_district_id, origin_district_code, origin_district_name,
        destination_station_id, destination_station_code, destination_station_name,
        destination_district_id, destination_district_code, destination_district_name,
        corridor_code, corridor_label
)
SELECT
    DENSE_RANK() OVER (ORDER BY total_co2_saved_kg DESC) AS corridor_rank,
    *
FROM agg
ORDER BY corridor_rank, corridor_code;
