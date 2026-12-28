# 7. A server-owned clock with an outage credit

- Status: accepted
- Date: 2026-12-12

## Context

A client clock can be changed, a dropped connection must not cost time, and the deadline must be one truth for the player, the auto-submit job and the report.

## Decision

The server owns `deadline_at`; the heartbeat (15 s) returns the time left, the outage credit (up to 10 minutes per exam, computed from heartbeat gaps) and warnings at 10 and 2 minutes. Between heartbeats the player only shows the time: while offline the display stands still for as long as the credit lasts (`lib/offline/timer.ts`). `tavan_api.jobs.auto_submit` submits an expired attempt 60 seconds after the credited deadline with its last saved answers. While the sandbox is down the coding section's clock is paused and the credit grows.

## Consequences

Honest candidates on weak connections are not penalised; the clock cannot be gamed from the client. The cost is one request per 15 s per candidate (2,000 candidates ≈ 130 req/s on a cheap endpoint).
