"""Without its protection the sandbox runs nothing. These tests need no root and no namespaces."""

import asyncio
import http.client
import sys
import threading
from pathlib import Path
from typing import Any

import pytest

from tavan_sandbox import jail, worker
from tavan_sandbox.jail import Execution, UidPool
from tavan_sandbox.settings import Settings

QUEUE = "redis://127.0.0.1:1/0"


@pytest.mark.parametrize("isolation", ["namespaces", "process"])
def test_the_worker_refuses_to_start_without_its_protection(
    isolation: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    consumed: list[Any] = []

    async def consume(*args: Any) -> None:
        consumed.append(args)

    settings = Settings(redis_url=QUEUE, isolation=isolation)  # type: ignore[arg-type]
    monkeypatch.setattr(worker, "get_settings", lambda: settings)
    monkeypatch.setattr(worker, "consume", consume)
    monkeypatch.setattr(jail, "namespaces_available", lambda: False)
    monkeypatch.setattr(jail, "on_gvisor", lambda: False)
    with pytest.raises(SystemExit) as stopped:
        asyncio.run(worker.main())
    assert stopped.value.code == 2
    assert consumed == []


def test_the_word_process_alone_does_not_count_as_gvisor() -> None:
    assert not jail.on_gvisor()  # the machine of the tests is a normal kernel
    reason = jail.missing_protection(Settings(isolation="process"))
    assert reason is not None
    assert "not gVisor" in reason


def test_namespaces_is_the_default() -> None:
    assert Settings().isolation == "namespaces"


def test_a_jail_that_cannot_start_runs_nothing_and_is_not_the_candidates_mistake(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tools = tmp_path / "bin"
    tools.mkdir()
    refuses = tools / "unshare"
    refuses.write_text("#!/bin/sh\necho 'unshare failed: Operation not permitted' >&2\nexit 1\n")
    refuses.chmod(0o755)
    monkeypatch.setattr(jail, "SAFE_PATH", f"{tools}:{jail.SAFE_PATH}")
    monkeypatch.setenv("PATH", f"{tools}:{jail.SAFE_PATH}")
    ran = tmp_path / "ran"
    settings = Settings(work_dir=str(tmp_path / "work"))
    program = Execution([sys.executable, "-c", f"open({str(ran)!r}, 'w')"])
    outcome = jail.run(program, settings, UidPool(210_100, 1))
    assert outcome.jail_error is not None
    assert "not permitted" in outcome.jail_error
    assert not ran.exists()


def test_the_health_addresses_of_the_deployment_answer() -> None:
    ready = threading.Event()
    server = worker._serve_http(0, ready)

    def status(path: str) -> int:
        connection = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
        try:
            connection.request("GET", path)
            return connection.getresponse().status
        finally:
            connection.close()

    try:
        assert status("/livez") == 200
        assert status("/readyz") == 503
        ready.set()
        assert status("/readyz") == 200
    finally:
        server.shutdown()
        server.server_close()
