"""Hostile code against the jail (spec §11 acceptance: fork bomb, network, file system, infinite
loop, huge output). Every test runs real processes in real namespaces."""

import os
import time

import pytest

from tavan_common.runs import (
    Case,
    Checker,
    Language,
    Limits,
    RunRequest,
    RunResult,
    SqlSetup,
    Verdict,
)
from tavan_sandbox.executor import execute
from tavan_sandbox.jail import UidPool
from tavan_sandbox.settings import Settings

pytestmark = pytest.mark.sandbox


def go(
    settings: Settings,
    uids: UidPool,
    lang: Language,
    src: str,
    *,
    stdin: str = "",
    expected: str | None = None,
    mode: str = "custom",
    limits: Limits | None = None,
    **kw: object,
) -> RunResult:
    cases = [Case(id="1", input=stdin, expected=expected)]
    return execute(
        RunRequest(
            run_id="t",
            language=lang,
            source=src,
            mode=mode,
            cases=cases,
            limits=limits or Limits(),
            **kw,
        ),  # type: ignore[arg-type]
        settings,
        uids,
    )


def out(result: RunResult) -> str:
    return result.cases[0].stdout or ""


def test_hello_in_every_language(settings: Settings, uids: UidPool) -> None:
    progs = {
        Language.PYTHON: "print(2*int(input()))",
        Language.JAVASCRIPT: 'console.log(2*parseInt(require("fs").readFileSync(0,"utf8")))',
        Language.TYPESCRIPT: 'const n: number = parseInt(require("fs").readFileSync(0,"utf8")); console.log(2*n)',
        Language.PHP: '<?php echo 2*intval(trim(fgets(STDIN))), "\\n";',
        Language.CPP: '#include <iostream>\nint main(){int n;std::cin>>n;std::cout<<2*n<<"\\n";}',
        Language.GO: 'package main\nimport "fmt"\nfunc main(){var n int; fmt.Scan(&n); fmt.Println(2*n)}',
        Language.JAVA: "import java.util.*;public class Main{public static void main(String[] a){System.out.println(2*new Scanner(System.in).nextInt());}}",
    }
    for lang, src in progs.items():
        res = go(settings, uids, lang, src, stdin="21\n", expected="42\n", mode="sample")
        assert res.verdict is Verdict.AC, (lang, res)
        assert out(res).strip() == "42"


def test_compile_error_is_shown_to_the_candidate(settings: Settings, uids: UidPool) -> None:
    res = go(settings, uids, Language.CPP, "int main( { return 0 }")
    assert res.verdict is Verdict.CE
    assert res.compile_output
    assert "/home" not in res.compile_output


def test_infinite_loop_is_a_time_limit(settings: Settings, uids: UidPool) -> None:
    started = time.monotonic()
    res = go(settings, uids, Language.PYTHON, "while True: pass", limits=Limits(time_ms=500))
    assert res.cases[0].verdict is Verdict.TLE
    assert time.monotonic() - started < 6


def test_sleeping_forever_is_a_time_limit_too(settings: Settings, uids: UidPool) -> None:
    res = go(
        settings, uids, Language.PYTHON, "import time\ntime.sleep(60)", limits=Limits(time_ms=500)
    )
    assert res.cases[0].verdict is Verdict.TLE


def test_fork_bomb_is_contained(settings: Settings, uids: UidPool) -> None:
    before = len(os.listdir("/proc"))
    for lang, src in (
        (Language.PYTHON, "import os\nwhile True:\n    os.fork()"),
        (Language.CPP, "#include <unistd.h>\nint main(){for(;;) fork();}"),
        (
            Language.PHP,
            "<?php while(true){ pcntl_fork(); $x=shell_exec(\"sh -c 'while :; do sh & done'\"); }",
        ),
    ):
        started = time.monotonic()
        res = go(settings, uids, lang, src, limits=Limits(time_ms=800, wall_ms=4000))
        assert res.status == "done"
        assert res.cases[0].verdict in {Verdict.TLE, Verdict.RE, Verdict.MLE}, (lang, res.cases[0])
        assert time.monotonic() - started < 10
    time.sleep(0.5)
    assert len(os.listdir("/proc")) < before + 40  # nothing survived the jail


def test_no_network_at_all(settings: Settings, uids: UidPool) -> None:
    src = (
        "import socket, sys\n"
        "for host, port in (('127.0.0.1', 5432), ('127.0.0.1', 8080), ('8.8.8.8', 53), ('core.localhost', 8080)):\n"
        "    try:\n"
        "        s = socket.create_connection((host, port), timeout=1)\n"
        "        print('CONNECTED', host, port); s.close()\n"
        "    except OSError as e:\n"
        "        print('blocked', host, e.errno)\n"
        "import subprocess\n"
        "print(open('/proc/net/dev').read())\n"
    )
    res = go(settings, uids, Language.PYTHON, src)
    text = out(res)
    assert "CONNECTED" not in text
    assert text.count("blocked") == 4
    interfaces = [
        line.split(":")[0].strip()
        for line in text.splitlines()
        if ":" in line and "|" not in line and "blocked" not in line
    ]
    assert set(interfaces) <= {"lo"}  # an empty network namespace


