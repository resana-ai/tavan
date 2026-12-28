# 3. The sandbox jail: namespaces locally, gVisor in production

- Status: accepted
- Date: 2026-12-05

## Context

The spec asks for gVisor or Firecracker, node pools, deny-all NetworkPolicy and per-run containers. A laptop, CI and this machine have none of them but have `unshare(2)`, `chroot(2)` and a Docker engine.

## Decision

`tavan-sandbox` builds its own jail per run: new mount, pid, net, ipc and uts namespaces (`unshare`), a private root on tmpfs, an unprivileged uid per concurrent run, `no_new_privs`, rlimits (CPU, address space, processes, files, file size, output 64 KB) and a hard wall clock; the whole pid namespace dies with the launcher. In production the same worker runs in a pod with `runtimeClassName: gvisor`, `TAVAN_SANDBOX_ISOLATION=process`, a deny-all NetworkPolicy, a read-only root and no service-account token on a separate node pool. KEDA scales it on the Redis Streams length.

## Consequences

The hostile-code tests (`apps/sandbox/tests/test_hostile.py`) run real processes in real namespaces as root, in a CI step of their own where a skipped test fails (`TAVAN_JAIL_REQUIRED=1`); elsewhere they are skipped without root. With `TAVAN_SANDBOX_ISOLATION=process` the worker looks for gVisor in the kernel log and refuses to start without it. The gVisor layer is configuration, not code, and is exercised only in a cluster; an independent penetration test before launch stays on the acceptance list (spec §11).
