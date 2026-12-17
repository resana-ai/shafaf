from functools import lru_cache
from typing import Literal, Self

from pydantic import AnyHttpUrl, PostgresDsn, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """``shafaf-analytics``: every setting is an env var with the ``SHAFAF_`` prefix."""

    model_config = SettingsConfigDict(
        env_prefix="SHAFAF_", env_file=".env", extra="ignore", hide_input_in_errors=True
    )

    env: Literal["dev", "test", "staging", "prod"] = "dev"
    database_url: PostgresDsn  # postgresql+asyncpg://…
    analytics_schema: str = "shafaf_analytics"
    # engine behind the store adapter (ADR 0001): PostgreSQL locally, ClickHouse in production
    analytics_backend: Literal["postgres", "clickhouse"] = "postgres"
    clickhouse_url: AnyHttpUrl | None = None
    api_internal_url: AnyHttpUrl = AnyHttpUrl(
        "http://shafaf-api:8000"
    )  # the API, reached with mTLS in the cluster
    internal_token: SecretStr | None = None  # dev/compose: a static bearer for /internal/v1
    platform_token_url: AnyHttpUrl | None = (
        None  # otherwise a Core service token (client credentials)
    )
    platform_client_id: str = "shafaf"
    platform_client_secret: SecretStr = SecretStr("")
    fx_source_url: AnyHttpUrl | None = None  # a source licensed for commercial use (spec §8)
    fx_source_key: SecretStr | None = None
    fx_source_name: str = "licensed-fx-source"
    # thresholds may be raised above the spec's floors, never lowered
    min_median: int = 5
    min_quartiles: int = 10
    min_change_to_republish: int = 3
    hold_moved_share: float = 0.05  # hold a publication when more than 5% of cells moved ...
    hold_moved_threshold: float = 0.20  # ... by more than 20% in real terms
    log_level: str = "INFO"
    metrics_port: int = 0  # >0 serves /metrics, /livez and /readyz (9602 on the shared local stack)

    @model_validator(mode="after")
    def _production_guards(self) -> Self:
        if self.env in {"staging", "prod"}:
            for name, value in self:
                secret = value.get_secret_value() if isinstance(value, SecretStr) else ""
                if secret.startswith(("dev-only", "change-me")) or secret.endswith("-dev-secret"):
                    raise ValueError(f"{name} still has its development value")
            if not self.platform_client_secret.get_secret_value():
                raise ValueError("platform_client_secret is required in staging and prod")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()  # values come from the environment
