"""The way to the code sandbox: a Redis stream of run requests in, results by run id out.

``queue`` is the real thing (tavan-sandbox consumes the stream); ``inline`` runs the same jail in a
thread of this process and exists for tests and single-process demos; ``off`` always answers
"unavailable", which the player handles by pausing the coding timer (spec §3).
"""

import asyncio
import time
from typing import Protocol

import structlog
from redis.asyncio import Redis

from tavan_common.runs import RESULT_PREFIX, STREAM, RunRequest, RunResult

log = structlog.get_logger()
ALIVE_KEY = "tavan:sandbox:alive"


class Sandbox(Protocol):
    async def available(self) -> bool: ...
    async def submit(self, request: RunRequest) -> None: ...
    async def result(self, run_id: str) -> RunResult | None: ...
    async def wait(self, run_id: str, timeout: float) -> RunResult | None: ...
    async def aclose(self) -> None: ...


class RedisSandbox:
    def __init__(self, redis: Redis, max_queue: int) -> None:
        self._redis, self._max = redis, max_queue

    async def available(self) -> bool:
        try:
            alive = await self._redis.exists(ALIVE_KEY)
            length = await self._redis.xlen(STREAM)
        except Exception:
            log.warning("sandbox_queue_unreachable")
            return False
        return bool(alive) and length < self._max

    async def submit(self, request: RunRequest) -> None:
        await self._redis.xadd(STREAM, {"payload": request.model_dump_json()})

    async def result(self, run_id: str) -> RunResult | None:
        raw = await self._redis.get(f"{RESULT_PREFIX}{run_id}")
        return RunResult.model_validate_json(raw) if raw else None

    async def wait(self, run_id: str, timeout: float) -> RunResult | None:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            found = await self.result(run_id)
            if found is not None:
                return found
            await asyncio.sleep(0.1)
        return None

    async def aclose(self) -> None:
        await self._redis.aclose()


class InlineSandbox:
    """Runs the jail in-process (tests, demos). Needs root and ``unshare`` like the worker."""

    def __init__(self) -> None:
        from tavan_sandbox.jail import UidPool
        from tavan_sandbox.settings import Settings

        self._settings = Settings()
        self._uids = UidPool(self._settings.uid_base + 5000, 16)
        self._done: dict[str, RunResult] = {}
        self._tasks: set[asyncio.Task[None]] = set()

    async def available(self) -> bool:
        return True

    async def submit(self, request: RunRequest) -> None:
        from tavan_sandbox.executor import execute

        async def go() -> None:
            self._done[request.run_id] = await asyncio.to_thread(
                execute, request, self._settings, self._uids
            )

        task = asyncio.create_task(go())
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def result(self, run_id: str) -> RunResult | None:
        return self._done.get(run_id)

    async def wait(self, run_id: str, timeout: float) -> RunResult | None:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if run_id in self._done:
                return self._done[run_id]
            await asyncio.sleep(0.05)
        return None

    async def aclose(self) -> None:
        for task in list(self._tasks):
            task.cancel()


class OffSandbox:
    async def available(self) -> bool:
        return False

    async def submit(self, request: RunRequest) -> None:
        raise RuntimeError("the sandbox is off")

    async def result(self, run_id: str) -> RunResult | None:
        return None

    async def wait(self, run_id: str, timeout: float) -> RunResult | None:
        return None

    async def aclose(self) -> None:
        return None


class ScriptedSandbox:
    """A test double: answers from a callback, no process is started."""

    def __init__(self, answer: asyncio.Future[None] | None = None) -> None:
        self.requests: list[RunRequest] = []
        self.up = True
        self.handler = self._default
        self._done: dict[str, RunResult] = {}

    @staticmethod
    def _default(request: RunRequest) -> RunResult:
        from tavan_common.runs import CaseResult, Verdict

        cases = [
            CaseResult(
                id=c.id,
                verdict=Verdict.AC,
                weight=c.weight,
                time_ms=3,
                memory_kb=4000,
                stdout=(c.expected if request.mode != "judge" else None),
                expected=(c.expected if request.mode != "judge" else None),
            )
            for c in request.cases
        ]
        return RunResult(
            run_id=request.run_id,
            mode=request.mode,
            verdict=Verdict.AC,
            cases=cases,
            passed_weight=sum(c.weight for c in cases),
            total_weight=sum(c.weight for c in cases),
        )

    async def available(self) -> bool:
        return self.up

    async def submit(self, request: RunRequest) -> None:
        self.requests.append(request)
        self._done[request.run_id] = self.handler(request)

    async def result(self, run_id: str) -> RunResult | None:
        return self._done.get(run_id)

    async def wait(self, run_id: str, timeout: float) -> RunResult | None:
        return self._done.get(run_id)

    async def aclose(self) -> None:
        return None


def build_sandbox(mode: str, redis: Redis | None, max_queue: int) -> Sandbox:
    if mode == "inline":
        return InlineSandbox()
    if mode == "queue" and redis is not None:
        return RedisSandbox(redis, max_queue)
    return OffSandbox()
