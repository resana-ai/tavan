"""The filter's BPF is well-formed (no root needed)."""

import struct

import pytest

from tavan_sandbox.seccomp import (
    AUDIT_ARCH,
    SECCOMP_RET_ALLOW,
    SECCOMP_RET_KILL_PROCESS,
    SYSCALLS,
    program,
)


@pytest.mark.parametrize("arch", sorted(SYSCALLS))
def test_program_checks_the_architecture_first_and_allows_by_default(arch: str) -> None:
    blob = program(arch)
    instructions = [struct.unpack("HBBI", blob[i : i + 8]) for i in range(0, len(blob), 8)]
    assert instructions[0] == (0x20, 0, 0, 4)  # load seccomp_data.arch
    assert instructions[1] == (0x15, 1, 0, AUDIT_ARCH[arch])
    assert instructions[2] == (
        0x06,
        0,
        0,
        SECCOMP_RET_KILL_PROCESS,
    )  # a foreign architecture is killed
    assert instructions[-1] == (0x06, 0, 0, SECCOMP_RET_ALLOW)
    assert len(instructions) == 4 + 2 * len(SYSCALLS[arch]) + 1


def test_every_blocked_syscall_number_is_listed_once_per_architecture() -> None:
    for table in SYSCALLS.values():
        assert len(set(table.values())) == len(table)
        assert {"ptrace", "mount", "unshare", "setns", "bpf", "clone3"} <= set(table)
