# Answer save latency (95% under 300 ms, zero lost)

**What it means.** Saves in the player are slow or failing. The player keeps answers in IndexedDB and retries, so candidates keep working, but a long queue at the end of an exam delays scoring.

**Check.**

1. Dashboard "answer-save-latency"; Postgres lock waits on `tavan_api.responses`.
2. Valkey latency (attempt sessions, rate limits).

**Fix.**

- Scale the API; check the connection pooler.
- Never "clear" a queue: confirmation is sent only after commit, so no acknowledged answer is lost.
- If a deploy is the cause, roll back (Argo Rollouts canary).
