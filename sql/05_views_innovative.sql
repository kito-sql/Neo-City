-- =============================================================================
-- Neo-Sousse 2030 — 05_views_innovative.sql
-- Purpose : Innovative analytical views I1–I6 (cross-domain insights, anomaly
--           detection, AI validation calibration, MTBF/ROI, composite index).
-- Safe to re-run (CREATE OR REPLACE VIEW).
-- =============================================================================

-- -----------------------------------------------------------------------------
-- I1: Traffic -> Pollution lag correlation (0h, 1h, 2h, 3h) per district
-- -----------------------------------------------------------------------------
CREATE OR REPLACE VIEW smartcity.v_i1_traffic_pollution_lag AS
WITH hourly_district AS (
    SELECT
        s.district_id,
        d.code AS district_code,
        d.name AS district_name,
        ca.bucket,
        AVG(ca.avg_value) FILTER (WHERE mt.code = 'vehicle_flow_h') AS traffic_flow,
        AVG(ca.avg_value) FILTER (WHERE mt.code = 'pm25')           AS pm25,
        AVG(ca.avg_value) FILTER (WHERE mt.code = 'no2')            AS no2
    FROM smartcity.ca_air_quality_hourly ca
    JOIN smartcity.sensor s       ON s.sensor_id = ca.sensor_id
    JOIN smartcity.metric_type mt ON mt.metric_type_id = ca.metric_type_id
    JOIN smartcity.district d     ON d.district_id = s.district_id
    WHERE mt.code IN ('vehicle_flow_h', 'pm25', 'no2')
    GROUP BY s.district_id, d.code, d.name, ca.bucket
),
lagged AS (
    -- Exact wall-clock hourly lag (handles missing hourly buckets accurately)
    SELECT
        p.district_id,
        p.district_code,
        p.district_name,
        lags.lag_hours,
        t.traffic_flow AS lagged_traffic_flow,
        p.pm25,
        p.no2
    FROM hourly_district p
    CROSS JOIN (VALUES (0), (1), (2), (3)) AS lags(lag_hours)
    JOIN hourly_district t
      ON t.district_id = p.district_id
     AND t.bucket = p.bucket - make_interval(hours => lags.lag_hours)
)
SELECT
    district_id,
    district_code,
    district_name,
    lag_hours,
    COUNT(*) FILTER (WHERE lagged_traffic_flow IS NOT NULL AND pm25 IS NOT NULL)::integer
                                                               AS sample_hours,
    ROUND(CORR(pm25, lagged_traffic_flow)::numeric, 4)         AS corr_flow_pm25,
    ROUND(CORR(no2, lagged_traffic_flow)::numeric, 4)          AS corr_flow_no2,
    ROUND(AVG(lagged_traffic_flow)::numeric, 2)                AS avg_traffic_flow,
    ROUND(AVG(pm25)::numeric, 2)                               AS avg_pm25,
    ROUND(AVG(no2)::numeric, 2)                                AS avg_no2
FROM lagged
WHERE lagged_traffic_flow IS NOT NULL
  AND (pm25 IS NOT NULL OR no2 IS NOT NULL)
GROUP BY district_id, district_code, district_name, lag_hours
ORDER BY district_name, lag_hours;

