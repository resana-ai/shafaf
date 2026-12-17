from functools import lru_cache
from typing import Literal, Self

from pydantic import (
    AnyHttpUrl,
    NonNegativeInt,
    PositiveInt,
    PostgresDsn,
    RedisDsn,
    SecretStr,
    model_validator,
)
from pydantic_settings import BaseSettings, SettingsConfigDict

from shafaf_common.prompts import missing


class Settings(BaseSettings):
    """Every setting is an env var with the ``SHAFAF_`` prefix.

    ``docs/configuration.md`` is generated from this class (``scripts/config_table.py``).
    """

    model_config = SettingsConfigDict(
        env_prefix="SHAFAF_", env_file=".env", extra="ignore", hide_input_in_errors=True
    )

    env: Literal["dev", "test", "staging", "prod"] = "dev"  # stricter checks in staging and prod
    port: int = 8000  # the API listens here (9600 on the shared local stack)
    root_path: str = ""  # "/api" behind the web host's HTTPRoute, "" when served on its own host
    public_url: AnyHttpUrl = AnyHttpUrl("https://shafaf.resana.ai")  # links in messages and events
    api_public_url: AnyHttpUrl | None = (
        None  # this API as browsers and Core see it; defaults to public_url
    )
    database_url: PostgresDsn  # postgresql+asyncpg://…
    # connections one web worker may hold: replicas x web_workers x (db_pool_size + db_max_overflow)
    # must stay below the database's max_connections
    db_pool_size: PositiveInt = 10  # connections kept open per web worker
    db_max_overflow: NonNegativeInt = 5  # extra connections in a rush
    web_workers: PositiveInt = 1  # API processes in one container
    db_schema: str = (
        "shafaf_api"  # the API's own PostgreSQL schema (ingest and analytics have theirs)
    )
    redis_url: RedisDsn | None = None  # Valkey: idempotency keys, rate limits, daily view counters
    kafka_bootstrap: str | None = None  # None disables the outbox relay and consumers (local runs)
    oidc_issuer: AnyHttpUrl  # Resana identity ("Sign in with Resana")
    oidc_jwks_url: AnyHttpUrl  # signing keys of the identity provider
    oidc_audience: str = "shafaf"  # expected `aud` of access tokens
    oidc_extra_audiences: list[str] = [
        "resana"
    ]  # Core v2 issues people's tokens for `resana`; service and exchanged tokens name the product
    # "fake" = in-process stand-in for Resana Core in tests and standalone runs
    platform_mode: Literal["http", "fake"] = "http"
    platform_api_url: AnyHttpUrl = AnyHttpUrl("https://api.resana.ai/platform/v1")
    platform_token_url: AnyHttpUrl | None = None  # client-credentials endpoint of identity
    platform_client_id: str = "shafaf"  # service account of this product in Core
    platform_client_secret: SecretStr = SecretStr("")  # from Vault
    core_register: bool = False  # announce scopes, plans and tools to the shared Core at startup
    gateway_base_url: AnyHttpUrl | None = None  # where Core's product gateway reaches this API
    platform_timeout_seconds: float = 6.0
    # --- keys (Vault in staging and prod); each does one job so one leak is not all of them ---
    secret_key: SecretStr  # signs links, requester tokens and cookies
    contributor_key: SecretStr | None = (
        None  # HMAC key of contributor pseudonyms (default: derived)
    )
    link_key: SecretStr | None = None  # seals ContributorLink.user_id_enc (default: derived)
    # --- internal API for shafaf-ingest and shafaf-analytics (mTLS in the cluster) ---
    internal_client_ids: list[str] = ["shafaf"]  # Core service clients allowed on /internal/v1
    internal_token: SecretStr | None = None  # static bearer for compose/dev when no Core is near
    # --- engines behind adapter interfaces (ADR 0001) ---
    search_backend: Literal["postgres", "opensearch"] = "postgres"
    opensearch_url: AnyHttpUrl | None = None
    # --- Core modules that may be missing ---
    core_companies: bool = False  # GET /platform/v1/companies exists (off until Core ships it)
    core_checkout: bool = (
        False  # POST /platform/v1/checkout-sessions exists (off until Core ships it)
    )
    billing_mode: Literal["checkout", "entitlement", "dev"] = "entitlement"
    ai_max_parallel: PositiveInt = (
        4  # model and parser calls one web worker waits for at once; above it the fallback runs
    )
    ai_enabled: bool = True  # false: every model path is skipped and the rule-based fallback runs
    ops_org_id: str | None = None  # the Resana staff organisation whose members are moderators
    ops_user_ids: list[str] = []  # dev only: users treated as moderators without the org lookup
    dev_org_members: dict[
        str, list[str]
    ] = {}  # dev only, with platform_mode=fake: org id -> member user ids
    # --- product rules that deployments may raise, never lower below the spec ---
    unlock_days: int = 365
    first_job_days: int = 30
    daily_cell_views: int = 300
    review_delay_min_hours: int = 24  # random delay of a review's publication: 1 to 7 days
    review_delay_max_hours: int = 168
    otp_ttl_seconds: int = 600
    otp_max_attempts: int = 5
    payslip_max_bytes: int = 10 * 1024 * 1024
    otp_email_secret_pepper: SecretStr | None = None
    otel_endpoint: str | None = None  # OTLP/HTTP, e.g. http://otel-collector:4318
    log_level: str = "INFO"  # DEBUG, INFO, WARNING, ERROR
    cors_origins: list[str] = []  # browsers call the API through the web BFF, so usually empty
    mcp_allowed_hosts: list[str] = [
        "shafaf.resana.ai",
        "shafaf-api.shafaf.svc",
        "shafaf-api.shafaf.svc:8000",
        "localhost",
        "localhost:8000",
        "localhost:9600",
        "shafaf-api.localhost",
        "shafaf-api.localhost:9600",
        "shafaf-api:8000",
        "api:8000",
        "test",
    ]
    authz_cache_seconds: int = 60
    rate_limits: bool = True  # refused in staging/prod when false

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
            if self.platform_mode != "http":
                raise ValueError("platform_mode must be 'http' outside dev and test")
            if self.redis_url is None or self.kafka_bootstrap is None:
                raise ValueError("redis_url and kafka_bootstrap are required in staging and prod")
            if len(self.secret_key.get_secret_value()) < 32:
                raise ValueError("secret_key must be at least 32 characters")
            if self.contributor_key is None or self.link_key is None:
                raise ValueError("contributor_key and link_key are required in staging and prod")
            if not self.rate_limits:
                raise ValueError("rate_limits cannot be switched off in staging and prod")
            if (
                self.billing_mode == "dev"
                or self.internal_token is not None
                or self.ops_user_ids
                or self.dev_org_members
            ):
                raise ValueError(
                    "dev billing, a static internal token, ops_user_ids and dev_org_members are dev-only"
                )
        if self.search_backend == "opensearch" and self.opensearch_url is None:
            raise ValueError("opensearch_url is required when search_backend is opensearch")
        return self

    @property
    def secret_bytes(self) -> bytes:
        return self.secret_key.get_secret_value().encode()

    @property
    def contributor_bytes(self) -> bytes:
        key = self.contributor_key or self.secret_key
        return b"contributor\x1f" + key.get_secret_value().encode()

    @property
    def link_bytes(self) -> bytes:
        key = self.link_key or self.secret_key
        return b"link\x1f" + key.get_secret_value().encode()

    @property
    def api_url(self) -> str:
        return str(self.api_public_url or self.public_url).rstrip("/")


@lru_cache
def get_settings() -> Settings:
    return Settings()  # values come from the environment
