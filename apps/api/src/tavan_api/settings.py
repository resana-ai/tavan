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


class Settings(BaseSettings):
    """Every setting is an env var with the ``TAVAN_`` prefix.

    ``docs/configuration.md`` is generated from this class (``scripts/config_table.py``), and CI
    fails when the file is stale.
    """

    model_config = SettingsConfigDict(
        env_prefix="TAVAN_", env_file=".env", extra="ignore", hide_input_in_errors=True
    )

    env: Literal["dev", "test", "staging", "prod"] = "dev"  # stricter checks in staging and prod
    root_path: str = ""  # set to /api when an HTTPRoute rewrites /api → /
    dev_tools: bool = False  # development stand-ins (a free exam credit); refused outside dev
    port: int = 8000  # the container listens on 8000; the local stack sets TAVAN_PORT=8700
    public_url: AnyHttpUrl = AnyHttpUrl("https://tavan.resana.ai")  # tavan-web: dashboards, /b/…
    player_url: AnyHttpUrl = AnyHttpUrl("https://tavan.resana.ai")  # tavan-player: invitation links
    database_url: PostgresDsn  # postgresql+asyncpg://…
    # connections one web worker may hold: replicas x web_workers x (db_pool_size + db_max_overflow)
    # must stay below the database's max_connections
    db_pool_size: PositiveInt = 10  # connections kept open per web worker
    db_max_overflow: NonNegativeInt = 5  # extra connections in a rush
    web_workers: PositiveInt = 1  # API processes in one container
    redis_url: RedisDsn | None = None  # Valkey: attempt sessions, rate limits, idempotency
    kafka_bootstrap: str | None = None  # None disables the outbox relay and consumers (local runs)
    oidc_issuer: AnyHttpUrl  # Resana identity ("Sign in with Resana")
    oidc_jwks_url: AnyHttpUrl  # signing keys of the identity provider
    oidc_audience: str = "tavan"  # expected `aud` of access tokens
    # "fake" = in-process stand-in for Resana Core in dev, tests and the compose stack
    platform_mode: Literal["http", "fake"] = "http"
    platform_api_url: AnyHttpUrl = AnyHttpUrl("https://api.resana.ai/platform/v1")
    platform_token_url: AnyHttpUrl | None = None  # client-credentials token endpoint of identity
    platform_client_id: str = "tavan-api"  # service account of this product in Core
    platform_client_secret: SecretStr = SecretStr("")  # from Vault
    core_register: bool = False  # announce scopes, plans and tools to the shared Core at startup
    gateway_base_url: AnyHttpUrl | None = None  # where Core's product gateway reaches this API
    platform_timeout_seconds: float = 5.0  # per call to Core
    platform_ai_timeout_seconds: float = 25.0  # a model call may take longer
    # model calls one web worker waits for at once; above it the page says AI is unavailable
    ai_max_parallel: PositiveInt = 4
    secret_key: SecretStr  # HMAC contact keys, attempt tokens and field encryption (Vault)
    # a separate key for answer keys and hidden tests, so a leak of one never opens the other
    answer_key_secret: SecretStr | None = None
    # --- badges (module tavan-badges) ---
    badge_signing_key: SecretStr | None = None  # base64 PKCS#8 PEM of the issuer's Ed25519 key
    badge_key_id: str = "key-1"  # the verification method id inside the did:web document
    badge_issuer_did: str = "did:web:tavan.resana.ai"
    badge_status_ttl_seconds: int = 300  # the cache time verifiers may keep a Status List
    badge_validity_months: int = 24  # default for technical skills
    # --- sandbox (run queue in Valkey Redis Streams) ---
    sandbox_redis_url: RedisDsn | None = None  # the run queue; falls back to redis_url
    sandbox_mode: Literal["queue", "off", "inline"] = "queue"  # inline = in-process (tests only)
    sandbox_queue_max: int = 5000  # a longer queue answers sandbox-unavailable
    sandbox_result_wait_seconds: float = 12.0  # how long a run request waits for the worker
    # --- grader ---
    grader_url: AnyHttpUrl | None = None  # internal address of tavan-grader (human review calls)
    internal_token: SecretStr | None = None  # service token between tavan-grader and this API
    # --- optional partners (all off until reachable) ---
    billing_checkout: bool = False  # create exam checkouts in Core billing (needs a Core endpoint)
    sohbat_enabled: bool = False  # offer the sandbox to Sohbat's technical interviews
    sohbat_client_id: str = "sohbat"
    sohbat_room_runs_per_minute: int = 12
    comms_enabled: bool = True  # send invitations and reminders through Core comms
    otel_endpoint: str | None = None  # OTLP/HTTP, e.g. http://otel-collector:4318
    log_level: str = "INFO"  # DEBUG, INFO, WARNING, ERROR
    cors_origins: list[str] = []  # browsers call the API through the web BFF, so usually empty
    # Host headers the MCP endpoint accepts (DNS-rebinding protection)
    mcp_allowed_hosts: list[str] = [
        "tavan.resana.ai",
        "tavan-api.tavan.svc",
        "tavan-api.tavan.svc:8000",
        "localhost",
        "localhost:8000",
        "tavan-api:8000",
        "localhost:8700",
        "api:8000",
        "test",
    ]
    authz_cache_seconds: int = 60  # cache of Core authorisation answers
    # false: no per-user, token or IP rate limits (CI's contract fuzzing); refused in staging/prod
    rate_limits: bool = True

    @model_validator(mode="after")
    def _production_guards(self) -> Self:
        if self.env in {"staging", "prod"}:
            for name, value in self:
                secret = value.get_secret_value() if isinstance(value, SecretStr) else ""
                if secret.startswith(("dev-only", "change-me")) or secret.endswith("-dev-secret"):
                    raise ValueError(f"{name} still has its development value")
            if not self.platform_client_secret.get_secret_value():
                raise ValueError("platform_client_secret is required in staging and prod")
            if self.platform_mode != "http":
                raise ValueError("platform_mode must be 'http' outside dev and test")
            if self.redis_url is None or self.kafka_bootstrap is None:
                raise ValueError("redis_url and kafka_bootstrap are required in staging and prod")
            if len(self.secret_key.get_secret_value()) < 32:
                raise ValueError("secret_key must be at least 32 characters")
            if self.answer_key_secret is None or self.badge_signing_key is None:
                raise ValueError("answer_key_secret and badge_signing_key are required")
            if self.sandbox_mode == "inline":
                raise ValueError("sandbox_mode must not be 'inline' in staging and prod")
            if not self.rate_limits:
                raise ValueError("rate_limits cannot be switched off in staging and prod")
            if self.dev_tools:
                raise ValueError(
                    "dev_tools (free exam credits) cannot be switched on in staging and prod"
                )
        return self

    @property
    def secret_bytes(self) -> bytes:
        return self.secret_key.get_secret_value().encode()

    @property
    def answer_key_bytes(self) -> bytes:
        """The key for answer keys and hidden tests (falls back to a derivation in dev only)."""
        secret = self.answer_key_secret or self.secret_key
        return secret.get_secret_value().encode()


@lru_cache
def get_settings() -> Settings:
    return Settings()  # values come from the environment
