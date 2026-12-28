# 13. Row-Level Security on `tenant_id` for every table

- Status: accepted
- Date: 2026-12-02

## Context

Employers must see only their own invitations and results (spec §11), and a missing `WHERE` must not be a data leak.

## Decision

Every table has `tenant_id` (an organisation or `personal:<user>`) and `FORCE ROW LEVEL SECURITY`; the app connects as a non-superuser owner role without `BYPASSRLS` and binds the tenant per transaction. Public reads (badge pages, catalogue) and the cross-tenant lookups of invitation tokens run in explicit, audited system scopes. Two schemas: `tavan_api` and `tavan_grader`.

## Consequences

Integration tests run against a real PostgreSQL 18 with a non-superuser role, so RLS is really enforced in tests.