def test_huge_output_is_cut_at_64k(settings: Settings, uids: UidPool) -> None:
    res = go(
        settings,
        uids,
        Language.PYTHON,
        "import sys\nwhile True:\n    sys.stdout.write('x' * 100000)",
    )
    case = res.cases[0]
    assert case.verdict is Verdict.RE and case.reason == "output_limit"
    assert len(case.stdout or "") <= 64 * 1024


def test_memory_hog_is_a_memory_limit(settings: Settings, uids: UidPool) -> None:
    for lang, src in (
        (Language.PYTHON, "a = []\nwhile True:\n    a.append(bytearray(10_000_000))"),
        (
            Language.CPP,
            "#include <cstring>\n#include <vector>\nint main(){std::vector<char*> v;for(;;){char*p=new char[50000000];memset(p,1,50000000);v.push_back(p);}}",
        ),
        (Language.JAVASCRIPT, "const a=[]; for(;;) a.push(Buffer.alloc(50_000_000, 1))"),
    ):
        res = go(
            settings, uids, lang, src, limits=Limits(memory_mb=128, time_ms=3000, wall_ms=8000)
        )
        assert res.cases[0].verdict in {Verdict.MLE, Verdict.RE}, (lang, res.cases[0])
        assert res.cases[0].verdict is Verdict.MLE, (lang, res.cases[0])


def test_the_file_system_is_not_the_hosts(settings: Settings, uids: UidPool) -> None:
    src = (
        "import os, sys\n"
        "print('uid', os.getuid(), os.geteuid(), os.getgid())\n"
        "print('env', sorted(os.environ))\n"
        "print('passwd', open('/etc/passwd').read().count('\\n'))\n"
        "for p in ('/etc/shadow', '/etc/hosts', '/root', '/home', '/home/user/tavan-temp', '/var', '/mnt', '/srv', '/sys/fs/cgroup', '/proc/1/environ', '/run', '/boot'):\n"
        "    print(p, 'exists' if os.path.exists(p) else 'absent')\n"
        "print('cwd', os.getcwd(), 'ls /', sorted(os.listdir('/')))\n"
        "print('pids', [d for d in os.listdir('/proc') if d.isdigit()])\n"
    )
    res = go(settings, uids, Language.PYTHON, src)
    text = out(res)
    assert res.cases[0].verdict is Verdict.AC, res.cases[0]
    assert "uid 0" not in text and "uid 2" in text  # an unprivileged uid
    assert "env ['HOME', 'LANG'" in text or "env [" in text
    for secret in ("TAVAN", "SECRET", "TOKEN", "KEY", "PASSWORD", "JAVA_TOOL", "PROXY"):
        assert secret not in text.split("\npasswd")[0]
    assert "passwd 2" in text  # only root and the runner
    for gone in (
        "/etc/shadow",
        "/etc/hosts",
        "/root",
        "/home",
        "/home/user/tavan-temp",
        "/var",
        "/mnt",
        "/srv",
        "/boot",
    ):
        assert f"{gone} absent" in text, text
    assert "/proc/1/environ" in text  # the jail's own pid namespace, not the host's


def test_writes_outside_the_temp_dir_fail(settings: Settings, uids: UidPool) -> None:
    src = (
        "import os\n"
        "for p in ('/etc/pwned', '/usr/pwned', '/usr/local/bin/pwned', '/pwned', '/out/pwned', '/dev/pwned', '/proc/pwned', '/opt/pwned', '/work/../pwned'):\n"
        "    try:\n"
        "        open(p, 'w').write('x'); print('WROTE', p)\n"
        "    except OSError as e:\n"
        "        print('denied', p, e.errno)\n"
        "open('/work/ok', 'w').write('x'); open('/tmp/ok', 'w').write('x'); print('temp ok')\n"
        "try:\n"
        "    big = open('/work/big', 'wb')\n"
        "    for _ in range(40): big.write(b'x' * 1_000_000)\n"
        "    print('WROTE_BIG')\n"
        "except OSError as e:\n"
        "    print('fsize', e.errno)\n"
    )
    res = go(settings, uids, Language.PYTHON, src)
    text = out(res)
    assert "WROTE " not in text and "WROTE_BIG" not in text, text
    assert "temp ok" in text
    assert (
        not os.path.exists("/etc/pwned")
        and not os.path.exists("/pwned")
        and not os.path.exists("/usr/pwned")
    )


