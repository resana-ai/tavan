# 14. A dev identity provider for laptops and CI

- Status: accepted
- Date: 2026-12-14

## Context

Playwright runs and `make dev` need people to sign in without a Core; the live stack uses Core v2.

## Decision

`tavan_api.devtools.oidc` serves discovery, JWKS, an authorize page listing the personas of the in-process Core stand-in, and a token endpoint (code with PKCE, password, client credentials). It ships in the API image only for compose and is never configured in staging or production.

## Consequences

End-to-end tests are deterministic and do not need Core; the live-run uses Core v2 and Negar's real sign-in.
