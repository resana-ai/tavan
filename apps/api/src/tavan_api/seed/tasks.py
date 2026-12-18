"""Coding questions with hidden tests. Stdin/stdout tasks are language-agnostic (any sandbox
language solves them); SQL questions run on a sample SQLite database.

``hidden`` is what the sandbox runs; it is encrypted in the database and never leaves the API
(spec §11: "کلید پاسخ و تست‌های پنهان در هیچ پاسخ API یا بسته‌ی player وجود ندارند")."""

from typing import Any

STARTERS = {
    "python": "import sys\n\n\ndef main():\n    data = sys.stdin.read().split()\n    # TODO\n    print()\n\n\nmain()\n",
    "javascript": "const data = require('fs').readFileSync(0, 'utf8').split(/\\s+/).filter(Boolean);\n// TODO\nconsole.log();\n",
    "typescript": "const data: string[] = require('fs').readFileSync(0, 'utf8').split(/\\s+/).filter(Boolean);\n// TODO\nconsole.log();\n",
    "java": "import java.util.*;\n\npublic class Main {\n    public static void main(String[] args) {\n        Scanner in = new Scanner(System.in);\n        // TODO\n    }\n}\n",
    "go": 'package main\n\nimport (\n\t"bufio"\n\t"fmt"\n\t"os"\n)\n\nfunc main() {\n\tin := bufio.NewReader(os.Stdin)\n\t_ = in\n\tfmt.Println()\n}\n',
    "php": "<?php\n$data = preg_split('/\\s+/', trim(stream_get_contents(STDIN)));\n// TODO\necho \"\\n\";\n",
    "cpp": "#include <bits/stdc++.h>\nusing namespace std;\n\nint main() {\n    // TODO\n    return 0;\n}\n",
}
ALL_LANGS = ["python", "javascript", "typescript", "java", "go", "php", "cpp"]

