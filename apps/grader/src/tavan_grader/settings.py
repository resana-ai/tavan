"""Grader settings: every one is a ``TAVAN_GRADER_*`` environment variable."""

from functools import lru_cache
from typing import Literal, Self

from pydantic import AnyHttpUrl, PostgresDsn, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="TAVAN_GRADER_", env_file=".env", extra="ignore", hide_input_in_errors=True
    )

    env: Literal["dev", "test", "staging", "prod"] = "dev"  # stricter checks in staging and prod
    database_url: PostgresDsn
    api_url: AnyHttpUrl = AnyHttpUrl("http://tavan-api:8000")  # tavan-api's internal address
    internal_token: SecretStr  # shared with tavan-api; the API's /internal/v1 needs it
    public_url: AnyHttpUrl = AnyHttpUrl("https://tavan.resana.ai")  # report links in events
    kafka_bootstrap: str | None = None
    # Core Platform API (AI for essay suggestions); both optional: without them essays go to people
    platform_api_url: AnyHttpUrl | None = None
    platform_token_url: AnyHttpUrl | None = None
    platform_client_id: str = "tavan-api"
    platform_client_secret: SecretStr = SecretStr("")
    ai_enabled: bool = True
    # evidence of integrity flags (S3/MinIO); 180 days retention is the bucket's lifecycle rule
    s3_endpoint: str | None = None
    s3_bucket: str = "tavan"
    s3_access_key: str | None = None
    s3_secret_key: SecretStr | None = None
    s3_region: str = "ir-thr-1"
    metrics_port: int = 8701
    log_level: str = "INFO"
    sweep_seconds: int = 120  # how often the catch-up sweep looks for unscored attempts
    judge_retry_seconds: int = 300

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
    return Settings()
