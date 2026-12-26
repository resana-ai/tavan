"""This service does not start in production with a missing or a development secret."""

import pytest

from tavan_grader.settings import Settings

BASE = {
    "database_url": "postgresql+asyncpg://u:p@db/x",
    "internal_token": "t" * 40,
    "platform_client_secret": "x" * 40,
}


@pytest.mark.parametrize("env", ["staging", "prod"])
@pytest.mark.parametrize("value", ["", "dev-only-secret", "change-me-now", "tavan-api-dev-secret"])
def test_a_missing_or_development_secret_is_refused(env: str, value: str) -> None:
    given = {**BASE, "platform_client_secret": value}
    with pytest.raises(ValueError, match="platform_client_secret") as refused:
        Settings(_env_file=None, env=env, **given)  # type: ignore[call-arg, arg-type]
    assert not value or value not in str(refused.value)
    assert Settings(_env_file=None, env="dev", **given).env == "dev"  # type: ignore[call-arg, arg-type]


def test_real_secrets_are_accepted() -> None:
    assert Settings(_env_file=None, env="prod", **BASE).env == "prod"  # type: ignore[call-arg, arg-type]
