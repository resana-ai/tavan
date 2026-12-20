"""The jail builder. It runs *inside* new mount/pid/net/ipc/uts namespaces (``unshare``), as root of
those namespaces, and never returns: it assembles a minimal root file system, drops every privilege
and ``exec``s the candidate's program.

What the program can see and do once it runs:

- an empty network namespace (only a down ``lo``): no network of any kind;
- a root made of a tmpfs plus *read-only* bind mounts of the toolchain (``/usr`` …); no ``/etc``
  except a two-line ``passwd``/``group``, no ``/proc`` of the host, no ``/home``, no repository, no
  secrets, none of this worker's environment;
- one writable, size-limited tmpfs (``/work``, also ``/tmp``) that disappears with the run;
- its own pid namespace: it is pid 1, and when it ends everything it started ends with it;
- an unprivileged uid that no other run shares (so ``RLIMIT_NPROC`` stops a fork bomb), no
  capabilities, ``no_new_privs`` and the resource limits the supervisor asked for.

Invoked as ``python3 -I launcher.py '<json spec>'``. A failure to build the jail exits 125 with a
``TAVAN_JAIL_ERROR`` line on stderr, which the supervisor reports as an infrastructure problem and
never as the candidate's mistake.
"""

import ctypes
import fnmatch
import json
import os
import resource
import shutil
import stat
import sys
from typing import Any

MS_RDONLY, MS_NOSUID, MS_NODEV, MS_NOEXEC = 1, 2, 4, 8
MS_REMOUNT, MS_BIND, MS_REC, MS_PRIVATE = 32, 4096, 16384, 1 << 18
PR_SET_DUMPABLE, PR_SET_NO_NEW_PRIVS = 4, 38

from tavan_sandbox import seccomp  # noqa: E402 — imported before the chroot: the private root has no Python packages

libc = ctypes.CDLL(None, use_errno=True)


def fail(message: str) -> None:
    sys.stderr.write(f"TAVAN_JAIL_ERROR: {message}\n")
    sys.stderr.flush()
    os._exit(125)


def mount(
    source: str | None,
    target: str,
    fstype: str | None = None,
    flags: int = 0,
    data: str | None = None,
) -> None:
    res = libc.mount(
        source.encode() if source else None,
        target.encode(),
        fstype.encode() if fstype else None,
        ctypes.c_ulong(flags),
        data.encode() if data else None,
    )
    if res != 0:
        err = ctypes.get_errno()
        fail(f"mount {source} -> {target} ({fstype}): {os.strerror(err)}")


def bind_ro(source: str, target: str) -> None:
    if os.path.isdir(source):
        os.makedirs(target, exist_ok=True)
    else:
        os.makedirs(os.path.dirname(target), exist_ok=True)
        open(target, "a").close()
    mount(source, target, None, MS_BIND)
    mount(None, target, None, MS_BIND | MS_REMOUNT | MS_RDONLY | MS_NOSUID | MS_NODEV)


def build_root(spec: dict[str, Any]) -> None:
    root, uid, gid = spec["root"], spec["uid"], spec["gid"]
    mount(None, "/", None, MS_REC | MS_PRIVATE)
    os.makedirs(root, exist_ok=True)
    mount("tmpfs", root, "tmpfs", MS_NOSUID | MS_NODEV, "size=8m,mode=755")
    for path in spec["ro_binds"]:
        if os.path.islink(path):  # merged /usr: /bin -> usr/bin
            os.symlink(os.readlink(path), root + path)
        elif os.path.exists(path):
            bind_ro(path, root + path)
    os.makedirs(root + "/etc", exist_ok=True)
    with open(root + "/etc/passwd", "w") as f:
        f.write(
            f"root:x:0:0:root:/nonexistent:/bin/false\nrunner:x:{uid}:{gid}:runner:/work:/bin/false\n"
        )
    with open(root + "/etc/group", "w") as f:
        f.write(f"root:x:0:\nrunner:x:{gid}:\n")
    for path in spec["ro_files"]:
        if os.path.exists(path):
            bind_ro(path, root + path)
    os.makedirs(root + "/dev", exist_ok=True)
    for dev in ("null", "zero", "urandom", "random"):
        open(f"{root}/dev/{dev}", "a").close()
        mount(f"/dev/{dev}", f"{root}/dev/{dev}", None, MS_BIND)
    os.makedirs(root + "/proc", exist_ok=True)
    mount("proc", root + "/proc", "proc", MS_NOSUID | MS_NODEV | MS_NOEXEC)
    size = f"size={spec['tmpfs_mb']}m,mode=700,uid={uid},gid={gid}"
    for target in ("/work", "/tmp"):
        os.makedirs(root + target, exist_ok=True)
        mount("tmpfs", root + target, "tmpfs", MS_NOSUID | MS_NODEV, size)
    # the candidate's files, staged by the supervisor, become theirs inside /work
    for name in os.listdir(spec["stage"]):
        shutil.copy2(os.path.join(spec["stage"], name), os.path.join(root, "work", name))
        os.chown(os.path.join(root, "work", name), uid, gid)
    if spec.get("go_cache"):  # warm build cache underneath, writes land in the run's tmpfs
        up, wk, merged = root + "/work/.gc-up", root + "/work/.gc-wk", root + "/work/gocache"
        for d in (up, wk, merged):
            os.makedirs(d, exist_ok=True)
        mount(
            "overlay",
            merged,
            "overlay",
            0,
            f"lowerdir={spec['go_cache']},upperdir={up},workdir={wk}",
        )
        for d in (up, wk, merged, root + "/work/gopath"):
            os.makedirs(d, exist_ok=True)
            os.chown(d, uid, gid)
    os.makedirs(root + "/out", exist_ok=True)
    os.chmod(spec["out"], 0o700)
    mount(spec["out"], root + "/out", None, MS_BIND)
    os.chroot(root)
    os.chdir("/work")


