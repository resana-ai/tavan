# 10. Badges: Open Badges 3.0 credentials as JWS, a did:web issuer and a Bitstring Status List

- Status: accepted
- Date: 2026-12-08

## Context

Badges must verify without Tavan being up to explain them, and revocation must be visible within five minutes.

## Decision

A badge is an `OpenBadgeCredential` (W3C VC 2.0) signed as a compact JWS with the issuer key (`did:web`), served at `/v1/badges/{id}` and baked into the PNG; revocation flips a bit in a signed Bitstring Status List republished every five minutes and immediately after a revocation. The public page (`/b/{id}`) is server-rendered and light and shows status, level and dates, never answers or the exact score. The signing key is `TAVAN_BADGE_SIGNING_KEY` (Vault in production, generated into an untracked env file locally).

## Consequences

An independent verifier can check a badge and its status without a Tavan account. Key rotation is a runbook (`docs/runbooks/badge-key-rotation.md`): old badges keep verifying through the DID document's previous key.