TASKS: list[dict[str, Any]] = [
    {
        "key": "sum-even",
        "skill": "python.core",
        "difficulty": "easy",
        "body": "**مجموع اعداد زوج.** در ورودی ابتدا عدد `n` و سپس `n` عدد صحیح می‌آید. مجموع اعداد زوج را چاپ کنید.\n\nنمونه: ورودی `5` و `1 2 3 4 6` ← خروجی `12`.",
        "samples": [
            {"id": "s1", "input": "5\n1 2 3 4 6\n", "expected": "12\n"},
            {"id": "s2", "input": "3\n1 3 5\n", "expected": "0\n"},
        ],
        "hidden": [
            {"input": "1\n2\n", "expected": "2\n"},
            {"input": "4\n-2 -4 7 9\n", "expected": "-6\n", "weight": 2},
            {"input": "6\n10 20 30 1 1 1\n", "expected": "60\n"},
            {"input": "0\n", "expected": "0\n"},
        ],
    },
    {
        "key": "word-freq",
        "skill": "python.core",
        "difficulty": "medium",
        "body": "**پرتکرارترین کلمه.** یک خط متن (کلمات جدا با فاصله) داده می‌شود. پرتکرارترین کلمه را چاپ کنید؛ در صورت تساوی، کلمه‌ای که از نظر الفبایی کوچک‌تر است.",
        "samples": [
            {"id": "s1", "input": "b a b c a b\n", "expected": "b\n"},
            {"id": "s2", "input": "x y\n", "expected": "x\n"},
        ],
        "hidden": [
            {"input": "z z y y x\n", "expected": "y\n"},
            {"input": "a\n", "expected": "a\n"},
            {"input": "to be or not to be\n", "expected": "be\n", "weight": 2},
            {"input": "q q q w w e\n", "expected": "q\n"},
        ],
    },
    {
        "key": "balanced",
        "skill": "python.ds",
        "difficulty": "hard",
        "body": "**پرانتزهای متوازن.** رشته‌ای از `()[]{}` داده می‌شود. اگر متوازن بود `yes` و در غیر این صورت `no` چاپ کنید.",
        "samples": [
            {"id": "s1", "input": "([]{})\n", "expected": "yes\n"},
            {"id": "s2", "input": "(]\n", "expected": "no\n"},
        ],
        "hidden": [
            {"input": "\n", "expected": "yes\n"},
            {"input": "((()))\n", "expected": "yes\n"},
            {"input": "{[(])}\n", "expected": "no\n", "weight": 2},
            {"input": "(((\n", "expected": "no\n"},
            {"input": "()[]{}\n", "expected": "yes\n"},
        ],
        "limits": {"time_ms": 2000, "memory_mb": 256},
    },
    {
        "key": "gcd",
        "skill": "js.core",
        "difficulty": "easy",
        "body": "**بزرگ‌ترین مقسوم‌علیه مشترک.** دو عدد صحیح مثبت `a` و `b` داده می‌شود؛ gcd آن‌ها را چاپ کنید.",
        "samples": [{"id": "s1", "input": "12 18\n", "expected": "6\n"}],
        "hidden": [
            {"input": "7 13\n", "expected": "1\n"},
            {"input": "100 75\n", "expected": "25\n"},
            {"input": "1000000007 1000000007\n", "expected": "1000000007\n", "weight": 2},
            {"input": "48 180\n", "expected": "12\n"},
        ],
    },
    {
        "key": "reverse-words",
        "skill": "js.core",
        "difficulty": "medium",
        "body": "**معکوس‌کردن کلمات.** یک خط داده می‌شود؛ کلمات را به ترتیب برعکس (با یک فاصله) چاپ کنید.",
        "samples": [{"id": "s1", "input": "hello big world\n", "expected": "world big hello\n"}],
        "hidden": [
            {"input": "a b\n", "expected": "b a\n"},
            {"input": "one\n", "expected": "one\n"},
            {"input": "x y z w\n", "expected": "w z y x\n", "weight": 2},
        ],
    },
    {
        "key": "max-subarray",
        "skill": "java.core",
        "difficulty": "hard",
        "body": "**بیشینه‌ی مجموع زیرآرایه.** عدد `n` و سپس `n` عدد صحیح می‌آید. بیشینه‌ی مجموع یک زیرآرایه‌ی پیوسته (غیرتهی) را چاپ کنید. راه‌حل خطی (Kadane) انتظار می‌رود.",
        "samples": [{"id": "s1", "input": "5\n-2 1 -3 4 -1\n", "expected": "4\n"}],
        "hidden": [
            {"input": "1\n-5\n", "expected": "-5\n"},
            {"input": "4\n1 2 3 4\n", "expected": "10\n"},
            {"input": "6\n2 -1 2 -1 2 -1\n", "expected": "4\n", "weight": 2},
            {"input": "3\n-1 -2 -3\n", "expected": "-1\n"},
        ],
    },
    {
        "key": "prime-count",
        "skill": "cpp.core",
        "difficulty": "medium",
        "body": "**شمارش اعداد اول.** عدد `n` داده می‌شود؛ تعداد اعداد اول ≤ n را چاپ کنید (n تا ۲٬۰۰۰٬۰۰۰). راه‌حل کارا (غربال) انتظار می‌رود.",
        "samples": [{"id": "s1", "input": "10\n", "expected": "4\n"}],
        "hidden": [
            {"input": "1\n", "expected": "0\n"},
            {"input": "2\n", "expected": "1\n"},
            {"input": "100\n", "expected": "25\n"},
            {"input": "1000000\n", "expected": "78498\n", "weight": 3},
        ],
        "limits": {"time_ms": 2000, "memory_mb": 256},
    },
    {
        "key": "palindrome",
        "skill": "php.core",
        "difficulty": "easy",
        "body": "**پالیندروم.** یک کلمه داده می‌شود؛ اگر پالیندروم بود `yes` و وگرنه `no` چاپ کنید.",
        "samples": [
            {"id": "s1", "input": "level\n", "expected": "yes\n"},
            {"id": "s2", "input": "tavan\n", "expected": "no\n"},
        ],
        "hidden": [
            {"input": "a\n", "expected": "yes\n"},
            {"input": "abccba\n", "expected": "yes\n"},
            {"input": "abca\n", "expected": "no\n"},
        ],
    },
    {
        "key": "anagram",
        "skill": "ts.core",
        "difficulty": "medium",
        "body": "**آناگرام.** دو کلمه در دو خط داده می‌شود؛ اگر آناگرام بودند `yes` وگرنه `no` چاپ کنید.",
        "samples": [{"id": "s1", "input": "listen\nsilent\n", "expected": "yes\n"}],
        "hidden": [
            {"input": "a\nb\n", "expected": "no\n"},
            {"input": "abc\ncab\n", "expected": "yes\n"},
            {"input": "aab\nabb\n", "expected": "no\n", "weight": 2},
        ],
    },
]

