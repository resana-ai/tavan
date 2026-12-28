# 4. Sandbox hardening: a syscall deny-list and an empty capability bounding set

- Status: accepted
- Date: 2026-12-17

## Context

Core v2 records the hardening of its own code sandboxes (ADR 0005 of its AI layer: no network, read-only root with capped tmpfs, user `nobody`, no capabilities, `no-new-privileges`, the engine's seccomp profile, CPU, memory, pids and open-file limits, a kill timeout, auto-removal). Tavan's jail was compared point by point.

## Decision

Already held: no network (empty net namespace); a private tmpfs root with the candidate's files only; an unprivileged uid per run; `no_new_privs`; non-dumpable; rlimits for CPU, memory, processes, open files and file size; a wall-clock kill of the whole pid namespace; output cap.
Adopted from the comparison: (1) a **seccomp-BPF deny-list** (`tavan_sandbox/seccomp.py`) answering `EPERM` for ptrace, process_vm_*, mount/umount/pivot_root/chroot, setns/unshare, module and kexec loading, bpf, perf_event_open, userfaultfd, keyrings, reboot, swap, the clock and `open_by_handle_at` (and `ENOSYS` for `clone3`, so libc and the JVM fall back to `clone`); a foreign architecture is killed. (2) The **capability bounding set is emptied** while the launcher is still root, so no capability can return through a file capability or a setuid binary.
Not adopted: an egress allow-list (Tavan runs with no network at all, which is stricter) and a per-org live-sandbox quota (Tavan's limit is 60 runs per attempt and 6 per minute, plus metered sandbox minutes).

## Consequences

Tests: `test_dangerous_syscalls_answer_eperm_and_status_shows_a_filter` (EPERM/ENOSYS, `Seccomp: 2`, `CapBnd: 0`), `test_ordinary_programs_still_run_under_the_filter`, and BPF structure tests that need no root. The filter is a deny-list on purpose: the six languages need a long, shifting list of ordinary syscalls and an allow-list one runtime update behind would fail honest candidates.
