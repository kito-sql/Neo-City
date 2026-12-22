-- =============================================================================
-- Neo-Sousse 2030 — 06_roles_rbac.sql
-- Purpose : RBAC least-privilege roles & dev login users (INPDP / Law 2004-63).
-- Security: DEV-ONLY passwords matching .env.example / .env. Rotate before any
--           non-local deployment. Direct SELECT on smartcity.citizen is
--           strictly REVOKED from role_analyst and role_dashboard so they can
--           only read pseudonymized analytical views.
-- Safe to re-run (idempotent).
-- =============================================================================

-- -----------------------------------------------------------------------------
-- 1. Create group roles (NOLOGIN)
-- -----------------------------------------------------------------------------
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'role_admin') THEN
        CREATE ROLE role_admin NOLOGIN;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'role_etl') THEN
        CREATE ROLE role_etl NOLOGIN;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'role_analyst') THEN
        CREATE ROLE role_analyst NOLOGIN;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'role_dashboard') THEN
        CREATE ROLE role_dashboard NOLOGIN;
    END IF;
END
$$;

-- -----------------------------------------------------------------------------
-- 2. Create login users matching .env.example (local development only)
-- -----------------------------------------------------------------------------
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'ns_admin') THEN
        CREATE USER ns_admin WITH PASSWORD 'ns_admin_dev_2026';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'ns_etl') THEN
        CREATE USER ns_etl WITH PASSWORD 'ns_etl_dev_2026';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'ns_analyst') THEN
        CREATE USER ns_analyst WITH PASSWORD 'ns_analyst_dev_2026';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'ns_dashboard') THEN
        CREATE USER ns_dashboard WITH PASSWORD 'ns_dashboard_dev_2026';
    END IF;
END
$$;

GRANT role_admin     TO ns_admin;
GRANT role_etl       TO ns_etl;
GRANT role_analyst   TO ns_analyst;
GRANT role_dashboard TO ns_dashboard;

-- -----------------------------------------------------------------------------
-- 3. Lock down PUBLIC defaults on domain & ops schemas
-- -----------------------------------------------------------------------------
REVOKE ALL ON SCHEMA smartcity FROM PUBLIC;
REVOKE ALL ON SCHEMA ops       FROM PUBLIC;
REVOKE ALL ON ALL TABLES    IN SCHEMA smartcity FROM PUBLIC;
REVOKE ALL ON ALL TABLES    IN SCHEMA ops       FROM PUBLIC;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA smartcity FROM PUBLIC;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA ops       FROM PUBLIC;

GRANT CONNECT ON DATABASE neosousse TO role_admin, role_etl, role_analyst, role_dashboard;

-- -----------------------------------------------------------------------------
-- 4. role_admin — full schema & ops privileges
-- -----------------------------------------------------------------------------
GRANT USAGE, CREATE ON SCHEMA smartcity, ops TO role_admin;
GRANT ALL PRIVILEGES ON ALL TABLES    IN SCHEMA smartcity, ops TO role_admin;
GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA smartcity, ops TO role_admin;
GRANT ALL PRIVILEGES ON ALL FUNCTIONS IN SCHEMA smartcity, ops TO role_admin;

-- -----------------------------------------------------------------------------
-- 5. role_etl — Bronze->Silver->Gold ingestion & ops logging (no DDL)
-- -----------------------------------------------------------------------------
GRANT USAGE ON SCHEMA smartcity, ops TO role_etl;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA smartcity TO role_etl;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA ops       TO role_etl;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA smartcity, ops TO role_etl;
GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA smartcity, ops TO role_etl;

-- -----------------------------------------------------------------------------
-- 6. role_analyst — read-only analytics, STRICTLY NO PII on smartcity.citizen
-- -----------------------------------------------------------------------------
GRANT USAGE ON SCHEMA smartcity, ops TO role_analyst;
GRANT SELECT ON ALL TABLES IN SCHEMA smartcity TO role_analyst;
GRANT SELECT ON ALL TABLES IN SCHEMA ops       TO role_analyst;
GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA smartcity TO role_analyst;

-- INPDP / Tunisia Organic Law No. 2004-63: deny direct access to raw citizen PII
REVOKE ALL ON TABLE smartcity.citizen FROM role_analyst;
-- Explicitly re-grant pseudonymized analytical views & continuous aggregate
GRANT SELECT ON smartcity.ca_air_quality_hourly           TO role_analyst;
GRANT SELECT ON smartcity.v_citizen_public_profile        TO role_analyst;
GRANT SELECT ON smartcity.v_citizen_engagement_score      TO role_analyst;
GRANT SELECT ON smartcity.v_q3_top_eco_citizens           TO role_analyst;
GRANT SELECT ON smartcity.v_i5_corridor_prioritization    TO role_analyst;
GRANT SELECT ON smartcity.v_i6_district_sustainability_index TO role_analyst;

-- -----------------------------------------------------------------------------
-- 7. role_dashboard — read-only dashboard user, STRICTLY NO PII on smartcity.citizen
-- -----------------------------------------------------------------------------
GRANT USAGE ON SCHEMA smartcity, ops TO role_dashboard;
GRANT SELECT ON ALL TABLES IN SCHEMA smartcity TO role_dashboard;
GRANT SELECT ON ALL TABLES IN SCHEMA ops       TO role_dashboard;
GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA smartcity TO role_dashboard;

-- INPDP / Tunisia Organic Law No. 2004-63: deny direct access to raw citizen PII
REVOKE ALL ON TABLE smartcity.citizen FROM role_dashboard;
-- Explicitly re-grant pseudonymized analytical views & continuous aggregate
GRANT SELECT ON smartcity.ca_air_quality_hourly           TO role_dashboard;
GRANT SELECT ON smartcity.v_citizen_public_profile        TO role_dashboard;
GRANT SELECT ON smartcity.v_citizen_engagement_score      TO role_dashboard;
GRANT SELECT ON smartcity.v_q3_top_eco_citizens           TO role_dashboard;
GRANT SELECT ON smartcity.v_i5_corridor_prioritization    TO role_dashboard;
GRANT SELECT ON smartcity.v_i6_district_sustainability_index TO role_dashboard;
