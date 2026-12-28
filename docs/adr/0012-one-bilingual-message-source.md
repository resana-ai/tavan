# 12. One bilingual message source per web app

- Status: accepted
- Date: 2026-12-14

## Context

Persian first with English parity: a key present in one language only is a bug found by a user.

## Decision

Every string is written once as `["فارسی", "English"]` in `src/i18n/source/*.mjs`; `scripts/messages.mjs` builds `messages/fa.json` and `en.json` and `--check` fails CI when they are stale. Keys never contain dots (next-intl nests on them).

## Consequences

Parity is structural. The source files are the review surface for translators.
