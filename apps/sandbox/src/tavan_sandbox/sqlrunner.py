"""Runs *inside the jail*: executes the candidate's query on a fresh in-memory SQLite database that
was built from the question's schema script, and prints the result as canonical text.

Stand-alone on purpose (no imports from this package): it is staged into the jail as a file.
The database is read-only for the candidate: the schema script runs first, then an authoriser that
allows only SELECT/READ/FUNCTION/RECURSIVE actions is installed (no ATTACH, no PRAGMA, no writes,
no extension loading) and a progress handler stops runaway queries.
"""

import json
import sqlite3
import sys

ALLOWED = {
    sqlite3.SQLITE_SELECT,
    sqlite3.SQLITE_READ,
    sqlite3.SQLITE_FUNCTION,
    sqlite3.SQLITE_RECURSIVE,
}
MAX_ROWS = 2000


def authorizer(action: int, *_: object) -> int:
    return sqlite3.SQLITE_OK if action in ALLOWED else sqlite3.SQLITE_DENY


def cell(value: object) -> object:
    if isinstance(value, float):
        return round(value, 9)
    if isinstance(value, bytes):
        return "x'" + value.hex() + "'"
    return value


def main() -> int:
    schema = open("schema.sql", encoding="utf-8").read()  # noqa: SIM115
    query = open("query.sql", encoding="utf-8").read().strip().rstrip(";")  # noqa: SIM115
    if ";" in query:
        sys.stderr.write("only one statement is allowed\n")
        return 2
    db = sqlite3.connect(":memory:")
    db.executescript(schema)
    db.commit()
    db.execute("PRAGMA query_only = ON")
    db.set_authorizer(authorizer)
    steps = [0]

    def stop() -> int:
        steps[0] += 1
        return 1 if steps[0] > 20_000 else 0  # ~200M VM instructions

    db.set_progress_handler(stop, 10_000)
    try:
        cursor = db.execute(query)
        header = [d[0] for d in cursor.description or []]
        rows = cursor.fetchmany(MAX_ROWS)
    except sqlite3.Error as exc:
        sys.stderr.write(f"SQL error: {exc}\n")
        return 1
    sys.stdout.write(json.dumps(header, ensure_ascii=False) + "\n")
    for row in rows:
        sys.stdout.write(json.dumps([cell(v) for v in row], ensure_ascii=False) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