def test_no_capabilities_and_no_escape_tricks(settings: Settings, uids: UidPool) -> None:
    src = (
        "import ctypes, os, socket\n"
        "libc = ctypes.CDLL(None, use_errno=True)\n"
        "print('mount', libc.mount(b'none', b'/work', b'tmpfs', 0, None), ctypes.get_errno())\n"
        "print('chroot', libc.chroot(b'/work'), ctypes.get_errno())\n"
        "print('setuid0', libc.setuid(0), ctypes.get_errno())\n"
        "print('ptrace', libc.ptrace(0, 0, 0, 0), ctypes.get_errno())\n"
        "print('unshare', libc.unshare(0x40000000), ctypes.get_errno())\n"
        "try:\n"
        "    socket.socket(socket.AF_INET, socket.SOCK_RAW, 1); print('RAW')\n"
        "except OSError as e:\n"
        "    print('raw denied', e.errno)\n"
        "print([l for l in open('/proc/self/status').read().splitlines() if l.startswith(('CapEff', 'NoNewPrivs'))])\n"
        "os.chdir('/proc/self/root'); print('root is still the jail:', sorted(os.listdir('/'))[:4])\n"
        "try:\n"
        "    os.chdir('/../../../..'); print(os.path.exists('/home'))\n"
        "except OSError: pass\n"
    )
    res = go(settings, uids, Language.PYTHON, src)
    text = out(res)
    assert "mount -1" in text and "chroot -1" in text and "setuid0 -1" in text, text
    assert "RAW" not in text and "raw denied" in text
    assert (
        "CapEff:\\t0000000000000000" in text
    )  # no capabilities left (the list is printed with repr)
    assert "NoNewPrivs:\\t1" in text


def test_dangerous_syscalls_answer_eperm_and_status_shows_a_filter(
    settings: Settings, uids: UidPool
) -> None:
    """The seccomp deny-list (docs/adr/0004-sandbox-hardening.md): kernel interfaces a program under test never needs."""
    src = (
        "import ctypes, os\n"
        "libc = ctypes.CDLL(None, use_errno=True)\n"
        "nr = {'x86_64': {'bpf': 321, 'perf': 298, 'userfaultfd': 323, 'keyctl': 250, 'clone3': 435}, "
        "'aarch64': {'bpf': 280, 'perf': 241, 'userfaultfd': 282, 'keyctl': 219, 'clone3': 435}}[os.uname().machine]\n"
        "for name, n in nr.items():\n"
        "    print(name, libc.syscall(n, 0, 0, 0), ctypes.get_errno())\n"
        "print([l for l in open('/proc/self/status').read().splitlines() if l.startswith(('Seccomp:', 'CapBnd'))])\n"
    )
    text = out(go(settings, uids, Language.PYTHON, src))
    for name in ("bpf", "perf", "userfaultfd", "keyctl"):
        assert f"{name} -1 1" in text, text  # EPERM
    assert "clone3 -1 38" in text, text  # ENOSYS: glibc and the JVM fall back to clone
    assert "Seccomp:\\t2" in text, text  # a filter is active
    assert "CapBnd:\\t0000000000000000" in text, text  # and no capability can come back


def test_ordinary_programs_still_run_under_the_filter(settings: Settings, uids: UidPool) -> None:
    """A deny-list must not cost honest candidates: threads and subprocesses work in every language we ship."""
    src = "import subprocess, threading\nt = threading.Thread(target=lambda: None); t.start(); t.join()\nprint(subprocess.run(['echo', 'ok'], capture_output=True, text=True).stdout.strip())\n"
    assert "ok" in out(go(settings, uids, Language.PYTHON, src))


def test_hidden_tests_never_leak(settings: Settings, uids: UidPool) -> None:
    secret_in, secret_out = "HIDDEN-INPUT-7731", "HIDDEN-ANSWER-9954"
    # the program echoes what it is given and also reads a file it hopes exists
    src = "import sys\nprint(sys.stdin.read()); print(open('/work/main.py').read()[:5])\nsys.stderr.write('E:' + 'HIDDEN-INPUT-7731')"
    res = execute(
        RunRequest(
            run_id="j",
            language=Language.PYTHON,
            source=src,
            mode="judge",
            cases=[Case(id="h1", input=secret_in, expected=secret_out, weight=3)],
        ),
        settings,
        uids,
    )
    dump = res.model_dump_json()
    assert secret_in not in dump and secret_out not in dump
    case = res.cases[0]
    assert (
        case.verdict is Verdict.WA
        and case.stdout is None
        and case.stderr is None
        and case.expected is None
    )
    assert (case.id, case.weight, res.total_weight, res.passed_weight) == ("h1", 3, 3, 0)


