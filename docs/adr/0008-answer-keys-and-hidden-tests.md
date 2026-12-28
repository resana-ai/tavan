# 8. Answer keys and hidden tests never leave the API

- Status: accepted
- Date: 2026-12-05

## Context

The question bank is the product. A key or a hidden test in any response, bundle or log is a leak.

## Decision

Keys, rubrics and hidden tests are encrypted at rest with a key separate from the database key (`TAVAN_ANSWER_KEY_SECRET`), decrypted only inside the API for grading, and returned only by author/reviewer/staff endpoints. Candidate bundles are built from an allow-list of fields. Practice feedback (`/feedback/{item}`) works only for practice-pool items. An integration test plants a canary in every secret and searches the response of every GET endpoint for every kind of caller (`test_no_secrets.py`); the player's source and built bundles are scanned for the field names (`no-secrets.test.ts`, `scripts/check-bundles.mjs`).

## Consequences

A new endpoint that returns a secret fails CI even if nobody thought of it.
