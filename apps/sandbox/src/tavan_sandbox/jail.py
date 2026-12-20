"""The supervisor of one jailed execution: build the spec, start the launcher inside fresh
namespaces, feed stdin, cap stdout/stderr, watch wall time and memory, kill the whole jail when a
limit is crossed, and report what happened.

One call = one process execution (a compile step or one test case). It is synchronous on purpose
(``select`` loop, ``wait4`` for the exact CPU time); the worker runs several in threads.
"""

import contextlib
import ctypes
import json
import os
import selectors
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path
from typing import Any

from tavan_sandbox.settings import Settings

LAUNCHER = str(Path(__file__).with_name("launcher.py"))
SAFE_PATH = "/usr/local/bin:/usr/bin:/bin"


@dataclass
class Execution:
    argv: list[str]
    stdin: bytes = b""
    files: dict[str, bytes] = field(default_factory=dict)  # name -> content staged into /work
    env: dict[str, str] = field(default_factory=dict)
    cpu_ms: int = 2000  # CPU-time limit
    wall_ms: int = 10_000
    memory_mb: int = 256
    as_mb: int = 0  # 0 = no address-space limit (JIT runtimes)
    output_bytes: int = 64 * 1024
    go_cache: bool = False
    fsize_mb: int = 16
    nproc: int = 64
    collect: tuple[str, ...] = ()  # build artifacts to bring back (compile steps)


@dataclass
class Outcome:
    exit_code: int | None = None
    signal: int | None = None
    stdout: bytes = b""
    stderr: bytes = b""
    cpu_ms: int = 0
    wall_ms: int = 0
    peak_kb: int = 0
    timed_out: bool = False
    out_of_memory: bool = False
    output_limit: bool = False
    jail_error: str | None = None
    artifacts: dict[str, bytes] = field(default_factory=dict)


class UidPool:
    """Each concurrent execution gets its own uid/gid, so RLIMIT_NPROC bounds one run only."""

    def __init__(self, base: int, size: int) -> None:
        self._free = list(range(base, base + size))
        self._lock = threading.Lock()

    def take(self) -> int:
        with self._lock:
            if not self._free:
                raise RuntimeError("no free sandbox uid")
            return self._free.pop()

    def give(self, uid: int) -> None:
        with self._lock:
            self._free.append(uid)


@cache
def namespaces_available() -> bool:
    """True when this process may create the namespaces the jail needs."""
    try:
        done = subprocess.run(
            ["unshare", "--mount", "--net", "--pid", "--ipc", "--uts", "--fork", "true"],
            capture_output=True,
            timeout=10,
            check=False,
        )
    except OSError, subprocess.SubprocessError:
        return False
    return done.returncode == 0


def on_gvisor() -> bool:
    """gVisor's own kernel log starts with its name (``dmesg`` in its documentation). A normal
    kernel gives another log, or refuses it to a container: both mean that gVisor is not here."""
    libc = ctypes.CDLL(None, use_errno=True)
    log = ctypes.create_string_buffer(65_536)
    try:
        length = libc.klogctl(3, log, len(log))  # SYSLOG_ACTION_READ_ALL
    except AttributeError:  # not Linux
        return False
    return length > 0 and b"gVisor" in log.raw[:length]


def missing_protection(settings: Settings) -> str | None:
    """Why other people's code must not run here, or ``None``. The word ``process`` in the settings
    is only a promise that the pod is on gVisor; this looks whether it is kept."""
    if settings.isolation == "process":
        return None if on_gvisor() else "isolation is 'process', but this is not gVisor"
    return None if namespaces_available() else "this process may not create namespaces"


def _ro_binds(argv0: str) -> list[str]:
    binds = ["/usr", "/bin", "/lib", "/lib64", "/sbin", "/etc/alternatives"]
    binds += [str(p) for p in Path("/etc").glob("java-*")]
    real = os.path.realpath(argv0)
    if not real.startswith("/usr/") and real.startswith("/"):
        parts = real.split("/")
        binds.append("/" + "/".join(parts[1:3]))  # /opt/node22
    return list(dict.fromkeys(binds))


