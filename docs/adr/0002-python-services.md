# 2. Python services, not Go

- Status: accepted
- Date: 2026-12-01

## Context

The spec lists `tavan-api`, `tavan-sandbox` and `tavan-badges` as Go. The engineering handbook (§3, §6) overrides the language column: every backend service and worker is Python 3.14 + FastAPI.

## Decision

`tavan-api` (with the badges module and the scheduler), `tavan-grader` (with the integrity module) and `tavan-sandbox` are Python. The sandbox's speed does not come from its own language: the work is the candidate's process, started in a throwaway namespace.

## Consequences

One language, one toolchain, shared `tavan_common`. The sandbox supervisor is a thin process manager; the measured cost of a run is the language runtime (hello world: ~140 ms including the jail).
