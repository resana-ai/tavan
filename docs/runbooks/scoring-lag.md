# Scoring lag (closed questions within 60 s)

**What it means.** Attempts stay `submitted` without a score.

**Check.**

1. Consumer lag of group `tavan-grader` on topic `tavan.attempt`.
2. Grader logs for `pipeline_failed`; the API `/internal/v1/attempts/{id}/grading-bundle` health.

**Fix.**

- Restart the grader pod (it resumes from the committed offset; scoring is idempotent).
- A single poisoned attempt: it is retried then parked; read the log line, fix the data, re-publish `tavan.attempt.completed` for it.
