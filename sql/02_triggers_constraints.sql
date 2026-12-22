-- =============================================================================
-- Neo-Sousse 2030 — 02_triggers_constraints.sql
-- Purpose : Cross-row, cross-table, and temporal business integrity triggers.
-- Safe to re-run (CREATE OR REPLACE FUNCTION + DROP/CREATE TRIGGER).
-- =============================================================================

-- -----------------------------------------------------------------------------
-- 1. Dual-technician rule (DEFERRABLE INITIALLY DEFERRED)
--    Every non-cancelled intervention must have >= 1 'performer' AND >= 1
--    'validator'. Because PK(intervention_id, technician_id) prevents duplicate
--    rows for the same technician, this guarantees >= 2 distinct technicians.
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION smartcity.fn_check_intervention_technicians()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_intervention_id UUID;
    v_status          VARCHAR(25);
    v_performers      INTEGER;
    v_validators      INTEGER;
    v_ids             UUID[];
BEGIN
    IF TG_TABLE_NAME = 'intervention' THEN
        v_ids := ARRAY[NEW.intervention_id];
    ELSIF TG_OP = 'DELETE' THEN
        v_ids := ARRAY[OLD.intervention_id];
    ELSIF TG_OP = 'UPDATE' AND OLD.intervention_id IS DISTINCT FROM NEW.intervention_id THEN
        v_ids := ARRAY[OLD.intervention_id, NEW.intervention_id];
    ELSE
        v_ids := ARRAY[NEW.intervention_id];
    END IF;

    FOREACH v_intervention_id IN ARRAY v_ids LOOP
        SELECT status
          INTO v_status
          FROM smartcity.intervention
         WHERE intervention_id = v_intervention_id;

        -- Skip if intervention was deleted (e.g. ON DELETE CASCADE) or cancelled.
        IF NOT FOUND OR v_status = 'cancelled' THEN
            CONTINUE;
        END IF;

        SELECT
            COUNT(*) FILTER (WHERE role = 'performer'),
            COUNT(*) FILTER (WHERE role = 'validator')
          INTO v_performers, v_validators
          FROM smartcity.intervention_technician
         WHERE intervention_id = v_intervention_id;

        IF v_performers < 1 OR v_validators < 1 THEN
            RAISE EXCEPTION
                'Intervention % (status=%) requires >= 1 performer and >= 1 validator (distinct technicians); found performers=%, validators=%.',
                v_intervention_id, v_status, v_performers, v_validators
                USING ERRCODE = 'check_violation';
        END IF;
    END LOOP;

    RETURN NULL;
END;
$$;

DROP TRIGGER IF EXISTS trg_check_intervention_technicians_i ON smartcity.intervention;
CREATE CONSTRAINT TRIGGER trg_check_intervention_technicians_i
    AFTER INSERT OR UPDATE OF status ON smartcity.intervention
    DEFERRABLE INITIALLY DEFERRED
    FOR EACH ROW
    EXECUTE FUNCTION smartcity.fn_check_intervention_technicians();

DROP TRIGGER IF EXISTS trg_check_intervention_technicians_it ON smartcity.intervention_technician;
CREATE CONSTRAINT TRIGGER trg_check_intervention_technicians_it
    AFTER INSERT OR UPDATE OR DELETE ON smartcity.intervention_technician
    DEFERRABLE INITIALLY DEFERRED
    FOR EACH ROW
    EXECUTE FUNCTION smartcity.fn_check_intervention_technicians();

-- -----------------------------------------------------------------------------
-- 2. Technician certification validity on intervention date (Africa/Tunis)
--    Assigned technician must hold >= 1 valid certification on started_at date.
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION smartcity.fn_check_technician_certification()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_started_at  TIMESTAMPTZ;
    v_local_date  DATE;
    v_has_cert    BOOLEAN;
BEGIN
    SELECT started_at
      INTO v_started_at
      FROM smartcity.intervention
     WHERE intervention_id = NEW.intervention_id;

    IF NOT FOUND THEN
        RETURN NEW;
    END IF;

    v_local_date := (v_started_at AT TIME ZONE 'Africa/Tunis')::date;

    SELECT EXISTS (
        SELECT 1
          FROM smartcity.technician_certification tc
         WHERE tc.technician_id = NEW.technician_id
           AND tc.issued_at <= v_local_date
           AND tc.expires_at >= v_local_date
    ) INTO v_has_cert;

    IF NOT v_has_cert THEN
        RAISE EXCEPTION
            'Technician % has no valid certification on intervention date % (Africa/Tunis) for intervention %.',
            NEW.technician_id, v_local_date, NEW.intervention_id
            USING ERRCODE = 'check_violation';
    END IF;

    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_check_technician_certification ON smartcity.intervention_technician;
CREATE TRIGGER trg_check_technician_certification
    BEFORE INSERT OR UPDATE OF intervention_id, technician_id
    ON smartcity.intervention_technician
    FOR EACH ROW
    EXECUTE FUNCTION smartcity.fn_check_technician_certification();

