"""Code similarity by token fingerprints (winnowing; Schleimer, Wilkerson & Aiken 2003).

The code is reduced to a stream of normalised tokens (identifiers, numbers and strings collapse to
placeholders, comments and whitespace vanish), every run of ``K`` tokens is hashed and the window
minimum of ``W`` consecutive hashes is kept. Two solutions that share a long run of tokens share
fingerprints however the variables were renamed or the code reformatted. Deterministic and
statistical: no language model is involved.
"""

import re
import zlib
from dataclasses import dataclass

K = 5  # tokens per k-gram
W = 4  # winnowing window
MIN_TOKENS = 30  # below this the code is too short to say anything

_KEYWORDS = {
    "if",
    "else",
    "elif",
    "for",
    "while",
    "do",
    "switch",
    "case",
    "break",
    "continue",
    "return",
    "def",
    "class",
    "function",
    "func",
    "fn",
    "import",
    "from",
    "package",
    "public",
    "private",
    "static",
    "void",
    "int",
    "long",
    "float",
    "double",
    "char",
    "bool",
    "boolean",
    "var",
    "let",
    "const",
    "new",
    "try",
    "catch",
    "except",
    "finally",
    "throw",
    "raise",
    "in",
    "not",
    "and",
    "or",
    "None",
    "null",
    "nil",
    "true",
    "false",
    "True",
    "False",
    "self",
    "this",
    "lambda",
    "yield",
    "async",
    "await",
    "with",
    "as",
    "is",
    "pass",
    "go",
    "chan",
    "defer",
    "range",
    "struct",
    "interface",
    "using",
    "namespace",
    "include",
    "SELECT",
    "FROM",
    "WHERE",
    "GROUP",
    "ORDER",
    "BY",
    "JOIN",
    "ON",
    "HAVING",
    "LIMIT",
    "AS",
    "AND",
    "OR",
    "NOT",
    "IN",
    "select",
    "where",
    "group",
    "order",
    "join",
    "having",
    "limit",
}  # language keywords only: a common identifier such as ``values`` or ``count`` must still be renamed away
_TOKEN = re.compile(
    r"""
    (?P<comment>//[^\n]*|\#[^\n]*|--[^\n]*|/\*.*?\*/|\"\"\".*?\"\"\"|'''.*?''')
  | (?P<string>"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|`[^`]*`)
  | (?P<number>\d+(?:\.\d+)?)
  | (?P<ident>[A-Za-z_][A-Za-z_0-9]*)
  | (?P<op>[^\s\w])
""",
    re.VERBOSE | re.DOTALL,
)


@dataclass(frozen=True)
class Token:
    text: str
    line: int


def tokenize(code: str) -> list[Token]:
    out: list[Token] = []
    line = 1
    pos = 0
    for match in _TOKEN.finditer(code):
        line += code.count("\n", pos, match.start())
        pos = match.start()
        kind = match.lastgroup
        text = match.group()
        if kind == "comment":
            pass
        elif kind == "string":
            out.append(Token("S", line))
        elif kind == "number":
            out.append(Token("N", line))
        elif kind == "ident":
            out.append(Token(text if text in _KEYWORDS else "I", line))
        else:
            out.append(Token(text, line))
    return out


def fingerprints(tokens: list[Token]) -> dict[int, list[int]]:
    """``{hash: [token positions]}`` of the winnowed k-grams."""
    if len(tokens) < K:
        return {}
    grams = [
        zlib.crc32(" ".join(t.text for t in tokens[i : i + K]).encode())
        for i in range(len(tokens) - K + 1)
    ]
    chosen: dict[int, list[int]] = {}
    last = -1
    for start in range(max(1, len(grams) - W + 1)):
        window = grams[start : start + W]
        smallest = min(window)
        position = start + len(window) - 1 - window[::-1].index(smallest)  # rightmost minimum
        if position != last:
            chosen.setdefault(smallest, []).append(position)
            last = position
    return chosen


@dataclass(frozen=True)
class Fingerprint:
    hashes: frozenset[int]
    positions: dict[int, list[int]]
    lines: dict[int, list[int]]
    token_count: int


def fingerprint(code: str, starter: str = "") -> Fingerprint:
    """Fingerprint of ``code`` without what the question's own starter code already contains."""
    tokens = tokenize(code)
    marks = fingerprints(tokens)
    if starter.strip():
        shared = set(fingerprints(tokenize(starter)))
        marks = {h: p for h, p in marks.items() if h not in shared}
    lines = {
        h: sorted({tokens[min(i + j, len(tokens) - 1)].line for i in p for j in range(K)})
        for h, p in marks.items()
    }
    return Fingerprint(frozenset(marks), marks, lines, len(tokens))


def similarity(a: Fingerprint, b: Fingerprint) -> float:
    """Containment of the smaller fingerprint set in the other: 1.0 = one is wholly inside the other."""
    if a.token_count < MIN_TOKENS or b.token_count < MIN_TOKENS or not a.hashes or not b.hashes:
        return 0.0
    return len(a.hashes & b.hashes) / min(len(a.hashes), len(b.hashes))


def shared_lines(a: Fingerprint, b: Fingerprint) -> tuple[list[list[int]], list[list[int]]]:
    """The line ranges of each solution that carry the shared fingerprints (for the reviewer)."""
    common = a.hashes & b.hashes
    return _ranges({line for h in common for line in a.lines.get(h, [])}), _ranges(
        {line for h in common for line in b.lines.get(h, [])}
    )


def _ranges(lines: set[int]) -> list[list[int]]:
    out: list[list[int]] = []
    for line in sorted(lines):
        if out and line <= out[-1][1] + 1:
            out[-1][1] = line
        else:
            out.append([line, line])
    return out
