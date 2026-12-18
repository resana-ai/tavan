"""Languages and toolchain versions for ``GET /v1/languages``.

The sandbox pins the versions; the API only has to name them. The list comes from the sandbox's own
catalogue when it is installed in this image (tests, single-process runs) and from a static table
otherwise (the API image carries no compilers).
"""

STATIC = [
    {"id": "python", "label": "Python", "filename": "main.py", "version": "3.13"},
    {"id": "javascript", "label": "JavaScript (Node.js)", "filename": "main.js", "version": "22"},
    {
        "id": "typescript",
        "label": "TypeScript (Node.js, types stripped)",
        "filename": "main.ts",
        "version": "22",
    },
    {"id": "java", "label": "Java", "filename": "Main.java", "version": "21"},
    {"id": "go", "label": "Go", "filename": "main.go", "version": "1.24"},
    {"id": "php", "label": "PHP", "filename": "main.php", "version": "8.3"},
    {"id": "cpp", "label": "C++ (GNU g++, C++20)", "filename": "main.cpp", "version": "13"},
    {"id": "sql", "label": "SQL (SQLite)", "filename": "query.sql", "version": "3"},
]


def catalogue() -> list[dict[str, str]]:
    try:
        from tavan_sandbox.languages import catalogue as live
    except ImportError:
        return STATIC
    return live()