-- -----------------------------------------------------------------------------
-- I2: Maintenance MTBF, MTTR, 30-day recurrence rate & ROI
-- -----------------------------------------------------------------------------
CREATE OR REPLACE VIEW smartcity.v_i2_maintenance_mtbf_roi AS
WITH sequenced AS (
    SELECT
        ve.intervention_id,
        ve.sensor_id,
        ve.sensor_type_code,
        ve.sensor_type_label,
        ve.nature,
        ve.started_at,
        ve.duration_minutes,
        ve.cost_tnd,
        ve.curative_ref_cost_tnd,
        ve.savings_tnd,
        ve.co2_saved_kg,
        EXTRACT(
            EPOCH FROM (
                ve.started_at
                - LAG(ve.started_at) OVER (PARTITION BY ve.sensor_id ORDER BY ve.started_at)
            )
        ) / 3600.0 AS hours_since_prev_intervention,
        LEAD(ve.started_at) OVER (PARTITION BY ve.sensor_id ORDER BY ve.started_at)
                   AS next_intervention_at
    FROM smartcity.v_intervention_enriched ve
    WHERE ve.status <> 'cancelled'
)
SELECT
    sensor_type_code,
    sensor_type_label,
    nature,
    COUNT(*)::integer                                                AS intervention_count,
    ROUND(AVG(hours_since_prev_intervention)::numeric, 2)            AS mtbf_hours,
    ROUND(AVG(duration_minutes)::numeric, 2)                         AS mttr_avg_minutes,
    ROUND(
        (PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY duration_minutes))::numeric,
        2
    )                                                                AS mttr_median_minutes,
    ROUND(
        (100.0 * COUNT(*) FILTER (
            WHERE next_intervention_at IS NOT NULL
              AND next_intervention_at <= started_at + INTERVAL '30 days'
        ) / NULLIF(COUNT(*), 0))::numeric,
        2
    )                                                                AS recurrence_30d_pct,
    ROUND(SUM(cost_tnd)::numeric, 2)                                 AS total_cost_tnd,
    ROUND(SUM(curative_ref_cost_tnd)::numeric, 2)                    AS total_curative_ref_tnd,
    ROUND(SUM(savings_tnd)::numeric, 2)                              AS total_savings_tnd,
    ROUND(SUM(co2_saved_kg)::numeric, 3)                             AS total_co2_saved_kg,
    ROUND(
        (100.0 * SUM(savings_tnd) / NULLIF(SUM(cost_tnd), 0))::numeric,
        2
    )                                                                AS roi_pct
FROM sequenced
GROUP BY sensor_type_code, sensor_type_label, nature
ORDER BY sensor_type_code, nature;

-- -----------------------------------------------------------------------------
-- I3: AI Validation Audit — Confusion Matrix vs Human Validators & Calibration
-- -----------------------------------------------------------------------------
CREATE OR REPLACE VIEW smartcity.v_i3_ai_validation_audit AS
WITH evals AS (
    SELECT
        am.ai_model_id,
        am.name    AS model_name,
        am.version AS model_version,
        am.task_type,
        CASE
            WHEN av.confidence_score < 0.50 THEN '0.00-0.50'
            WHEN av.confidence_score < 0.70 THEN '0.50-0.70'
            WHEN av.confidence_score < 0.85 THEN '0.70-0.85'
            ELSE '0.85-1.00'
        END AS confidence_bucket,
        av.verdict AS ai_verdict,
        av.confidence_score,
        CASE
            WHEN i.status = 'validated' THEN 'approved'
            WHEN i.status = 'rejected'  THEN 'rejected'
            ELSE NULL
        END AS human_verdict
    FROM smartcity.ai_validation av
    JOIN smartcity.ai_model am     ON am.ai_model_id = av.ai_model_id
    JOIN smartcity.intervention i  ON i.intervention_id = av.intervention_id
    WHERE i.status IN ('validated', 'rejected')
)
SELECT
    ai_model_id,
    model_name,
    model_version,
    task_type,
    confidence_bucket,
    COUNT(*)::integer                                                      AS total_evaluations,
    COUNT(*) FILTER (WHERE ai_verdict = 'approved' AND human_verdict = 'approved')::integer
                                                                           AS true_positives,
    COUNT(*) FILTER (WHERE ai_verdict = 'rejected' AND human_verdict = 'rejected')::integer
                                                                           AS true_negatives,
    COUNT(*) FILTER (WHERE ai_verdict = 'approved' AND human_verdict = 'rejected')::integer
                                                                           AS false_positives,
    COUNT(*) FILTER (WHERE ai_verdict = 'rejected' AND human_verdict = 'approved')::integer
                                                                           AS false_negatives,
    COUNT(*) FILTER (WHERE ai_verdict = 'manual_review')::integer          AS manual_review_count,
    ROUND(
        (100.0 * COUNT(*) FILTER (WHERE ai_verdict = human_verdict)
         / NULLIF(COUNT(*) FILTER (WHERE ai_verdict IN ('approved', 'rejected')), 0))::numeric,
        2
    )                                                                      AS agreement_rate_pct,
    ROUND(AVG(confidence_score)::numeric, 4)                               AS avg_confidence
