"""ETL subpackage for Neo-Sousse 2030 Bronze -> Silver -> Gold ingestion."""

from neosousse.etl.pipeline import EtlRunResult, run_etl_pipeline

__all__ = ["EtlRunResult", "run_etl_pipeline"]
