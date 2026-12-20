"""Languages and how to compile and run them (spec §3 "languages and versions").

Everything here runs *inside* the jail, as an unprivileged user, with no network. The compiler or
interpreter paths are resolved on the host at start-up and made visible read-only in the jail.
"""

import os
import shutil
import subprocess
from dataclasses import dataclass, field
from functools import cache

from tavan_common.runs import Language


@dataclass(frozen=True)
class Toolchain:
    language: Language
    label: str
    filename: str
    compile: tuple[str, ...] | None  # argv template; ``{src}`` is the source file
    run: tuple[str, ...]  # argv template; ``{mem}`` is the memory limit in MB
    version_cmd: tuple[str, ...]
    # address-space limit multiplier of ``memory_mb`` (0 = none; the RSS watchdog still applies):
    # runtimes that reserve large virtual ranges (Go, Java, Node) cannot live under RLIMIT_AS.
    as_factor: int = 3
    compile_mem_mb: int = 1024
    env: dict[str, str] = field(default_factory=dict)
    extra_ro_binds: tuple[str, ...] = ()


def _which(name: str) -> str:
    return shutil.which(name) or name


def _python() -> str:
    """A system interpreter that the jail can see (never this worker's own virtualenv)."""
    for path in ("/usr/local/bin/python3", "/usr/bin/python3"):
        if os.path.exists(path):
            return path
    return _which("python3")


def toolchains() -> dict[Language, Toolchain]:
    node = _which("node")
    return {
        Language.PYTHON: Toolchain(
            Language.PYTHON,
            "Python",
            "main.py",
            None,
            (_python(), "-I", "-B", "{src}"),
            (_python(), "--version"),
        ),
        Language.JAVASCRIPT: Toolchain(
            Language.JAVASCRIPT,
            "JavaScript (Node.js)",
            "main.js",
            None,
            (node, "--max-old-space-size={mem}", "{src}"),
            (node, "--version"),
            as_factor=0,
        ),
        Language.TYPESCRIPT: Toolchain(
            Language.TYPESCRIPT,
            "TypeScript (Node.js, types stripped)",
            "main.ts",
            None,
            (
                node,
                "--max-old-space-size={mem}",
                "--experimental-strip-types",
                "--no-warnings",
                "{src}",
            ),
            (node, "--version"),
            as_factor=0,
        ),
        Language.JAVA: Toolchain(
            Language.JAVA,
            "Java",
            "Main.java",
            (_which("javac"), "-J-Xmx512m", "-encoding", "UTF-8", "{src}"),
            (
                _which("java"),
                "-Xmx{mem}m",
                "-Xss16m",
                "-XX:+UseSerialGC",
                "-XX:TieredStopAtLevel=1",
                "-Xshare:auto",
                "-cp",
                ".",
                "Main",
            ),
            (_which("java"), "-version"),
            as_factor=0,
            compile_mem_mb=1024,
        ),
        Language.GO: Toolchain(
            Language.GO,
            "Go",
            "main.go",
            (_which("go"), "build", "-o", "main", "{src}"),
            ("./main",),
            (_which("go"), "version"),
            as_factor=0,
            env={
                "CGO_ENABLED": "0",
                "GOFLAGS": "-trimpath -buildvcs=false",
                "GOTOOLCHAIN": "local",
                "GOPATH": "/work/gopath",
                "GOCACHE": "/work/gocache",
                "GOROOT_FINAL": "/usr/local/go",
            },
        ),
        Language.CPP: Toolchain(
            Language.CPP,
            "C++ (GNU g++, C++20)",
            "main.cpp",
            (_which("g++"), "-O2", "-std=c++20", "-pipe", "-o", "main", "{src}"),
            ("./main",),
            (_which("g++"), "--version"),
        ),
        Language.PHP: Toolchain(
            Language.PHP,
            "PHP",
            "main.php",
            None,
            (
                _which("php"),
                "-n",
                "-d",
                "memory_limit={mem}M",
                "-d",
                "display_errors=stderr",
                "{src}",
            ),
            (_which("php"), "--version"),
        ),
        Language.SQL: Toolchain(
            Language.SQL,
            "SQL (SQLite)",
            "query.sql",
            None,
            (_python(), "-I", "-B", "{src}"),
            (_python(), "-c", "import sqlite3;print('SQLite', sqlite3.sqlite_version)"),
        ),
    }


@cache
def version_of(language: Language) -> str:
    tool = toolchains()[language]
    try:
        out = subprocess.run(
            tool.version_cmd, capture_output=True, text=True, timeout=10, check=False
        )
    except OSError, subprocess.SubprocessError:
        return "unavailable"
    text = (out.stdout + out.stderr).strip().splitlines()
    return next((line for line in text if line and "Picked up" not in line), "unknown")[:80]


def catalogue() -> list[dict[str, str]]:
    """What ``GET /v1/languages`` shows: id, label, starter file name and the toolchain version."""
    return [
        {
            "id": lang.value,
            "label": tool.label,
            "filename": tool.filename,
            "version": version_of(lang),
        }
        for lang, tool in toolchains().items()
    ]


WARM_GO = """package main

import (
\t"bufio"
\t"fmt"
\t"math"
\t"os"
\t"sort"
\t"strconv"
\t"strings"
\t"errors"
\t"bytes"
\t"time"
\t"unicode"
\t"container/heap"
\t"math/big"
)

var _ = []any{bufio.NewReader, math.Pi, os.Stdin, sort.Ints, strconv.Itoa, strings.Fields, errors.New, bytes.NewBuffer, time.Now, unicode.IsLetter, heap.Init, big.NewInt}

func main() { fmt.Println("warm") }
"""


def warm_go_cache(directory: str) -> bool:
    """Compile the packages candidates usually import once, into a cache every run mounts
    read-only underneath its own writable layer (a cold ``go build`` costs 4 s of CPU)."""
    import tempfile

    go = shutil.which("go")
    if go is None:
        return False
    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, "main.go")
        with open(src, "w") as f:
            f.write(WARM_GO)
        env = {
            "PATH": os.environ.get("PATH", ""),
            "HOME": tmp,
            "GOCACHE": directory,
            "CGO_ENABLED": "0",
            "GOFLAGS": "-trimpath -buildvcs=false",
            "GOTOOLCHAIN": "local",
        }
        os.makedirs(directory, exist_ok=True)
        done = subprocess.run(
            [go, "build", "-o", os.path.join(tmp, "main"), src],
            env=env,
            capture_output=True,
            timeout=300,
            check=False,
        )
    subprocess.run(["chmod", "-R", "a+rX", directory], check=False)
    return done.returncode == 0
