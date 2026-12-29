# API availability (SLO 99.9%)

**What it means.** `tavan-api` answers 5xx or not at all; candidates cannot save, employers cannot see results.

**Check.**

1. `kubectl get pods -l app.kubernetes.io/component=api`; `kubectl logs` for `platform_call_failed` (Core) or database errors.
2. Is `/readyz` failing? It checks Postgres and Valkey.

**Fix.**

- Core unreachable: the API degrades (reads work; invitations by email wait); check Core's status page, do not restart the API.
- Postgres failover in progress: wait for CloudNativePG, then `rollout restart` only if pooled connections are stale.
- Out of replicas: raise `autoscaling.maxReplicas`.
