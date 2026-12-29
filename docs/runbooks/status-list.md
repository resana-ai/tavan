# Badge status list and revocation

**What it means.** A revoked badge still verifies as valid, or the status list is not republished.

**Check.**

1. `GET /v1/status-lists/{id}`: its `validFrom` should be within 5 minutes.
2. The `publish_status_lists` CronJob logs.

**Fix.**

- Run `python -m tavan_api.jobs.publish_status_lists` by hand; it also runs right after every revocation.
- Verifiers cache for at most 5 minutes (spec §3), so wait that long before escalating.
