-- =============================================================================
-- Neo-Sousse 2030 — 07_data_provenance.sql
-- Purpose : Additive idempotent migration adding Tier 1 data-provenance columns
--           to ops.etl_run and a lightweight summary view for dashboard/docs.
-- Does NOT modify sql/00..06 or introduce any PII.
-- Safe to re-run (idempotent).
-- =============================================================================

-- -----------------------------------------------------------------------------
-- 1. Provenance columns on ops.etl_run
-- -----------------------------------------------------------------------------
ALTER TABLE ops.etl_run
    ADD COLUMN IF NOT EXISTS source_kind VARCHAR(32) NOT NULL DEFAULT 'synthetic_private',
    ADD COLUMN IF NOT EXISTS source_url  TEXT,
    ADD COLUMN IF NOT EXISTS source_note TEXT;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
          FROM pg_constraint c
          JOIN pg_class t     ON t.oid = c.conrelid
          JOIN pg_namespace n ON n.oid = t.relnamespace
         WHERE n.nspname = 'ops'
           AND t.relname = 'etl_run'
           AND c.conname = 'chk_etl_run_source_kind'
    ) THEN
        ALTER TABLE ops.etl_run
            ADD CONSTRAINT chk_etl_run_source_kind
            CHECK (
                source_kind IN (
                    'real_api',
                    'modeled_cams',
                    'real_open_data',
                    'hybrid_proxy',
                    'synthetic_private'
                )
            );
    END IF;
END
$$;

CREATE INDEX IF NOT EXISTS idx_etl_run_pipeline_source_started
    ON ops.etl_run (pipeline_name, source_kind, started_at DESC, etl_run_id DESC);

-- -----------------------------------------------------------------------------
-- 2. Summary view: latest run per (pipeline_name, source_kind) + cumulative sum
-- -----------------------------------------------------------------------------
CREATE OR REPLACE VIEW ops.v_data_provenance_summary AS
WITH stats AS (
    SELECT
        pipeline_name,
        source_kind,
        COUNT(*)::integer                   AS total_runs,
        SUM(rows_loaded)::bigint            AS cumulative_rows_loaded,
        SUM(rows_rejected)::bigint          AS cumulative_rows_rejected
    FROM ops.etl_run
    GROUP BY pipeline_name, source_kind
),
latest AS (
    SELECT DISTINCT ON (pipeline_name, source_kind)
        etl_run_id,
        pipeline_name,
        source_kind,
        status,
        rows_read,
        rows_loaded,
        rows_rejected,
        rows_duplicated,
        source_checksum,
        source_url,
        source_note,
        started_at,
        finished_at
    FROM ops.etl_run
    ORDER BY pipeline_name, source_kind, started_at DESC, etl_run_id DESC
)
SELECT
    l.etl_run_id,
    l.pipeline_name,
    l.source_kind,
    l.status,
    l.rows_read,
    l.rows_loaded,
    l.rows_rejected,
    l.rows_duplicated,
    s.cumulative_rows_loaded,
    s.cumulative_rows_rejected,
    s.total_runs,
    l.source_checksum,
    l.source_url,
    l.source_note,
    l.started_at,
    l.finished_at
FROM latest l
JOIN stats s
  ON s.pipeline_name = l.pipeline_name
 AND s.source_kind = l.source_kind
ORDER BY l.source_kind, l.pipeline_name;

COMMENT ON VIEW ops.v_data_provenance_summary IS
    'Latest ETL run per (pipeline_name, source_kind) with cumulative loaded counts and source metadata. Contains zero PII.';

-- -----------------------------------------------------------------------------
-- 3. Preserve RBAC least-privilege access (no new PII)
-- -----------------------------------------------------------------------------
REVOKE ALL ON ops.v_data_provenance_summary FROM PUBLIC;
GRANT ALL PRIVILEGES ON ops.v_data_provenance_summary TO role_admin;
GRANT SELECT, INSERT, UPDATE, DELETE ON ops.etl_run TO role_etl;
GRANT SELECT ON ops.v_data_provenance_summary TO role_etl, role_analyst, role_dashboard;
GRANT SELECT ON ops.etl_run TO role_analyst, role_dashboard;
