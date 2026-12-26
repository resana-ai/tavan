"""The grader's scheduler runs what the Helm chart runs, and compose starts it."""

import asyncio
from datetime import datetime
from pathlib import Path

import yaml

from tavan_grader.jobs import scheduler

ROOT = Path(__file__).resolve().parents[3]


def test_it_runs_every_grader_job_of_the_chart_and_compose_starts_it() -> None:
    chart = yaml.safe_load((ROOT / "deploy/helm/tavan/values.yaml").read_text())["cronJobs"]
    wanted = {
        job["args"][-1].removeprefix("tavan_grader.jobs.")
        for job in chart
        if job.get("component") == "grader"
    }
    assert {entry.name for entry in scheduler.schedule()} == wanted
    services = yaml.safe_load((ROOT / "compose.external.yaml").read_text())["services"]
    commands = [service.get("command") for service in services.values()]
    assert ["tavan_grader.jobs.scheduler"] in commands
    assert ["tavan_api.jobs.scheduler"] in commands


def test_a_failing_job_does_not_stop_the_next_and_nothing_runs_twice() -> None:
    ran: list[str] = []

    async def broken() -> None:
        raise RuntimeError("the database is restarting")

    async def fine() -> None:
        ran.append("retention")

    entries = [
        scheduler.Entry("batch_similarity", broken, every=1800),
        scheduler.Entry("retention", fine, at="04:15"),
    ]
    early = datetime(2026, 12, 23, 4, 0, tzinfo=scheduler.TEHRAN)
    later = early.replace(minute=15)
    assert asyncio.run(scheduler.tick(entries, early)) == ["batch_similarity"]
    assert asyncio.run(scheduler.tick(entries, later)) == ["retention"]
    assert asyncio.run(scheduler.tick(entries, later)) == []
    assert ran == ["retention"]
