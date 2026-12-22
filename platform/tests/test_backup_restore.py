"""Backup and restore regression tests for the VYRON-X archive.

Covers: export -> restore round-trip integrity, idempotency, corrupted and
invalid backup rejection, restore CLI safety (no overwrite of unrelated
files/databases, dry-run makes no changes), interrupted-restore rollback,
cloud sync failure/retry and local/cloud delete consistency.

All tests use temporary directories and mocked cloud transports. No live
provider is contacted.
"""

import json
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from vyron.archive import ArchiveStore, ArchiveWorker, SupabaseArchiveClient

PLATFORM_DIR = Path(__file__).resolve().parent.parent
RESTORE_TOOL = PLATFORM_DIR / "tools" / "restore_archive.py"
sys.path.insert(0, str(PLATFORM_DIR / "tools"))
import restore_archive  # noqa: E402


def run_restore(*args):
    return subprocess.run(
        [sys.executable, str(RESTORE_TOOL), *[str(a) for a in args]],
        capture_output=True, text=True, timeout=30,
    )


class BackupRestoreRoundTripTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.source = ArchiveStore(self.root / "source.db")
        self.target = ArchiveStore(self.root / "target.db")

    def tearDown(self):
        self.source.close()
        self.target.close()
        self.temp.cleanup()

    def test_round_trip_preserves_all_fields(self):
        self.source.record("event", {"detail": "flame", "seq": 7}, record_id="e1", sequence=1,
                           recorded_at_ms=1700000000000)
        self.source.record("telemetry", {"battery_v": 12.4, "unicode": "তাপমাত্রা ৭০°C",
                                         "nested": {"a": [1, 2, None]}},
                           record_id="t1", sequence=None, recorded_at_ms=1700000001000)
        backup = self.source.export_json()
        result = self.target.import_records(backup)
        self.assertEqual((result["imported"], result["skipped"], result["invalid"]), (2, 0, 0))
        before = sorted(self.source.list_records()["records"], key=lambda r: r["record_id"])
        after = sorted(self.target.list_records()["records"], key=lambda r: r["record_id"])
        self.assertEqual(len(before), len(after))
        for old, new in zip(before, after):
            for field in ("record_id", "sequence", "record_type", "recorded_at_ms", "recorded_at", "payload"):
                self.assertEqual(old[field], new[field], field)
            self.assertFalse(new["cloud_synced"])
            self.assertEqual(new["sync_error"], "")

    def test_import_into_fresh_archive_is_idempotent(self):
        self.source.record("event", {"x": 1}, record_id="same")
        backup = self.source.export_json()
        self.assertEqual(self.target.import_records(backup)["imported"], 1)
        again = self.target.import_records(backup)
        self.assertEqual((again["imported"], again["skipped"], again["invalid"]), (0, 1, 0))
        self.assertEqual(self.target.stats()["total_records"], 1)


class CorruptedBackupRejectionTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = ArchiveStore(Path(self.temp.name) / "archive.db")

    def tearDown(self):
        self.store.close()
        self.temp.cleanup()

    def test_corrupted_backups_raise_value_error(self):
        bad_inputs = [
            b"",
            b"{truncated",
            b"\xff\xfe\x00not-utf8",
            b'["a list"]',
            b'"a string"',
            json.dumps({"schema_version": 1}).encode(),
            json.dumps({"schema_version": 1, "records": {"not": "a list"}}).encode(),
            json.dumps({"schema_version": 2, "records": []}).encode(),
            json.dumps({"schema_version": "1", "records": []}).encode(),
            json.dumps({"schema_version": True, "records": []}).encode(),
            json.dumps({"records": []}).encode(),
        ]
        for data in bad_inputs:
            with self.subTest(data=data[:30]):
                with self.assertRaises(ValueError):
                    self.store.import_records(data)
        self.assertEqual(self.store.stats()["total_records"], 0)

    def test_invalid_entries_are_reported_and_valid_entries_restored(self):
        result = self.store.import_records({
            "schema_version": 1,
            "records": [
                {"record_id": "ok", "record_type": "event", "recorded_at_ms": 10, "payload": {"a": 1}},
                "not-an-object",
                {"record_id": "", "record_type": "event", "recorded_at_ms": 10, "payload": {}},
                {"record_id": "bad-kind", "record_type": "A B", "recorded_at_ms": 10, "payload": {}},
                {"record_id": "bad-time", "record_type": "event", "recorded_at_ms": "10", "payload": {}},
                {"record_id": "bad-time-bool", "record_type": "event", "recorded_at_ms": True, "payload": {}},
                {"record_id": "bad-payload", "record_type": "event", "recorded_at_ms": 10, "payload": []},
                {"record_id": "bad-seq", "record_type": "event", "recorded_at_ms": 10, "payload": {}, "sequence": True},
                {"record_id": "nan", "record_type": "event", "recorded_at_ms": 10, "payload": {"x": float("nan")}},
            ],
        })
        self.assertEqual(result["imported"], 1)
        self.assertEqual(result["invalid"], 8)
        self.assertEqual(result["errors"][0], "record 1 is not an object")
        self.assertEqual(self.store.stats()["total_records"], 1)

    def test_unexpected_error_rolls_back_partial_import(self):
        real_dumps = json.dumps

        def flaky(value, *args, **kwargs):
            if isinstance(value, dict) and value.get("explode"):
                raise RuntimeError("simulated interruption")
            return real_dumps(value, *args, **kwargs)

        backup = {
            "schema_version": 1,
            "records": [
                {"record_id": "first", "record_type": "event", "recorded_at_ms": 10, "payload": {"a": 1}},
                {"record_id": "second", "record_type": "event", "recorded_at_ms": 20, "payload": {"explode": True}},
            ],
        }
        with mock.patch("vyron.archive.json.dumps", side_effect=flaky):
            with self.assertRaises(RuntimeError):
                self.store.import_records(backup)
        # Nothing from the failed import may be visible on a second connection.
        probe = ArchiveStore(self.store.path)
        try:
            self.assertEqual(probe.stats()["total_records"], 0)
        finally:
            probe.close()
        self.assertEqual(self.store.stats()["total_records"], 0)


class RestoreToolSafetyTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.store = ArchiveStore(self.root / "source.db")
        self.store.record("event", {"detail": "gas"}, record_id="r1")
        self.backup = self.root / "backup.json"
        self.backup.write_bytes(self.store.export_json())
        self.store.close()

    def tearDown(self):
        self.temp.cleanup()

    def test_refuses_to_overwrite_unrelated_file(self):
        victim = self.root / "notes.txt"
        victim.write_text("important user data")
        result = run_restore("--archive", victim, "--input", self.backup)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertEqual(json.loads(result.stdout)["ok"], False)
        self.assertEqual(victim.read_text(), "important user data")

    def test_refuses_directory_target(self):
        target = self.root / "a-directory"
        target.mkdir()
        result = run_restore("--archive", target, "--input", self.backup)
        self.assertEqual(result.returncode, 1)
        self.assertTrue(target.is_dir())

    def test_refuses_unrelated_sqlite_database(self):
        other = self.root / "other.sqlite3"
        connection = sqlite3.connect(str(other))
        connection.execute("CREATE TABLE users(id INTEGER PRIMARY KEY, name TEXT)")
        connection.execute("INSERT INTO users(name) VALUES('keep-me')")
        connection.commit()
        connection.close()
        result = run_restore("--archive", other, "--input", self.backup)
        self.assertEqual(result.returncode, 1)
        connection = sqlite3.connect(str(other))
        rows = connection.execute("SELECT name FROM users").fetchall()
        tables = [r[0] for r in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")]
        connection.close()
        self.assertEqual(rows, [("keep-me",)])
        self.assertNotIn("archive_records", tables)

    def test_dry_run_does_not_create_or_modify_target(self):
        new_target = self.root / "new.db"
        result = run_restore("--archive", new_target, "--input", self.backup, "--dry-run")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue(json.loads(result.stdout)["dry_run"])
        self.assertFalse(new_target.exists())

    def test_dry_run_does_not_modify_existing_archive(self):
        target = ArchiveStore(self.root / "existing.db")
        try:
            target.record("event", {"keep": True}, record_id="keep")
        finally:
            target.close()
        result = run_restore("--archive", self.root / "existing.db", "--input", self.backup, "--dry-run")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        check = ArchiveStore(self.root / "existing.db")
        try:
            ids = [r["record_id"] for r in check.list_records()["records"]]
        finally:
            check.close()
        self.assertEqual(ids, ["keep"])

    def test_restore_creates_new_archive_when_path_missing(self):
        new_target = self.root / "fresh.db"
        result = run_restore("--archive", new_target, "--input", self.backup)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(json.loads(result.stdout)["imported"], 1)
        self.assertTrue(new_target.is_file())

    def test_corrupted_backup_file_exits_1(self):
        corrupted = self.root / "corrupt.json"
        corrupted.write_bytes(b"\x00\x01not-json")
        result = run_restore("--archive", self.root / "x.db", "--input", corrupted)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(json.loads(result.stdout)["ok"], False)
        self.assertFalse((self.root / "x.db").exists())

    def test_partial_invalid_backup_exits_2(self):
        partial = self.root / "partial.json"
        partial.write_text(json.dumps({
            "schema_version": 1,
            "records": [
                {"record_id": "good", "record_type": "event", "recorded_at_ms": 1, "payload": {}},
                {"record_id": "", "record_type": "event", "recorded_at_ms": 1, "payload": {}},
            ],
        }))
        target = self.root / "partial.db"
        result = run_restore("--archive", target, "--input", partial)
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        payload = json.loads(result.stdout)
        self.assertEqual((payload["ok"], payload["imported"], payload["invalid"]), (False, 1, 1))

    def test_oversized_backup_is_rejected_before_touching_target(self):
        target = self.root / "size.db"
        with mock.patch.object(restore_archive, "MAX_BACKUP_BYTES", 10):
            with mock.patch("builtins.print"):
                code = restore_archive.main(["--archive", str(target), "--input", str(self.backup)])
        self.assertEqual(code, 1)
        self.assertFalse(target.exists())


class CloudSyncRetryTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = ArchiveStore(Path(self.temp.name) / "archive.db")
        self.fail_transport = True
        self.calls = []

        def transport(method, url, payload=None):
            self.calls.append(method)
            if self.fail_transport:
                raise ConnectionError("simulated network failure")
            return {}

        self.cloud = SupabaseArchiveClient("https://x.supabase.co", "sb_secret_test", transport=transport)
        self.worker = ArchiveWorker(self.store, self.cloud)

    def tearDown(self):
        self.store.close()
        self.temp.cleanup()

    def test_failed_sync_keeps_local_records_and_retries(self):
        self.store.record("event", {"detail": "flame"}, record_id="c1")
        self.assertFalse(self.worker.sync_once())
        self.assertIn("cloud sync", self.worker.status()["last_error"])
        records = self.store.list_records()["records"]
        self.assertEqual(len(records), 1)
        self.assertFalse(records[0]["cloud_synced"])
        self.assertEqual(records[0]["sync_error"], "ConnectionError")
        self.assertEqual(self.store.stats()["unsynced_records"], 1)
        self.fail_transport = False
        self.assertTrue(self.worker.sync_once())
        records = self.store.list_records()["records"]
        self.assertTrue(records[0]["cloud_synced"])
        self.assertEqual(records[0]["sync_error"], "")
        self.assertEqual(self.store.stats()["unsynced_records"], 0)
        self.assertEqual(self.worker.status()["last_error"], "")

    def test_failed_cloud_delete_keeps_tombstone_and_retries(self):
        self.store.record("event", {"detail": "gas"}, record_id="d1")
        self.fail_transport = False
        self.assertTrue(self.worker.sync_once())
        self.store.delete(record_ids=["d1"])
        self.assertEqual(self.store.pending_deletions(), ["d1"])
        self.fail_transport = True
        self.assertFalse(self.worker.sync_once())
        self.assertEqual(self.store.pending_deletions(), ["d1"])
        self.fail_transport = False
        self.assertTrue(self.worker.sync_once())
        self.assertEqual(self.store.pending_deletions(), [])
        self.assertEqual(self.store.stats()["total_records"], 0)

    def test_retention_prune_queues_cloud_tombstones(self):
        day_ms = 86_400_000
        self.store.record("event", {"old": True}, record_id="old", recorded_at_ms=1000)
        self.store.record("event", {"new": True}, record_id="new", recorded_at_ms=2 * day_ms)
        deleted = self.store.prune(1, now_ms=2 * day_ms + 1000)
        self.assertEqual(deleted, ["old"])
        self.assertEqual(self.store.pending_deletions(), ["old"])
        self.assertEqual([r["record_id"] for r in self.store.list_records()["records"]], ["new"])

    def test_sync_once_without_cloud_is_a_noop(self):
        worker = ArchiveWorker(self.store, cloud=None)
        self.store.record("event", {"x": 1}, record_id="local-only")
        self.assertFalse(worker.sync_once())
        self.assertEqual(self.store.stats()["total_records"], 1)


if __name__ == "__main__":
    unittest.main()
