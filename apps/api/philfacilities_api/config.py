from __future__ import annotations

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="PHILFACILITIES_", env_file=".env", extra="ignore")

    env: str = "local"
    database_url: str = (
        "postgresql+psycopg://philfacilities:philfacilities@localhost:54329/philfacilities"
    )
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    rate_limit_per_minute: int = 120
    max_page_size: int = 100
    default_page_size: int = 20
    max_bbox_area_deg2: float = 25.0
    max_nearby_radius_m: int = 50_000
    max_map_features: int = 500
    max_map_points: int = 500
    max_map_clusters: int = 800
    api_version: str = "v1"
    coverage_stale_after_days: int = 365
    # pg_trgm similarity threshold for % searches. 0.55 matches the
    # filter the scored search already applies; validated so it can be
    # passed to set_config without string interpolation.
    search_trigram_threshold: float = Field(default=0.55, ge=0.0, le=1.0)

    # Anonymous correction intake. Off by default: /v1 stays a read-only public
    # contract and the intake route is a separate, separately rate-limited surface.
    correction_intake_enabled: bool = False
    correction_rate_limit_per_minute: int = 10
    correction_turnstile_secret: str = ""

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