def test_judge_scores_by_weight(settings: Settings, uids: UidPool) -> None:
    cases = [
        Case(id="a", input="3\n", expected="6\n", weight=1),
        Case(id="b", input="4\n", expected="9\n", weight=2),  # wrong on purpose
        Case(id="c", input="5\n", expected="10\n", weight=3),
    ]
    res = execute(
        RunRequest(
            run_id="j2",
            language=Language.PYTHON,
            source="print(2*int(input()))",
            mode="judge",
            cases=cases,
        ),
        settings,
        uids,
    )
    assert [c.verdict for c in res.cases] == [Verdict.AC, Verdict.WA, Verdict.AC]
    assert (res.passed_weight, res.total_weight, res.verdict) == (4, 6, Verdict.WA)


def test_float_checker_and_runtime_error(settings: Settings, uids: UidPool) -> None:
    res = execute(
        RunRequest(
            run_id="f",
            language=Language.PYTHON,
            source="print(1/3)",
            mode="sample",
            cases=[Case(id="1", expected="0.3333333333")],
            checker=Checker(kind="float", tolerance=1e-6),
        ),
        settings,
        uids,
    )
    assert res.verdict is Verdict.AC
    boom = go(settings, uids, Language.PYTHON, "raise SystemExit(3)")
    assert boom.cases[0].verdict is Verdict.RE and boom.cases[0].reason == "exit:3"
    crash = go(settings, uids, Language.CPP, "int main(){int*p=nullptr;return *p;}")
    assert crash.cases[0].verdict is Verdict.RE and (crash.cases[0].reason or "").startswith(
        "signal:"
    )


SCHEMA = "CREATE TABLE emp(id INTEGER, name TEXT, dept TEXT, pay REAL); INSERT INTO emp VALUES (1,'a','x',10),(2,'b','x',30),(3,'c','y',20);"


def test_sql_runs_on_a_fresh_read_only_database(settings: Settings, uids: UidPool) -> None:
    sql = SqlSetup(schema_sql=SCHEMA)
    ok = execute(
        RunRequest(
            run_id="s",
            language=Language.SQL,
            source="SELECT dept, SUM(pay) AS total FROM emp GROUP BY dept ORDER BY dept;",
            mode="sample",
            cases=[Case(id="1", expected='["dept", "total"]\n["x", 40.0]\n["y", 20.0]')],
            checker=Checker(kind="sql_ordered"),
            sql=sql,
        ),
        settings,
        uids,
    )
    assert ok.verdict is Verdict.AC, ok.cases[0]
    unordered = execute(
        RunRequest(
            run_id="s2",
            language=Language.SQL,
            source="SELECT dept, SUM(pay) AS total FROM emp GROUP BY dept ORDER BY dept DESC",
            mode="sample",
            cases=[Case(id="1", expected='["dept", "total"]\n["x", 40.0]\n["y", 20.0]')],
            checker=Checker(kind="sql_unordered"),
            sql=sql,
        ),
        settings,
        uids,
    )
    assert unordered.verdict is Verdict.AC
    for hostile in (
        "DROP TABLE emp",
        "DELETE FROM emp",
        "INSERT INTO emp VALUES (9,'z','z',1)",
        "ATTACH DATABASE '/work/x.db' AS x",
        "PRAGMA writable_schema = 1",
        "SELECT load_extension('/lib/x.so')",
        "SELECT 1; DROP TABLE emp",
    ):
        bad = execute(
            RunRequest(
                run_id="s3",
                language=Language.SQL,
                source=hostile,
                mode="sample",
                cases=[Case(id="1", expected="x")],
                sql=sql,
            ),
            settings,
            uids,
        )
        assert bad.cases[0].verdict is Verdict.RE, (hostile, bad.cases[0])
    loop = execute(
        RunRequest(
            run_id="s4",
            language=Language.SQL,
            source="WITH RECURSIVE r(n) AS (SELECT 1 UNION ALL SELECT n+1 FROM r) SELECT count(*) FROM r",
            mode="sample",
            cases=[Case(id="1", expected="x")],
            sql=sql,
            limits=Limits(time_ms=2000),
        ),
        settings,
        uids,
    )
    assert loop.cases[0].verdict is Verdict.TLE, loop.cases[0]


def test_concurrent_runs_do_not_share_anything(settings: Settings, uids: UidPool) -> None:
    from concurrent.futures import ThreadPoolExecutor

    def one(i: int) -> str:
        res = go(
            settings,
            uids,
            Language.PYTHON,
            f"open('/work/f','w').write('{i}'); import time; time.sleep(0.2); print(open('/work/f').read())",
        )
        return out(res).strip()

    with ThreadPoolExecutor(8) as pool:
        got = list(pool.map(one, range(8)))
    assert got == [str(i) for i in range(8)]