FROM evals
GROUP BY ai_model_id, model_name, model_version, task_type, confidence_bucket
ORDER BY model_name, model_version, confidence_bucket;

-- -----------------------------------------------------------------------------
-- I4: Sensor Anomaly & Stuck/Frozen Detection (rolling 7-day Z-score & stddev=0)
-- -----------------------------------------------------------------------------
CREATE OR REPLACE VIEW smartcity.v_i4_sensor_anomalies AS
WITH rolling AS (
    SELECT
        ca.bucket,
        ca.sensor_id,
        st.code  AS sensor_type_code,
        mt.code  AS metric_code,
        mt.unit,
        d.district_id,
        d.code   AS district_code,
        d.name   AS district_name,
        ca.avg_value,
        ca.min_value,
        ca.max_value,
        ca.reading_count,
        AVG(ca.avg_value) OVER w        AS rolling_mean,
        STDDEV_POP(ca.avg_value) OVER w AS rolling_stddev,
        COUNT(*) OVER w                 AS rolling_samples
    FROM smartcity.ca_air_quality_hourly ca
    JOIN smartcity.sensor s       ON s.sensor_id = ca.sensor_id
    JOIN smartcity.sensor_type st ON st.sensor_type_id = s.sensor_type_id
    JOIN smartcity.metric_type mt ON mt.metric_type_id = ca.metric_type_id
    JOIN smartcity.district d     ON d.district_id = s.district_id
    WHERE ca.bucket >= (now() - INTERVAL '90 days')
    WINDOW w AS (
        PARTITION BY ca.sensor_id, ca.metric_type_id
        ORDER BY ca.bucket
        RANGE BETWEEN INTERVAL '7 days' PRECEDING AND INTERVAL '1 hour' PRECEDING
    )
),
classified AS (
    SELECT
        bucket,
        sensor_id,
        sensor_type_code,
        metric_code,
        unit,
        district_id,
        district_code,
        district_name,
        ROUND(avg_value::numeric, 3)      AS value,
        ROUND(rolling_mean::numeric, 3)   AS rolling_mean,
        ROUND(rolling_stddev::numeric, 4) AS rolling_stddev,
        CASE
            WHEN rolling_stddev IS NOT NULL AND rolling_stddev > 0
            THEN ROUND(((avg_value - rolling_mean) / rolling_stddev)::numeric, 3)
            ELSE NULL
        END AS z_score,
        rolling_samples::integer,
        CASE
            WHEN rolling_samples >= 12
                 AND COALESCE(rolling_stddev, 0) < 1e-9
                 AND ABS(avg_value - rolling_mean) < 1e-9
                 AND ABS(max_value - min_value) < 1e-9
            THEN 'frozen_sensor'
            WHEN rolling_samples >= 12
                 AND rolling_stddev > 0
                 AND (avg_value - rolling_mean) / rolling_stddev > 3.0
            THEN 'high_spike'
            WHEN rolling_samples >= 12
                 AND rolling_stddev > 0
                 AND (avg_value - rolling_mean) / rolling_stddev < -3.0
            THEN 'low_spike'
            ELSE NULL
        END AS anomaly_type
    FROM rolling
)
SELECT *
FROM classified
WHERE anomaly_type IS NOT NULL
ORDER BY bucket DESC, ABS(COALESCE(z_score, 0)) DESC;

