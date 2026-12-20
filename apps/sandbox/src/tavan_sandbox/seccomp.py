"""A seccomp-BPF deny-list for the program under test (docs/adr/0004-sandbox-hardening.md).

The jail already removes the network (an empty net namespace), the host file system (a private root), every
capability (an unprivileged uid with ``no_new_privs``), and bounds processes, memory and time. This adds the
engine-style syscall filter the hardening ADR of Core's sandbox providers lists: kernel interfaces a program under
test never needs and that have been escape routes (ptrace, mount, namespaces, bpf, perf, keyrings, module loading,
user-space page-fault handling, the clock). They answer ``EPERM`` (``ENOSYS`` for ``clone3``, so libc and the JVM fall
back to ``clone``); a wrong architecture is killed. It is a deny-list on purpose: the six languages need a long and
shifting list of ordinary syscalls, and an allow-list that is one runtime update behind would fail honest candidates.

The filter is plain BPF handed to ``prctl(PR_SET_SECCOMP)`` through ctypes: no extra dependency in the image.
"""

import ctypes
import platform
import struct

PR_SET_SECCOMP = 22
SECCOMP_MODE_FILTER = 2
SECCOMP_RET_ALLOW = 0x7FFF0000
SECCOMP_RET_KILL_PROCESS = 0x80000000
SECCOMP_RET_ERRNO = 0x00050000
EPERM, ENOSYS = 1, 38

AUDIT_ARCH = {"x86_64": 0xC000003E, "aarch64": 0xC00000B7}

# name -> number, per architecture (include/uapi/asm/unistd.h)
SYSCALLS: dict[str, dict[str, int]] = {
    "x86_64": {
        "ptrace": 101,
        "process_vm_readv": 310,
        "process_vm_writev": 311,
        "mount": 165,
        "umount2": 166,
        "pivot_root": 155,
        "chroot": 161,
        "setns": 308,
        "unshare": 272,
        "kexec_load": 246,
        "kexec_file_load": 320,
        "init_module": 175,
        "finit_module": 313,
        "delete_module": 176,
        "bpf": 321,
        "perf_event_open": 298,
        "userfaultfd": 323,
        "keyctl": 250,
        "add_key": 248,
        "request_key": 249,
        "reboot": 169,
        "swapon": 167,
        "swapoff": 168,
        "acct": 163,
        "syslog": 103,
        "iopl": 172,
        "ioperm": 173,
        "open_by_handle_at": 304,
        "name_to_handle_at": 303,
        "lookup_dcookie": 212,
        "quotactl": 179,
        "settimeofday": 164,
        "clock_settime": 227,
        "clock_adjtime": 305,
        "adjtimex": 159,
        "sethostname": 170,
        "setdomainname": 171,
        "move_pages": 279,
        "clone3": 435,
    },
    "aarch64": {
        "ptrace": 117,
        "process_vm_readv": 270,
        "process_vm_writev": 271,
        "mount": 40,
        "umount2": 39,
        "pivot_root": 41,
        "chroot": 51,
        "setns": 268,
        "unshare": 97,
        "kexec_load": 104,
        "kexec_file_load": 294,
        "init_module": 105,
        "finit_module": 273,
        "delete_module": 106,
        "bpf": 280,
        "perf_event_open": 241,
        "userfaultfd": 282,
        "keyctl": 219,
        "add_key": 217,
        "request_key": 218,
        "reboot": 142,
        "swapon": 224,
        "swapoff": 225,
        "acct": 89,
        "syslog": 116,
        "open_by_handle_at": 265,
        "name_to_handle_at": 264,
        "quotactl": 60,
        "settimeofday": 170,
        "clock_settime": 112,
        "clock_adjtime": 266,
        "adjtimex": 171,
        "sethostname": 161,
        "setdomainname": 162,
        "move_pages": 239,
        "clone3": 435,
    },
}

BPF_LD_W_ABS, BPF_JEQ_K, BPF_RET_K = 0x20, 0x15, 0x06


def _insn(code: int, jt: int, jf: int, k: int) -> bytes:
    return struct.pack("HBBI", code, jt, jf, k)


def program(arch: str | None = None) -> bytes:
    """The filter as ``struct sock_filter[]`` bytes (testable without installing it)."""
    arch = arch or platform.machine()
    table = SYSCALLS[arch]
    out = [
        _insn(BPF_LD_W_ABS, 0, 0, 4),  # seccomp_data.arch
        _insn(BPF_JEQ_K, 1, 0, AUDIT_ARCH[arch]),
        _insn(BPF_RET_K, 0, 0, SECCOMP_RET_KILL_PROCESS),
        _insn(BPF_LD_W_ABS, 0, 0, 0),  # seccomp_data.nr
    ]
    for name, number in table.items():
        out.append(_insn(BPF_JEQ_K, 0, 1, number))
        out.append(
            _insn(BPF_RET_K, 0, 0, SECCOMP_RET_ERRNO | (ENOSYS if name == "clone3" else EPERM))
        )
    out.append(_insn(BPF_RET_K, 0, 0, SECCOMP_RET_ALLOW))
    return b"".join(out)


class _SockFprog(ctypes.Structure):
    _fields_ = [("len", ctypes.c_ushort), ("filter", ctypes.c_void_p)]


def install(libc: ctypes.CDLL) -> bool:
    """Install the filter on this process (and its children). ``False`` on an architecture without a table."""
    machine = platform.machine()
    if machine not in SYSCALLS:
        return False
    blob = program(machine)
    buffer = ctypes.create_string_buffer(blob, len(blob))
    prog = _SockFprog(len(blob) // 8, ctypes.cast(buffer, ctypes.c_void_p))
    return bool(libc.prctl(PR_SET_SECCOMP, SECCOMP_MODE_FILTER, ctypes.byref(prog), 0, 0) == 0)
