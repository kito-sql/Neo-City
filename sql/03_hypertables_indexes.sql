-- =============================================================================
-- Neo-Sousse 2030 — 03_hypertables_indexes.sql
-- Purpose : Convert time-series tables to TimescaleDB hypertables, configure
--           compression policies, and create targeted B-Tree / partial indexes.
-- Safe to re-run (if_not_exists => TRUE / CREATE INDEX IF NOT EXISTS).
-- =============================================================================

-- -----------------------------------------------------------------------------
-- 1. TimescaleDB Hypertables
-- -----------------------------------------------------------------------------
SELECT create_hypertable(
    'smartcity.sensor_reading',
    by_range('ts', INTERVAL '7 days'),
    if_not_exists => TRUE
);

SELECT create_hypertable(
    'smartcity.vehicle_position',
    by_range('ts', INTERVAL '1 day'),
    if_not_exists => TRUE
);

-- -----------------------------------------------------------------------------
-- 2. Compression settings & policies (TimescaleDB 2.19.x + PG16)
--    Note: Compressed chunks older than 30 days reduce storage and accelerate
--    historical scans. Compatibility with outgoing FKs and row-level triggers
--    is validated against the live TimescaleDB 2.19.3-pg16 container.
-- -----------------------------------------------------------------------------
ALTER TABLE smartcity.sensor_reading SET (
    timescaledb.compress,
    timescaledb.compress_segmentby = 'sensor_id, metric_type_id',
    timescaledb.compress_orderby   = 'ts DESC'
);

SELECT add_compression_policy(
    'smartcity.sensor_reading',
    compress_after => INTERVAL '30 days',
    if_not_exists  => TRUE
);

ALTER TABLE smartcity.vehicle_position SET (
    timescaledb.compress,
    timescaledb.compress_segmentby = 'vehicle_id',
    timescaledb.compress_orderby   = 'ts DESC'
);

SELECT add_compression_policy(
    'smartcity.vehicle_position',
    compress_after => INTERVAL '30 days',
    if_not_exists  => TRUE
);

-- -----------------------------------------------------------------------------
-- 3. Targeted B-Tree & Partial Indexes
-- -----------------------------------------------------------------------------

-- Territory & sensors
CREATE INDEX IF NOT EXISTS idx_urban_station_district
    ON smartcity.urban_station (district_id);

CREATE INDEX IF NOT EXISTS idx_metric_type_sensor_type
    ON smartcity.metric_type (sensor_type_id);

CREATE INDEX IF NOT EXISTS idx_sensor_district_type
    ON smartcity.sensor (district_id, sensor_type_id);

CREATE INDEX IF NOT EXISTS idx_sensor_owner
    ON smartcity.sensor (owner_id);

CREATE INDEX IF NOT EXISTS idx_sensor_status_history_sensor_started
    ON smartcity.sensor_status_history (sensor_id, started_at DESC);

CREATE INDEX IF NOT EXISTS idx_sensor_status_history_window
    ON smartcity.sensor_status_history (status, started_at, ended_at);

-- Hypertable secondary indexes
CREATE INDEX IF NOT EXISTS idx_sensor_reading_metric_ts
    ON smartcity.sensor_reading (metric_type_id, ts DESC);

CREATE INDEX IF NOT EXISTS idx_sensor_reading_ts_sensor
    ON smartcity.sensor_reading (ts DESC, sensor_id);

CREATE INDEX IF NOT EXISTS idx_vehicle_position_ts
    ON smartcity.vehicle_position (ts DESC);

-- Maintenance, certifications & AI validation
CREATE INDEX IF NOT EXISTS idx_cert_body_specialty
    ON smartcity.certification_body (specialty_id);

CREATE INDEX IF NOT EXISTS idx_tech_cert_lookup
    ON smartcity.technician_certification (technician_id, issued_at, expires_at);

CREATE INDEX IF NOT EXISTS idx_intervention_sensor_started
    ON smartcity.intervention (sensor_id, started_at DESC);

CREATE INDEX IF NOT EXISTS idx_intervention_predictive_started
    ON smartcity.intervention (started_at DESC)
    WHERE nature = 'predictive';

CREATE INDEX IF NOT EXISTS idx_intervention_cost_ref
    ON smartcity.intervention (cost_ref_id);

CREATE INDEX IF NOT EXISTS idx_intervention_technician_tech
    ON smartcity.intervention_technician (technician_id, role);

CREATE INDEX IF NOT EXISTS idx_ai_validation_intervention
    ON smartcity.ai_validation (intervention_id, evaluated_at DESC);

CREATE INDEX IF NOT EXISTS idx_ai_validation_model
    ON smartcity.ai_validation (ai_model_id);

-- Citizens & consultations
CREATE INDEX IF NOT EXISTS idx_citizen_district
    ON smartcity.citizen (district_id);

CREATE INDEX IF NOT EXISTS idx_consultation_district
    ON smartcity.consultation (district_id);

CREATE INDEX IF NOT EXISTS idx_participation_consultation_at
    ON smartcity.consultation_participation (consultation_id, participated_at DESC);

CREATE INDEX IF NOT EXISTS idx_eco_action_citizen_performed
    ON smartcity.citizen_eco_action (citizen_id, performed_at DESC);

CREATE INDEX IF NOT EXISTS idx_eco_action_performed
    ON smartcity.citizen_eco_action (performed_at DESC);

-- Autonomous vehicles & trips
CREATE INDEX IF NOT EXISTS idx_vehicle_trip_departed
    ON smartcity.vehicle_trip (departed_at DESC);

CREATE INDEX IF NOT EXISTS idx_vehicle_trip_corridor
    ON smartcity.vehicle_trip (origin_station_id, destination_station_id);

CREATE INDEX IF NOT EXISTS idx_vehicle_trip_vehicle
    ON smartcity.vehicle_trip (vehicle_id, departed_at DESC);

-- Ops schema
CREATE INDEX IF NOT EXISTS idx_etl_reject_run_rule
    ON ops.etl_reject (etl_run_id, rule_code);

CREATE INDEX IF NOT EXISTS idx_periodic_report_type_gen
    ON ops.periodic_report (report_type, generated_at DESC);
