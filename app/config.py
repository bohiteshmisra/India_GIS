"""Central configuration. Values come from environment variables or the .env file
in the project root (see .env.example). Nothing secret is hard-coded."""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=str(BASE_DIR / ".env"), env_file_encoding="utf-8", extra="ignore")

    app_name: str = "India GIS Data Portal"
    host: str = "0.0.0.0"
    port: int = 8080

    # SQLite by default (zero-install on Windows). For production use PostgreSQL:
    # postgresql+psycopg://user:pass@localhost:5432/gisportal
    database_url: str = f"sqlite:///{(BASE_DIR / 'data' / 'gisportal.db').as_posix()}"

    # Key required for write endpoints (ingest, refresh, admin). Change in .env!
    admin_api_key: str = "change-me"

    # data.gov.in (OGD Platform India) key - register at https://data.gov.in
    datagov_api_key: str = ""
    datagov_base_url: str = "https://api.data.gov.in/resource"
    # JSON file mapping portal parameters to data.gov.in resource IDs and field names
    datagov_datasets_file: str = str(BASE_DIR / "data" / "datagov_datasets.json")

    open_meteo_url: str = "https://api.open-meteo.com/v1/forecast"
    nasa_power_url: str = "https://power.larc.nasa.gov/api/temporal/daily/point"

    # Optional WMS overlay (e.g. ISRO Bhuvan / state SDI). Leave blank to hide.
    wms_overlay_url: str = ""
    wms_overlay_layers: str = ""
    wms_overlay_name: str = "WMS overlay"

    # Live data refresh
    scheduler_enabled: bool = True
    weather_refresh_minutes: int = 60
    rainfall_refresh_hours: int = 12
    datagov_refresh_hours: int = 24
    live_cache_minutes: int = 30           # on-demand live calls reuse data newer than this
    scheduled_levels: str = "state,district"  # levels refreshed by the scheduler

    http_timeout_seconds: float = 30.0
    http_proxy: str = ""                   # e.g. http://proxy.company.local:8080 on corporate networks

    @property
    def scheduled_level_list(self) -> list[str]:
        return [s.strip() for s in self.scheduled_levels.split(",") if s.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
