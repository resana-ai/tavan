# Runbook: events

Events and audit entries are written to `outbox` in the business transaction. `tavan_api.events.relay`
publishes events to Kafka and hands audit entries to Core, each in its own transaction. While Core is away
the entries wait; nothing is lost.

## Audit entries that Core refused

**Alerts:** `TavanDeletionEntryRefused` (page) and `TavanAuditEntryRefused` (ticket) on `tavan_audit_entries_refused`, and in the log `audit_entry_refused`. Core will never take these
entries (the organisation removed the product or was closed, or the entry is malformed). They keep their
content and a mark in `outbox`, and hold up nothing. `kind="deletion"` is about erased data: treat it the same
day, because the proof of a deletion is missing in the organisation's audit log.

```sql
SELECT id, refused, created_at, convert_from(payload, 'UTF8')::json->'data'->>'action' AS action
FROM outbox WHERE refused IS NOT NULL ORDER BY created_at;
-- send one again after its cause is repaired
UPDATE outbox SET refused = NULL, published_at = NULL WHERE id = 'evt_...';
```

**Alert:** `TavanOutboxWaiting` (page): `tavan_outbox_oldest_waiting_seconds` is above 300 seconds, so the relay is not running, or cannot reach Kafka or Core.

**Alert:** `TavanOutboxMeasureMissing` (ticket): these measures have been gone for 15 minutes, so the alerts above are blind. Is the API
up, can monitoring reach its `/metrics`, and does its log say `outbox_state_unknown` (no database)?