-- -----------------------------------------------------------------------------
-- I5: Eco-Mobility Corridor Prioritization
--     Cross-domain synthesis: Air Pollution (Q1 7d) x CO2 Efficiency (Q5) x
--     Citizen Low-Carbon Mobility Preference Demand
-- -----------------------------------------------------------------------------
CREATE OR REPLACE VIEW smartcity.v_i5_corridor_prioritization AS
WITH district_pollution AS (
    SELECT
        district_id,
        COALESCE(avg_aqi, avg_pm25, 0)::numeric AS pollution_metric
    FROM smartcity.fn_q1_polluted_zones(now(), 168)
),
district_demand AS (
    SELECT
        c.district_id,
        COUNT(cmp.mobility_type_id) FILTER (WHERE mt.is_low_carbon)::numeric
            / NULLIF(COUNT(DISTINCT c.citizen_id), 0) AS low_carbon_prefs_per_citizen
    FROM smartcity.citizen c
    LEFT JOIN smartcity.citizen_mobility_preference cmp ON cmp.citizen_id = c.citizen_id
    LEFT JOIN smartcity.mobility_type mt                ON mt.mobility_type_id = cmp.mobility_type_id
    WHERE c.data_consent = TRUE
    GROUP BY c.district_id
),
corridor_raw AS (
    SELECT
        co.corridor_rank,
        co.corridor_code,
        co.corridor_label,
        co.origin_district_id,
        co.origin_district_name,
        co.destination_district_id,
        co.destination_district_name,
        co.trip_count,
        co.total_passengers,
        co.total_co2_saved_kg,
        co.avg_co2_saved_g_per_km,
        ROUND(
            ((COALESCE(po.pollution_metric, 0) + COALESCE(pd.pollution_metric, 0)) / 2.0)::numeric,
            2
        ) AS corridor_pollution_score_raw,
        ROUND(
            ((COALESCE(dmo.low_carbon_prefs_per_citizen, 0)
              + COALESCE(dmd.low_carbon_prefs_per_citizen, 0)) / 2.0)::numeric,
            3
        ) AS citizen_demand_raw
    FROM smartcity.v_q5_top_co2_corridors co
    LEFT JOIN district_pollution po ON po.district_id = co.origin_district_id
    LEFT JOIN district_pollution pd ON pd.district_id = co.destination_district_id
    LEFT JOIN district_demand dmo   ON dmo.district_id = co.origin_district_id
    LEFT JOIN district_demand dmd   ON dmd.district_id = co.destination_district_id
),
norm AS (
    SELECT
        *,
        ROUND((PERCENT_RANK() OVER (ORDER BY corridor_pollution_score_raw) * 100.0)::numeric, 2)
            AS norm_pollution,
        ROUND((PERCENT_RANK() OVER (ORDER BY avg_co2_saved_g_per_km, total_co2_saved_kg) * 100.0)::numeric, 2)
            AS norm_co2_efficiency,
        ROUND((PERCENT_RANK() OVER (ORDER BY citizen_demand_raw) * 100.0)::numeric, 2)
            AS norm_citizen_demand
    FROM corridor_raw
)
SELECT
    DENSE_RANK() OVER (
        ORDER BY (0.40 * norm_pollution + 0.35 * norm_co2_efficiency + 0.25 * norm_citizen_demand) DESC
    ) AS priority_rank,
    corridor_code,
    corridor_label,
    origin_district_name,
    destination_district_name,
    trip_count,
    total_passengers,
    total_co2_saved_kg,
    avg_co2_saved_g_per_km,
    corridor_pollution_score_raw,
    citizen_demand_raw,
    norm_pollution,
    norm_co2_efficiency,
    norm_citizen_demand,
    ROUND((0.40 * norm_pollution + 0.35 * norm_co2_efficiency + 0.25 * norm_citizen_demand)::numeric, 2)
        AS priority_score
FROM norm
ORDER BY priority_rank, corridor_code;