SQL_SCHEMA = """
CREATE TABLE departments (id INTEGER PRIMARY KEY, name TEXT);
CREATE TABLE employees (id INTEGER PRIMARY KEY, name TEXT, dept_id INTEGER, salary INTEGER, hired TEXT);
INSERT INTO departments VALUES (1, 'Sales'), (2, 'Engineering'), (3, 'Support');
INSERT INTO employees VALUES
 (1, 'Ana', 1, 900, '2020-01-10'), (2, 'Bob', 1, 1100, '2019-05-02'), (3, 'Cyrus', 2, 2000, '2018-03-21'),
 (4, 'Dara', 2, 1800, '2021-07-15'), (5, 'Eli', 2, 2200, '2017-11-01'), (6, 'Farid', 3, 800, '2022-02-02'),
 (7, 'Gita', 3, 850, '2020-09-30');
"""

SQL_TASKS: list[dict[str, Any]] = [
    {
        "key": "dept-avg",
        "skill": "sql.core",
        "difficulty": "easy",
        "body": "**میانگین حقوق هر بخش.** جدول‌های `departments(id, name)` و `employees(id, name, dept_id, salary, hired)` داده شده است. نام بخش و میانگین حقوق (ستون `avg_salary`) را برای هر بخش برگردانید.",
        "samples": [
            {
                "id": "s1",
                "input": "",
                "expected": '["name", "avg_salary"]\n["Engineering", 2000.0]\n["Sales", 1000.0]\n["Support", 825.0]',
            }
        ],
        "hidden": [
            {
                "input": "",
                "expected": '["name", "avg_salary"]\n["Engineering", 2000.0]\n["Sales", 1000.0]\n["Support", 825.0]',
                "weight": 4,
            }
        ],
        "checker": {"kind": "sql_unordered"},
        "schema": SQL_SCHEMA,
    },
    {
        "key": "top-earner",
        "skill": "sql.core",
        "difficulty": "medium",
        "body": "**پردرآمدترین هر بخش.** برای هر بخش، نام کارمندی که بیشترین حقوق را دارد (ستون‌های `dept` و `name`) برگردانید.",
        "samples": [
            {
                "id": "s1",
                "input": "",
                "expected": '["dept", "name"]\n["Engineering", "Eli"]\n["Sales", "Bob"]\n["Support", "Gita"]',
            }
        ],
        "hidden": [
            {
                "input": "",
                "expected": '["dept", "name"]\n["Engineering", "Eli"]\n["Sales", "Bob"]\n["Support", "Gita"]',
                "weight": 4,
            }
        ],
        "checker": {"kind": "sql_unordered"},
        "schema": SQL_SCHEMA,
    },
    {
        "key": "recent-hires",
        "skill": "sql.core",
        "difficulty": "hard",
        "body": "**تازه‌استخدام‌ها.** نام کارمندانی که پس از `2020-06-01` استخدام شده‌اند را، به ترتیب تاریخ استخدام صعودی (ستون `name`)، برگردانید.",
        "samples": [
            {"id": "s1", "input": "", "expected": '["name"]\n["Gita"]\n["Dara"]\n["Farid"]'}
        ],
        "hidden": [
            {"input": "", "expected": '["name"]\n["Gita"]\n["Dara"]\n["Farid"]', "weight": 4}
        ],
        "checker": {"kind": "sql_ordered"},
        "schema": SQL_SCHEMA,
    },
]