def _descendants(pid: int) -> list[int]:
    found, todo = [], [pid]
    while todo:
        current = todo.pop()
        try:
            for task in os.listdir(f"/proc/{current}/task"):
                with open(f"/proc/{current}/task/{task}/children") as f:
                    kids = [int(x) for x in f.read().split()]
                found.extend(kids)
                todo.extend(kids)
        except OSError, ValueError:
            continue
    return found


def _rss_kb(pids: list[int]) -> int:
    total = 0
    for pid in pids:
        try:
            with open(f"/proc/{pid}/statm") as f:
                total += int(f.read().split()[1]) * 4  # pages -> KB (4 KiB pages)
        except OSError, ValueError, IndexError:
            continue
    return total


def run(execution: Execution, settings: Settings, uids: UidPool) -> Outcome:
    uid = uids.take()
    started = time.monotonic()
    base = Path(settings.work_dir)
    base.mkdir(parents=True, exist_ok=True, mode=0o755)
    run_dir = Path(tempfile.mkdtemp(prefix="run-", dir=base))
    stage = run_dir / "stage"
    stage.mkdir()
    out = run_dir / "out"
    out.mkdir(mode=0o700)
    outcome = Outcome()
    proc: subprocess.Popen[bytes] | None = None
    try:
        for name, content in execution.files.items():
            (stage / name).write_bytes(content)
            if "." not in name:  # a compiled program
                (stage / name).chmod(0o755)
        isolated = settings.isolation == "namespaces"
        if not isolated:
            (stage).chmod(0o700)
            for item in stage.iterdir():
                os.chown(item, uid, uid)
            os.chown(stage, uid, uid)
        env = {
            "PATH": SAFE_PATH,
            "HOME": "/work" if isolated else str(stage),
            "TMPDIR": "/tmp" if isolated else str(stage),
            "LANG": "C.UTF-8",
            "LC_ALL": "C.UTF-8",
            "PYTHONIOENCODING": "utf-8",
            "PYTHONHASHSEED": "0",
            **execution.env,
        }
        cpu_s = max(1, -(-execution.cpu_ms // 1000))
        spec = {
            "isolation": settings.isolation,
            "root": str(run_dir / "root"),
            "stage": str(stage),
            "workdir": str(stage),
            "out": str(out),
            "collect": list(execution.collect),
            "uid": uid,
            "gid": uid,
            "ro_binds": _ro_binds(execution.argv[0]),
            "ro_files": ["/etc/ld.so.cache"],
            "tmpfs_mb": settings.tmpfs_mb,
            "go_cache": settings.go_cache_dir
            if execution.go_cache and Path(settings.go_cache_dir).is_dir()
            else None,
            "argv": execution.argv,
            "env": env,
            "limits": {
                "cpu_s": cpu_s + (1 if execution.go_cache or execution.as_mb == 0 else 0),
                "as_mb": execution.as_mb,
                "fsize_mb": execution.fsize_mb,
                "nproc": execution.nproc,
                "nofile": 256,
                "stack_mb": 64,
            },
        }
        cmd = [sys.executable, "-I", LAUNCHER, json.dumps(spec)]
        if isolated:
            cmd = [
                "unshare",
                "--mount",
                "--net",
                "--pid",
                "--ipc",
                "--uts",
                "--fork",
                "--kill-child",
                "--propagation",
                "private",
                *cmd,
            ]
        proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env={"PATH": SAFE_PATH},
            close_fds=True,
            start_new_session=True,
        )
        deadline = started + execution.wall_ms / 1000
        sel = selectors.DefaultSelector()
        assert proc.stdout and proc.stderr and proc.stdin  # noqa: S101, PT018
        for output in (proc.stdout, proc.stderr):
            os.set_blocking(output.fileno(), False)
            sel.register(output, selectors.EVENT_READ)
        pending = memoryview(execution.stdin)
        os.set_blocking(proc.stdin.fileno(), False)
        if pending:
            sel.register(proc.stdin, selectors.EVENT_WRITE)
        else:
            proc.stdin.close()
        buffers = {proc.stdout.fileno(): bytearray(), proc.stderr.fileno(): bytearray()}
        next_probe = 0.0
        killed = False
        while sel.get_map():
            now = time.monotonic()
            if now >= deadline and not killed:
                outcome.timed_out, killed = True, True
                _kill(proc)
            if now >= next_probe and not killed:
                next_probe = now + 0.03
                rss = _rss_kb(_descendants(proc.pid))
                outcome.peak_kb = max(outcome.peak_kb, rss)
                if rss > execution.memory_mb * 1024:
                    outcome.out_of_memory, killed = True, True
                    _kill(proc)
            for key, _ in sel.select(timeout=0.02):
                stream: Any = key.fileobj
                if stream is proc.stdin:
                    try:
                        sent = os.write(proc.stdin.fileno(), pending[:65536])
                        pending = pending[sent:]
                    except BlockingIOError, InterruptedError:
                        continue
                    except OSError:
                        pending = pending[len(pending) :]
                    if not pending:
                        sel.unregister(proc.stdin)
                        with contextlib.suppress(OSError):
                            proc.stdin.close()
                    continue
                fd = stream.fileno()
                try:
                    chunk = os.read(fd, 65536)
                except BlockingIOError, InterruptedError:
                    continue
                except OSError:
                    chunk = b""
                if not chunk:
                    sel.unregister(stream)
                    continue
                room = execution.output_bytes - len(buffers[fd])
                if len(chunk) > room:
                    outcome.output_limit = True
                    chunk = chunk[: max(room, 0)]
                    if not killed:
                        killed = True
                        _kill(proc)
                buffers[fd] += chunk
            if killed and now > deadline + 2.0:
                break
        outcome.stdout = bytes(buffers[proc.stdout.fileno()])
        outcome.stderr = bytes(buffers[proc.stderr.fileno()])
        _, status, usage = os.wait4(proc.pid, 0)
        proc.returncode = 0  # reaped here; keep Popen from waiting again
        for stream in (proc.stdout, proc.stderr, proc.stdin):
            with contextlib.suppress(OSError, ValueError):
                stream.close()
        status_file = out / "status.json"
        if status_file.exists():
            recorded = json.loads(status_file.read_text())
            outcome.exit_code, outcome.signal = recorded["exit"], recorded["signal"]
            for item in out.iterdir():
                if item.name != "status.json" and item.is_file() and not item.is_symlink():
                    outcome.artifacts[item.name] = item.read_bytes()
        elif os.WIFSIGNALED(status):
            outcome.signal = os.WTERMSIG(status)
        else:
            outcome.exit_code = os.WEXITSTATUS(status)
            if not killed:  # the launcher always records how the program ended: it never started
                outcome.jail_error = outcome.stderr.decode(errors="replace")[-300:] or "no record"
        outcome.cpu_ms = int((usage.ru_utime + usage.ru_stime) * 1000)
        outcome.peak_kb = max(outcome.peak_kb, usage.ru_maxrss)
        outcome.wall_ms = int((time.monotonic() - started) * 1000)
        return outcome
    finally:
        if proc is not None and proc.returncode is None:
            _kill(proc)
            with contextlib.suppress(Exception):
                proc.wait(timeout=5)
            for pipe in (proc.stdout, proc.stderr, proc.stdin):
                with contextlib.suppress(OSError, ValueError, AttributeError):
                    if pipe is not None:
                        pipe.close()
        shutil.rmtree(run_dir, ignore_errors=True)
        uids.give(uid)


def _kill(proc: subprocess.Popen[bytes]) -> None:
    """SIGKILL the launcher group; ``unshare --kill-child`` takes the whole pid namespace with it."""
    for target in (_descendants(proc.pid), [proc.pid]):
        for pid in target:
            with contextlib.suppress(ProcessLookupError, PermissionError):
                os.kill(pid, signal.SIGKILL)
    with contextlib.suppress(ProcessLookupError, PermissionError):
        os.killpg(proc.pid, signal.SIGKILL)