-- -----------------------------------------------------------------------------
-- I6: Composite Neo-Sousse District Sustainability Index (0–100)
-- Note: Cross-district trips credit both endpoint districts (same-district trips
--       counted once); each of the 5 normalized pillars is weighted equally (20%).
-- -----------------------------------------------------------------------------
CREATE OR REPLACE VIEW smartcity.v_i6_district_sustainability_index AS
WITH air AS (
    SELECT district_id, COALESCE(avg_aqi, avg_pm25, 0)::numeric AS avg_pollution
    FROM smartcity.fn_q1_polluted_zones(now(), 168)
),
uptime AS (
    SELECT district_id, COALESCE(sla_availability_pct, 0)::numeric AS sla_availability_pct
    FROM smartcity.fn_q2_sensor_availability(now() - INTERVAL '30 days', now())
),
maint AS (
    SELECT
        district_id,
        ROUND(
            (100.0 * COUNT(*) FILTER (WHERE nature = 'predictive')
             / NULLIF(COUNT(*), 0))::numeric,
            2
        ) AS predictive_share_pct
    FROM smartcity.v_intervention_enriched
    WHERE status <> 'cancelled'
    GROUP BY district_id
),
fleet AS (
    SELECT
        d.district_id,
        COALESCE(SUM(te.co2_saved_kg), 0)::numeric(14, 3) AS fleet_co2_saved_kg
    FROM smartcity.district d
    LEFT JOIN smartcity.v_vehicle_trip_enriched te
           ON te.origin_district_id = d.district_id
           OR te.destination_district_id = d.district_id
    GROUP BY d.district_id
),
citizens AS (
    SELECT
        district_id,
        ROUND(AVG(total_engagement_score)::numeric, 2) AS avg_citizen_score,
        ROUND(SUM(total_co2_saved_kg)::numeric, 3)     AS citizen_co2_saved_kg
    FROM smartcity.v_citizen_engagement_score
    GROUP BY district_id
),
base AS (
    SELECT
        d.district_id,
        d.code                                          AS district_code,
        d.name                                          AS district_name,
        d.is_metro_extension,
        COALESCE(a.avg_pollution, 0)                    AS avg_pollution,
        COALESCE(u.sla_availability_pct, 0)             AS sla_availability_pct,
        COALESCE(m.predictive_share_pct, 0)             AS predictive_share_pct,
        COALESCE(f.fleet_co2_saved_kg, 0)               AS fleet_co2_saved_kg,
        COALESCE(c.avg_citizen_score, 0)                AS avg_citizen_score,
        COALESCE(c.citizen_co2_saved_kg, 0)             AS citizen_co2_saved_kg
    FROM smartcity.district d
    LEFT JOIN air a      ON a.district_id = d.district_id
    LEFT JOIN uptime u   ON u.district_id = d.district_id
    LEFT JOIN maint m    ON m.district_id = d.district_id
    LEFT JOIN fleet f    ON f.district_id = d.district_id
    LEFT JOIN citizens c ON c.district_id = d.district_id
),
scored AS (
    SELECT
        *,
        ROUND(((1.0 - PERCENT_RANK() OVER (ORDER BY avg_pollution)) * 100.0)::numeric, 2)
            AS air_quality_score,
        ROUND((PERCENT_RANK() OVER (ORDER BY sla_availability_pct) * 100.0)::numeric, 2)
            AS sensor_uptime_score,
        ROUND((PERCENT_RANK() OVER (ORDER BY predictive_share_pct) * 100.0)::numeric, 2)
            AS predictive_maintenance_score,
        ROUND((PERCENT_RANK() OVER (ORDER BY fleet_co2_saved_kg) * 100.0)::numeric, 2)
            AS fleet_co2_score,
        ROUND((PERCENT_RANK() OVER (ORDER BY avg_citizen_score) * 100.0)::numeric, 2)
            AS citizen_engagement_score
    FROM base
)
SELECT
    DENSE_RANK() OVER (
        ORDER BY (
            air_quality_score
            + sensor_uptime_score
            + predictive_maintenance_score
            + fleet_co2_score
            + citizen_engagement_score
        ) / 5.0 DESC
    ) AS sustainability_rank,
    district_id,
    district_code,
    district_name,
    is_metro_extension,
    avg_pollution,
    sla_availability_pct,
    predictive_share_pct,
    fleet_co2_saved_kg,
    avg_citizen_score,
    citizen_co2_saved_kg,
    air_quality_score,
    sensor_uptime_score,
    predictive_maintenance_score,
    fleet_co2_score,
    citizen_engagement_score,
    ROUND((
        (air_quality_score
         + sensor_uptime_score
         + predictive_maintenance_score
         + fleet_co2_score
         + citizen_engagement_score) / 5.0
    )::numeric, 2) AS sustainability_index
FROM scored
ORDER BY sustainability_rank, district_name;
