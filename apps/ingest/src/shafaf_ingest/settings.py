from functools import lru_cache
from typing import Literal, Self

from pydantic import AnyHttpUrl, PostgresDsn, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from shafaf_common.prompts import missing


class Settings(BaseSettings):
    """``shafaf-ingest`` (with the moderation module): every setting is an env var with the ``SHAFAF_`` prefix."""

    model_config = SettingsConfigDict(
        env_prefix="SHAFAF_", env_file=".env", extra="ignore", hide_input_in_errors=True
    )

    env: Literal["dev", "test", "staging", "prod"] = "dev"
    database_url: PostgresDsn
    ingest_schema: str = "shafaf_ingest"
    kafka_bootstrap: str | None = None  # None: the consumers are off (local runs without Kafka)
    kafka_group: str = "shafaf-ingest"
    api_internal_url: AnyHttpUrl = AnyHttpUrl("http://shafaf-api:8000")
    internal_token: SecretStr | None = None
    platform_api_url: AnyHttpUrl = AnyHttpUrl("https://api.resana.ai/platform/v1")
    platform_token_url: AnyHttpUrl | None = None
    platform_client_id: str = "shafaf"
    platform_client_secret: SecretStr = SecretStr("")
    ai_enabled: bool = True  # false: every model path is skipped; the rule-based fallbacks run
    core_job_read: bool = False  # Core has an endpoint to read a job by id (off until it exists)
    moderation_batch: int = 10
    moderation_poll_seconds: float = 3.0
    log_level: str = "INFO"
    metrics_port: int = 0  # >0 serves /metrics, /livez and /readyz (9601 on the shared local stack)

    @model_validator(mode="after")
    def _production_guards(self) -> Self:
        if self.env in {"staging", "prod"}:
            for name, value in self:
                secret = value.get_secret_value() if isinstance(value, SecretStr) else ""
                if secret.startswith(("dev-only", "change-me")) or secret.endswith("-dev-secret"):
                    raise ValueError(f"{name} still has its development value")
            if not self.platform_client_secret.get_secret_value():
                raise ValueError("platform_client_secret is required in staging and prod")
            if absent := missing():
                raise ValueError(
                    f"SHAFAF_PROMPTS_DIR has no file for the prompts {', '.join(absent)}"
                )
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()  # values come from the environment
