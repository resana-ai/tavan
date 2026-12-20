"""Sandbox settings: every one is a ``TAVAN_SANDBOX_*`` environment variable."""

from functools import lru_cache
from typing import Literal

from pydantic import RedisDsn
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="TAVAN_SANDBOX_", env_file=".env", extra="ignore")

    redis_url: RedisDsn | None = None  # the run queue (Redis Streams); None = no consumer
    consumer_name: str = "sandbox-1"  # unique per replica
    # namespaces: throwaway mount/pid/net/ipc/uts namespaces + chroot + unprivileged uid + rlimits
    #   (the default here; needs root or user namespaces).
    # process:    rlimits, fresh temp dir, scrubbed environment and an unprivileged uid only. Use it
    #   inside a pod that already runs on gVisor with a deny-all NetworkPolicy (ADR 0002).
    isolation: Literal["namespaces", "process"] = "namespaces"
    concurrency: int = 2  # simultaneous runs per replica (one CPU each)
    work_dir: str = "/tmp/tavan-sandbox"  # per-run staging directories live here
    uid_base: int = 200_000  # each concurrent run gets its own unprivileged uid/gid from here
    tmpfs_mb: int = 64  # size of the run's writable /work and /tmp
    wall_ms: int = 10_000  # hard ceiling of one run, compile included
    output_bytes: int = 64 * 1024  # stdout and stderr cap (spec §4)
    go_cache_dir: str = "/var/cache/tavan-sandbox/go-build"  # warm, read-only Go build cache
    metrics_port: int = 8702
    log_level: str = "INFO"
    queue_max_len: int = 5000  # a longer queue answers sandbox-unavailable at the API


@lru_cache
def get_settings() -> Settings:
    return Settings()