-- Also guard against moving intervention.started_at outside existing technicians' certs.
CREATE OR REPLACE FUNCTION smartcity.fn_check_intervention_date_certs()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_local_date   DATE := (NEW.started_at AT TIME ZONE 'Africa/Tunis')::date;
    v_invalid_tech UUID;
BEGIN
    SELECT it.technician_id
      INTO v_invalid_tech
      FROM smartcity.intervention_technician it
     WHERE it.intervention_id = NEW.intervention_id
       AND NOT EXISTS (
           SELECT 1
             FROM smartcity.technician_certification tc
            WHERE tc.technician_id = it.technician_id
              AND tc.issued_at <= v_local_date
              AND tc.expires_at >= v_local_date
       )
     LIMIT 1;

    IF v_invalid_tech IS NOT NULL THEN
        RAISE EXCEPTION
            'Cannot update intervention % started_at to %: assigned technician % lacks a valid certification on that date.',
            NEW.intervention_id, v_local_date, v_invalid_tech
            USING ERRCODE = 'check_violation';
    END IF;

    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_check_intervention_date_certs ON smartcity.intervention;
CREATE TRIGGER trg_check_intervention_date_certs
    BEFORE UPDATE OF started_at ON smartcity.intervention
    FOR EACH ROW
    EXECUTE FUNCTION smartcity.fn_check_intervention_date_certs();

-- -----------------------------------------------------------------------------
-- 3. Sensor / Metric Type Compatibility (keeps sensor_reading strictly BCNF)
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION smartcity.fn_check_sensor_reading_metric_compat()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_sensor_type_id SMALLINT;
    v_metric_type_st SMALLINT;
BEGIN
    SELECT sensor_type_id INTO v_sensor_type_id
      FROM smartcity.sensor
     WHERE sensor_id = NEW.sensor_id;

    SELECT sensor_type_id INTO v_metric_type_st
      FROM smartcity.metric_type
     WHERE metric_type_id = NEW.metric_type_id;

    IF v_sensor_type_id IS DISTINCT FROM v_metric_type_st THEN
        RAISE EXCEPTION
            'Metric type % (sensor_type_id=%) is incompatible with sensor % (sensor_type_id=%).',
            NEW.metric_type_id, v_metric_type_st, NEW.sensor_id, v_sensor_type_id
            USING ERRCODE = 'check_violation';
    END IF;

    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_check_sensor_reading_metric_compat ON smartcity.sensor_reading;
CREATE TRIGGER trg_check_sensor_reading_metric_compat
    BEFORE INSERT OR UPDATE OF sensor_id, metric_type_id
    ON smartcity.sensor_reading
    FOR EACH ROW
    EXECUTE FUNCTION smartcity.fn_check_sensor_reading_metric_compat();

-- -----------------------------------------------------------------------------
-- 4. Consultation participation timestamp inside [opens_at, closes_at]
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION smartcity.fn_check_participation_window()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_opens_at  TIMESTAMPTZ;
    v_closes_at TIMESTAMPTZ;
BEGIN
    SELECT opens_at, closes_at
      INTO v_opens_at, v_closes_at
      FROM smartcity.consultation
     WHERE consultation_id = NEW.consultation_id;

    IF NEW.participated_at < v_opens_at OR NEW.participated_at > v_closes_at THEN
        RAISE EXCEPTION
            'Participation timestamp % is outside consultation % window [%, %].',
            NEW.participated_at, NEW.consultation_id, v_opens_at, v_closes_at
            USING ERRCODE = 'check_violation';
    END IF;

    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_check_participation_window ON smartcity.consultation_participation;
CREATE TRIGGER trg_check_participation_window
    BEFORE INSERT OR UPDATE OF consultation_id, participated_at
    ON smartcity.consultation_participation
    FOR EACH ROW
    EXECUTE FUNCTION smartcity.fn_check_participation_window();

-- -----------------------------------------------------------------------------
-- 5. maintenance_cost_ref matches sensor_type and Africa/Tunis year of started_at
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION smartcity.fn_check_intervention_cost_ref()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_sensor_type_id SMALLINT;
    v_ref_st_id      SMALLINT;
    v_ref_year       SMALLINT;
    v_local_year     SMALLINT;
BEGIN
    SELECT sensor_type_id INTO v_sensor_type_id
      FROM smartcity.sensor
     WHERE sensor_id = NEW.sensor_id;

    SELECT sensor_type_id, valid_year
      INTO v_ref_st_id, v_ref_year
      FROM smartcity.maintenance_cost_ref
     WHERE cost_ref_id = NEW.cost_ref_id;

    v_local_year := EXTRACT(YEAR FROM (NEW.started_at AT TIME ZONE 'Africa/Tunis'))::smallint;

    IF v_ref_st_id IS DISTINCT FROM v_sensor_type_id OR v_ref_year IS DISTINCT FROM v_local_year THEN
        RAISE EXCEPTION
            'maintenance_cost_ref % (sensor_type_id=%, valid_year=%) does not match intervention sensor (sensor_type_id=%) and Africa/Tunis year (%).',
            NEW.cost_ref_id, v_ref_st_id, v_ref_year, v_sensor_type_id, v_local_year
            USING ERRCODE = 'check_violation';
    END IF;

    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_check_intervention_cost_ref ON smartcity.intervention;
