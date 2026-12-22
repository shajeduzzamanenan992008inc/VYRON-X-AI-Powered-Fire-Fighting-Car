# VYRON-X — Final Database, Backup and Restore Report

Date: 2026-12-22. Integration: committed as `53cd7d2` on branch `phase18/completion-hardening`, merged into `main` by PR #21 at merge commit `e0150c2` (2026-12-22T03:16:22Z); PR #21 checks and `main` CI/CodeQL runs pass.
Scope: `platform/vyron/archive.py`, `platform/tools/restore_archive.py`, `platform/vyron/media_sync.py`, `platform/vyron/settings.py`, `platform/tests/test_backup_restore.py`, `platform/tests/test_archive.py`.

## 1. Data model

Local SQLite archive `archive_records` (record_id PK, sequence, record_type, recorded_at_ms, payload_json, synced_at_ms, sync_error) with indexes on `(record_type, recorded_at_ms DESC)` and `(synced_at_ms, recorded_at_ms)`, plus `archive_deletions` tombstones. Settings and auth events also store through the archive (`auth.event` records) where configured.

Data categories recorded: `event`, `telemetry`, `auth.event`, `camera.recording`, vision confirmations, media upload events. Retention: `ArchiveStore.prune(days)` deletes old rows and queues cloud tombstones.

Durability: `journal_mode=WAL`, `synchronous=FULL`, `busy_timeout=15000`.

## 2. Changes made in this pass

1. `platform/vyron/archive.py`
   - Added module-level `parse_backup()` that validates the backup container (UTF-8 JSON, object root, `schema_version == 1` and not boolean, records list, max 200000 records). `import_records()` uses it.
   - Fixed schema validation: JSON `true` can no longer pass as `schema_version: 1`.
   - `import_records()` is now all-or-nothing: an unexpected error rolls back the open transaction instead of leaving partial data.
   - Extracted `ArchiveWorker.sync_once()` from `_sync()` so a sync pass can be tested directly; failed uploads and tombstones remain queued and are retried.
2. `platform/tools/restore_archive.py`
   - Validates the backup container **before** creating or opening the target archive.
   - Refuses an existing target that is a directory, not SQLite, or SQLite without `archive_records` — prevents overwriting unrelated files/databases.
   - Dry-run still validates in a temporary store and never creates or modifies the target.
3. `platform/tests/test_backup_restore.py` (new, 18 tests)
   - Round-trip field integrity, idempotent re-import.
   - Corrupted/invalid backup rejection (empty, truncated, non-UTF-8, non-object, wrong/missing/bool/string schema, records not list).
   - Per-record validation (invalid IDs, kinds, timestamps, booleans, non-JSON-safe NaN payload) with valid records restored.
   - Interrupted restore rollback verified from a second SQLite connection.
   - Restore CLI: refuses non-archive text file, directory, unrelated SQLite DB; preserves existing files; dry-run creates/modifies nothing; new archive creation; corrupt file exit 1 without creating target; partial-invalid exit 2; oversized backup rejected before target creation.
   - Cloud sync failure/retry, cloud delete tombstone retry, prune tombstones, sync without cloud.

## 3. Test evidence

| Command | Result |
|---|---|
| `cd platform && PYTHONPATH=. python -m unittest tests.test_backup_restore -v` | 18 tests, 0 failures |
| `cd platform && bash run_tests.sh` | 383 tests, 0 failures (includes `test_archive.py` and `test_phase14_resilience.py` archive tests) |

All tests use temporary directories and mocked cloud transports. No production data was touched.

## 4. Cloud sync status

- Local archive + sync worker verified with mocked Supabase PostgREST transport.
- Only `sb_secret_...` or legacy `service_role` JWT keys accepted; HTTPS required; anon/publishable keys rejected.
- **Live Supabase sync/restore is NOT verified** — no credentials or provider evidence. Blocker DB-1.
- Live Supabase Storage media sync is NOT verified — same blocker.

## 5. Remaining prerequisites

| ID | Item | Required |
|---|---|---|
| DB-1 | Live cloud archive sync and restore | Supabase project URL + secret key in local `.env`; run backup/restore against the real project and record evidence |
| DB-2 | RLS/policy review on Supabase table and bucket | Apply and verify server-side policies with the real project |
| DB-3 | Large-archive backup timing | Measure export/restore duration with production-size data |

## 6. Honest conclusion

Local backup/restore is complete and covered by regression tests, including corruption, rollback, overwrite protection and cloud retry behavior. Cloud sync is implemented but only mock-verified.
