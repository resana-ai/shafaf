# Outbox lag and the audit trail

**Alert:** `ShafafOutboxWaiting` (page): `shafaf_outbox_oldest_waiting_seconds` is above 300 seconds.

**Look.** `python -m shafaf_api.events.relay` is running (one replica suffices; it locks rows with `SKIP LOCKED`); Kafka
reachable; the topic exists. **Do.** Restart the relay; events are idempotent on `id`, so a replay is safe. Consumers record
`processed_events` for 7 days.

## Audit entries that wait

**Alert:** `ShafafAuditWaiting` (page): `shafaf_audit_oldest_waiting_seconds` is above 900 seconds. The job `audit-forward` runs
every five minutes and sends the whole backlog. **Look.** The last runs of the job, and whether Core answers. Entries wait
while Core is away; none is lost. Each carries its own `Idempotency-Key`, so a second try is taken once.

## Audit entries that Core refused

**Alerts:** `ShafafDeletionEntryRefused` (page) and `ShafafAuditEntryRefused` (ticket) on `shafaf_audit_entries_refused`, and in
the log `audit_entry_refused`. Core will never take these entries (the organisation removed the product or was closed, or
the entry is malformed). They keep their content and a mark in `audit_records`, and hold up nothing. `kind="deletion"` is
about erased data: treat it the same day, because the proof of a deletion is missing in the audit log.

```sql
SELECT id, refused, action, subject, created_at FROM audit_records WHERE refused IS NOT NULL ORDER BY created_at;
-- send one again after its cause is repaired
UPDATE audit_records SET refused = NULL, forwarded_at = NULL WHERE id = 'aud_...';
```

**Alert:** `ShafafOutboxMeasureMissing` (ticket): these measures have been gone for 15 minutes, so the alerts above are blind. Is the API
up, can monitoring reach its `/metrics`, and does its log say `outbox_state_unknown` (no database)?
