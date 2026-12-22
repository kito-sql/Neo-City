"""Configuration management for the Neo-Sousse 2030 backend."""

from __future__ import annotations

from pathlib import Path
from zoneinfo import ZoneInfo

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SQL_DIR = PROJECT_ROOT / "sql"
DATA_DIR = PROJECT_ROOT / "data"
RAW_DATA_DIR = DATA_DIR / "raw"
REPORTS_DIR = DATA_DIR / "reports"
DOCS_DIR = PROJECT_ROOT / "docs"

TUNIS_TZ = ZoneInfo("Africa/Tunis")
SOUSSE_LAT_MIN = 35.60
SOUSSE_LAT_MAX = 36.10
SOUSSE_LON_MIN = 10.40
SOUSSE_LON_MAX = 10.80
DEFAULT_SEED = 20262027


class Settings(BaseSettings):
    """Runtime settings loaded from environment variables and `.env`."""

    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    postgres_host: str = Field(default="127.0.0.1", alias="POSTGRES_HOST")
    postgres_port: int = Field(default=5433, alias="POSTGRES_PORT")
    postgres_db: str = Field(default="neosousse", alias="POSTGRES_DB")
    postgres_user: str = Field(default="ns_admin", alias="POSTGRES_USER")
    postgres_password: str = Field(default="", alias="POSTGRES_PASSWORD")

    superuser_database_url: str | None = Field(default=None, alias="SUPERUSER_DATABASE_URL")
    database_url: str | None = Field(default=None, alias="DATABASE_URL")
    admin_database_url: str | None = Field(default=None, alias="ADMIN_DATABASE_URL")
    etl_database_url: str | None = Field(default=None, alias="ETL_DATABASE_URL")
    analyst_database_url: str | None = Field(default=None, alias="ANALYST_DATABASE_URL")
    dashboard_database_url: str | None = Field(default=None, alias="DASHBOARD_DATABASE_URL")

    app_timezone: str = Field(default="Africa/Tunis", alias="APP_TIMEZONE")
    data_raw_dir: str = Field(default="data/raw", alias="DATA_RAW_DIR")
    data_reports_dir: str = Field(default="data/reports", alias="DATA_REPORTS_DIR")
    seed: int = Field(default=DEFAULT_SEED, alias="RANDOM_SEED")

    def _fallback_dsn(self) -> str:
        if self.database_url:
            return self.database_url
        if self.postgres_password:
            return (
                f"postgresql://{self.postgres_user}:{self.postgres_password}"
                f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
            )
        return f"postgresql://{self.postgres_user}@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"

    @property
    def superuser_dsn(self) -> str:
        """Return superuser DSN used for extensions, RBAC role DDL, and schema reset."""
        return self.superuser_database_url or self.admin_database_url or self._fallback_dsn()

    @property
    def admin_dsn(self) -> str:
        """Return DSN used for DDL migrations, benchmarks, and bootstrap."""
        return self.admin_database_url or self.superuser_database_url or self._fallback_dsn()

    @property
    def etl_dsn(self) -> str:
        """Return DSN used by the ETL pipeline and automated report persistence."""
        return self.etl_database_url or self.admin_dsn

    @property
    def analyst_dsn(self) -> str:
        """Return read-only analyst DSN."""
        return self.analyst_database_url or self.dashboard_database_url or self.admin_dsn

    @property
    def dashboard_dsn(self) -> str:
        """Return read-only dashboard DSN."""
        return self.dashboard_database_url or self.analyst_dsn

    @property
    def tz(self) -> ZoneInfo:
        """Return configured application timezone."""
        return ZoneInfo(self.app_timezone)


def get_settings() -> Settings:
    """Instantiate fresh runtime settings from environment / `.env`."""
    return Settings()
