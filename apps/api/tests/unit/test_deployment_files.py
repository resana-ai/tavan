"""The production files, read by a parser: what starts, in which order, and which settings they ask for."""

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[4]
COMPOSE = (ROOT / "compose.external.yaml").read_text()
SERVICES = yaml.safe_load(COMPOSE)["services"]
SECRETS = ("SECRET", "_KEY", "_TOKEN", "_PEM", "DATABASE_URL")


def test_every_setting_is_named_in_the_example_and_none_has_a_value() -> None:
    lines = (ROOT / ".env.example").read_text().splitlines()
    pattern = re.compile(r"(?:# )?([A-Z][A-Z0-9_]+)=(.*)$")
    named = {m[1]: m[2] for line in lines if (m := pattern.match(line))}
    assert set(re.findall(r"\$\{([A-Z0-9_]+)", COMPOSE)) <= set(named)
    assert not any(named.values())


def test_no_secret_is_written_in_the_production_file() -> None:
    for service in SERVICES.values():
        for name, value in (service.get("environment") or {}).items():
            if name.endswith(SECRETS):
                assert re.fullmatch(r"\$\{[A-Z0-9_]+:\?required\}", value), name


def test_migrations_run_once_and_before_everything_else() -> None:
    migrations = {name for name in SERVICES if name.endswith("-migrate")}
    assert "tavan-migrate" in migrations
    for name, service in SERVICES.items():
        if name in migrations:
            assert service["restart"] == "no"
            continue
        waits = service["depends_on"]
        after = {waits[m]["condition"] for m in migrations if m in waits}
        api = waits.get("tavan-api", {}).get("condition")
        assert after == {"service_completed_successfully"} or api == "service_healthy", name


def test_the_api_and_every_web_say_when_they_are_ready() -> None:
    serving = {name for name, service in SERVICES.items() if service.get("expose")}
    assert "tavan-api" in serving
    assert all("healthcheck" in SERVICES[name] for name in serving)


def test_images_are_pinned_and_do_not_run_as_root() -> None:
    for name in ("python", "next"):
        recipe = (ROOT / "deploy" / "docker" / f"{name}.Dockerfile").read_text()
        images = [line for line in recipe.splitlines() if re.match(r"FROM \S*/", line)]
        assert images
        assert all("@sha256:" in line for line in images)
        assert re.findall(r"^USER (\d+)", recipe, re.MULTILINE)[-1] == "10001"


def test_demo_prepares_grader_tables_before_the_first_assessment() -> None:
    services = yaml.safe_load((ROOT / "compose.yaml").read_text())["services"]
    grading = services["migrate-grader"]
    assert grading["image"] == services["grader"]["image"]
    assert grading["build"] == services["grader"]["build"]
    assert grading["env_file"] == services["grader"]["env_file"]
    assert grading["command"] == ["tavan_grader.migrate", "upgrade", "head"]
    completed = {"condition": "service_completed_successfully"}
    assert grading["depends_on"] == {"migrate": completed}
    for component in ("api", "relay", "consumer", "scheduler"):
        assert services[component]["depends_on"]["migrate-grader"] == completed
    assert SERVICES["tavan-grader-migrate"]["command"] == grading["command"]
    assert SERVICES["tavan-api"]["depends_on"]["tavan-grader-migrate"] == completed
