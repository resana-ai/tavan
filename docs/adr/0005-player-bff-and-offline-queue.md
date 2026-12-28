# 5. The player: a separate app, an httpOnly attempt token and an IndexedDB answer queue

- Status: accepted
- Date: 2026-12-12

## Context

The exam must survive a dropped connection without losing an answer or charging the candidate (spec §3, §11), scale apart from the dashboards and keep a small attack surface.

## Decision

`tavan-player` is its own Next.js app on its own host with no third-party origin (fonts, scripts, styles self-hosted; CSP `default-src 'self'`). The browser never holds the attempt token: tavan-web or the player's start action hands it over (in a URL fragment or a server action), and it lives in an httpOnly cookie `tavan_at_<attempt>` next to the device id `tavan_dv_<attempt>`. All API calls go through a same-origin proxy (`/api/tv/...`) that allows only the exam's calls and adds the token and device. Every answer is written to IndexedDB first (`lib/offline/engine.ts`), then sent with a versioned `PUT` (`If-Match`); a failed or offline save stays queued, is retried with backoff and on `online`, a conflict (412) re-reads the version, marks, signals and section closes wait in an ordered outbox that is flushed after the answers. A small service worker keeps the shell and hashed assets available.

## Consequences

Verified live (offline for 20 s: "queued (1)", then "saved") and by unit tests of the engine (outage with many edits loses nothing; typing during a save leaves the answer dirty; deadline passed stops the queue). The service worker is a convenience: the answers never depend on it.
