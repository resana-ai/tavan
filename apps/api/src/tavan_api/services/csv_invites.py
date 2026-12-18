"""Thin wrapper so the route and tests share one CSV parser for invitation files."""

from tavan_api.domain.csvimport import ParsedCsv, parse_invitations


def parse(text: str) -> ParsedCsv:
    return parse_invitations(text)
