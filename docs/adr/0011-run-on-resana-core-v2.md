# 11. Tavan runs on Resana Core v2

- Status: accepted
- Date: 2026-12-17

## Context

The live stack moved from the first Core to Resana Core v2, which learns about a product from its manifest, accepts per-scope tokens and calls products' `/mcp` with RFC 8693 exchanged tokens.

## Decision

The product's own repository is authoritative: `deploy/resana/product.yaml` is generated (`tavan_api.manifest`) from the scopes, tool classes, plans and limits the code holds, validated with Core's checker, and held to Core's route table by `test_core_scopes.py` (every Platform API call must be a route Core knows and the client must hold the scope, no more). The platform client sends an `Idempotency-Key` on every write, uses `/checkout-sessions` for exam purchases, and `skills/extract` degrades. Cookies are prefixed `tavan_`. `/mcp` accepts exchanged tokens (organisation from the `org_id` claim, `act.run` recorded in the audit). Events are whole CloudEvents with `tenantid`, checked by Core's contract checker; Core's consumed contracts are copied into `contracts/events/consumed/`. Core is vendored at `platform/core` for the scope table.

## Consequences

Switching Cores is a client and manifest change, not a rewrite (`platform/` stays an interface with an in-process fake for tests and laptops).