def drop(spec: dict[str, Any]) -> None:
    uid, gid = spec["uid"], spec["gid"]
    if os.geteuid() == 0:
        os.setgroups([])
        os.setgid(gid)
        os.setuid(uid)
        if os.geteuid() == 0 or os.getuid() == 0:
            fail("privileges were not dropped")
    libc.prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0)
    libc.prctl(PR_SET_DUMPABLE, 0, 0, 0, 0)
    drop_bounding_set()


PR_CAPBSET_DROP = 24


def drop_bounding_set() -> None:
    """No capability can come back through a file capability or a setuid binary: empty the bounding set too (defence in depth
    next to ``no_new_privs`` and the unprivileged uid; needs CAP_SETPCAP, which the root side still holds before it drops)."""
    for cap in range(0, 64):
        if libc.prctl(PR_CAPBSET_DROP, cap, 0, 0, 0) != 0:
            break  # past the last capability the kernel knows (EINVAL), or not permitted: the other layers still hold


def limit(which: int, soft: int, hard: int | None = None) -> None:
    resource.setrlimit(which, (soft, soft if hard is None else hard))


def apply_limits(lim: dict[str, Any]) -> None:
    limit(resource.RLIMIT_CORE, 0)
    limit(resource.RLIMIT_CPU, lim["cpu_s"], lim["cpu_s"] + 1)
    limit(resource.RLIMIT_FSIZE, lim["fsize_mb"] * 1024 * 1024)
    limit(resource.RLIMIT_NPROC, lim["nproc"])
    limit(resource.RLIMIT_NOFILE, lim["nofile"])
    limit(resource.RLIMIT_STACK, lim["stack_mb"] * 1024 * 1024)
    if lim["as_mb"]:
        limit(resource.RLIMIT_AS, lim["as_mb"] * 1024 * 1024)


def drop_bounding_set_first(spec: dict[str, Any]) -> None:
    """While still root (CAP_SETPCAP), so the bounding set really empties; ``drop`` repeats it harmlessly afterwards."""
    if os.geteuid() == 0:
        drop_bounding_set()


def install_seccomp() -> None:
    if not seccomp.install(libc):
        sys.stderr.write("warning: no seccomp table for this architecture\n")


def collect(spec: dict[str, Any], status: int) -> None:
    """Root side, after the program ended: record how it ended and copy out the build artifacts
    (regular files only, never through a symlink, size-capped). The candidate cannot reach /out:
    it is root-only and the program runs as another uid."""
    out = "/out" if spec["isolation"] == "namespaces" else spec["out"]
    work = "/work" if spec["isolation"] == "namespaces" else spec["workdir"]
    with open(os.path.join(out, "status.json"), "w") as f:
        json.dump(
            {
                "exit": os.WEXITSTATUS(status) if os.WIFEXITED(status) else None,
                "signal": os.WTERMSIG(status) if os.WIFSIGNALED(status) else None,
            },
            f,
        )
    for name in os.listdir(work) if spec["collect"] else []:
        if not any(fnmatch.fnmatchcase(name, pattern) for pattern in spec["collect"]):
            continue
        path = os.path.join(work, name)
        try:
            st = os.lstat(path)
            if not stat.S_ISREG(st.st_mode) or st.st_size > 32 * 1024 * 1024:
                continue
            fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
            with os.fdopen(fd, "rb") as src, open(os.path.join(out, name), "wb") as dst:
                shutil.copyfileobj(src, dst)
            os.chmod(os.path.join(out, name), 0o755)
        except OSError:
            continue


def main() -> None:
    spec = json.loads(sys.argv[1])
    try:
        if spec["isolation"] == "namespaces":
            build_root(spec)
        else:
            os.chdir(spec["workdir"])
        pid = os.fork()
        if pid == 0:
            try:
                drop_bounding_set_first(spec)
                drop(spec)
                apply_limits(spec["limits"])
                install_seccomp()
                os.execve(spec["argv"][0], spec["argv"], spec["env"])
            except OSError as exc:
                sys.stderr.write(f"cannot start the program: {exc}\n")
                os._exit(127)
        _, status = os.waitpid(pid, 0)
        collect(spec, status)
        os._exit(0)
    except OSError as exc:
        fail(f"{type(exc).__name__}: {exc}")


if __name__ == "__main__":
    main()
