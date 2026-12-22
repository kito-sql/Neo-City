-- =============================================================================
-- Neo-Sousse 2030 — 00_extensions_schemas.sql
-- Purpose : Enable required PostgreSQL extensions and create logical schemas.
-- Safe to re-run (idempotent).
-- =============================================================================

CREATE EXTENSION IF NOT EXISTS pgcrypto;
CREATE EXTENSION IF NOT EXISTS btree_gist;
CREATE EXTENSION IF NOT EXISTS timescaledb;

CREATE SCHEMA IF NOT EXISTS smartcity;
COMMENT ON SCHEMA smartcity IS
    'Core Neo-Sousse 2030 BCNF domain schema (29 tables) covering sensors, maintenance, citizens (INPDP/Law 2004-63), and autonomous mobility.';

CREATE SCHEMA IF NOT EXISTS ops;
COMMENT ON SCHEMA ops IS
    'Operational metadata schema (3 tables) for ETL runs, quarantined rejected rows, and generated periodic reports.';

-- Ensure database default timezone stays UTC internally; presentation/bucketing
-- explicitly converts to Africa/Tunis (UTC+1, no DST) in analytical queries.
ALTER DATABASE neosousse SET timezone TO 'UTC';