CREATE TRIGGER trg_check_intervention_cost_ref
    BEFORE INSERT OR UPDATE OF sensor_id, cost_ref_id, started_at
    ON smartcity.intervention
    FOR EACH ROW
    EXECUTE FUNCTION smartcity.fn_check_intervention_cost_ref();

-- -----------------------------------------------------------------------------
-- 6. vehicle_trip emission factors match vehicle energy_type & thermal_reference
--    baseline for the Africa/Tunis year of departed_at
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION smartcity.fn_check_trip_emission_factors()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_vehicle_energy_id SMALLINT;
    v_vf_energy_id      SMALLINT;
    v_vf_year           SMALLINT;
    v_bf_energy_code    VARCHAR(30);
    v_bf_year           SMALLINT;
    v_trip_year         SMALLINT;
BEGIN
    SELECT energy_type_id INTO v_vehicle_energy_id
      FROM smartcity.autonomous_vehicle
     WHERE vehicle_id = NEW.vehicle_id;

    SELECT energy_type_id, valid_year
      INTO v_vf_energy_id, v_vf_year
      FROM smartcity.emission_factor
     WHERE factor_id = NEW.vehicle_factor_id;

    SELECT et.code, ef.valid_year
      INTO v_bf_energy_code, v_bf_year
      FROM smartcity.emission_factor ef
      JOIN smartcity.energy_type et ON et.energy_type_id = ef.energy_type_id
     WHERE ef.factor_id = NEW.baseline_factor_id;

    v_trip_year := EXTRACT(YEAR FROM (NEW.departed_at AT TIME ZONE 'Africa/Tunis'))::smallint;

    IF v_vf_energy_id IS DISTINCT FROM v_vehicle_energy_id OR v_vf_year IS DISTINCT FROM v_trip_year THEN
        RAISE EXCEPTION
            'vehicle_factor_id % (energy_type_id=%, valid_year=%) does not match vehicle energy_type_id=% and trip year % (Africa/Tunis).',
            NEW.vehicle_factor_id, v_vf_energy_id, v_vf_year, v_vehicle_energy_id, v_trip_year
            USING ERRCODE = 'check_violation';
    END IF;

    IF v_bf_energy_code IS DISTINCT FROM 'thermal_reference' OR v_bf_year IS DISTINCT FROM v_trip_year THEN
        RAISE EXCEPTION
            'baseline_factor_id % (energy_code=%, valid_year=%) must use thermal_reference for trip year % (Africa/Tunis).',
            NEW.baseline_factor_id, v_bf_energy_code, v_bf_year, v_trip_year
            USING ERRCODE = 'check_violation';
    END IF;

    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_check_trip_emission_factors ON smartcity.vehicle_trip;
CREATE TRIGGER trg_check_trip_emission_factors
    BEFORE INSERT OR UPDATE OF vehicle_id, departed_at, vehicle_factor_id, baseline_factor_id
    ON smartcity.vehicle_trip
    FOR EACH ROW
    EXECUTE FUNCTION smartcity.fn_check_trip_emission_factors();

-- -----------------------------------------------------------------------------
-- 7. Initial sensor_status_history row guaranteed (DEFERRABLE INITIALLY DEFERRED)
--    Every inserted sensor must have at least one status history row at COMMIT.
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION smartcity.fn_check_sensor_initial_status()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_sensor_id UUID;
BEGIN
    IF TG_TABLE_NAME = 'sensor' THEN
        v_sensor_id := NEW.sensor_id;
    ELSE
        v_sensor_id := OLD.sensor_id;
    END IF;

    -- Skip if the sensor itself no longer exists (e.g., sensor deletion cascade).
    IF NOT EXISTS (SELECT 1 FROM smartcity.sensor WHERE sensor_id = v_sensor_id) THEN
        RETURN NULL;
    END IF;

    IF NOT EXISTS (
        SELECT 1
          FROM smartcity.sensor_status_history
         WHERE sensor_id = v_sensor_id
    ) THEN
        RAISE EXCEPTION
            'Sensor % must have at least one row in smartcity.sensor_status_history at COMMIT.',
            v_sensor_id
            USING ERRCODE = 'check_violation';
    END IF;

    RETURN NULL;
END;
$$;

DROP TRIGGER IF EXISTS trg_check_sensor_initial_status_s ON smartcity.sensor;
CREATE CONSTRAINT TRIGGER trg_check_sensor_initial_status_s
    AFTER INSERT ON smartcity.sensor
    DEFERRABLE INITIALLY DEFERRED
    FOR EACH ROW
    EXECUTE FUNCTION smartcity.fn_check_sensor_initial_status();

DROP TRIGGER IF EXISTS trg_check_sensor_initial_status_h ON smartcity.sensor_status_history;
CREATE CONSTRAINT TRIGGER trg_check_sensor_initial_status_h
    AFTER DELETE ON smartcity.sensor_status_history
    DEFERRABLE INITIALLY DEFERRED
    FOR EACH ROW
    EXECUTE FUNCTION smartcity.fn_check_sensor_initial_status();
