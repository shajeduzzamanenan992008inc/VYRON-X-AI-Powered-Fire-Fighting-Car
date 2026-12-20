import tempfile
import time
import unittest
from pathlib import Path

from vyron.media_sync import (
    MediaSyncConfigError,
    MediaSyncWorker,
    SupabaseStorageClient,
    create_media_sync_worker,
)


class FakeTusTransport:
    def __init__(self):
        self.calls = []
        self.offset = 0
        self.upload_url = "https://project.storage.supabase.co/storage/v1/upload/resumable/session-1"

    def __call__(self, method, url, headers, body):
        self.calls.append((method, url, dict(headers), body))
        if method == "POST":
            return 201, {"Location": self.upload_url}, b""
        if method == "PATCH":
            self.offset += len(body)
            return 204, {"Upload-Offset": str(self.offset)}, b""
        if method == "HEAD":
            return 204, {"Upload-Offset": str(self.offset)}, b""
        if method == "DELETE":
            return 204, {}, b""
        raise AssertionError("unexpected method: " + method)


class SupabaseStorageTests(unittest.TestCase):
    def test_new_secret_key_uses_apikey_only(self):
        fake = FakeTusTransport()
        client = SupabaseStorageClient(
            "https://project.supabase.co", "sb_secret_test", "vyron-media", transport=fake
        )
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "clip.mp4"
            payload = b"video-data" * 1000
            path.write_bytes(payload)
            result = client.upload_file(path, "recordings/2026/12/clip.mp4")
        self.assertEqual(result["size_bytes"], len(payload))
        self.assertEqual(fake.calls[0][0], "POST")
        self.assertEqual(fake.calls[0][2]["apikey"], "sb_secret_test")
        self.assertNotIn("Authorization", fake.calls[0][2])
        self.assertEqual(fake.offset, len(payload))
        self.assertEqual(fake.calls[-1][0], "PATCH")

    def test_rejects_public_keys_and_unsafe_object_names(self):
        with self.assertRaises(MediaSyncConfigError):
            SupabaseStorageClient("https://project.supabase.co", "sb_publishable_x", "vyron-media")
        client = SupabaseStorageClient("https://project.supabase.co", "sb_secret_x", "vyron-media")
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "clip.mp4"
            path.write_bytes(b"data")
            with self.assertRaises(Exception):
                client.upload_file(path, "../escape.mp4")

    def test_create_worker_requires_all_media_sync_settings(self):
        self.assertIsNone(create_media_sync_worker(
            "/tmp/no-media", "/tmp/no-media/db.sqlite", env={}
        ).client)
        with self.assertRaises(MediaSyncConfigError):
            create_media_sync_worker(
                "/tmp/no-media", "/tmp/no-media/db.sqlite",
                env={"SUPABASE_URL":"https://project.supabase.co","SUPABASE_SECRET_KEY":"sb_secret_x"}
            )

    def test_delete_recording_removes_cloud_object_before_local_copy(self):
        fake = FakeTusTransport()
        client = SupabaseStorageClient(
            "https://project.supabase.co", "sb_secret_x", "vyron-media", transport=fake
        )
        with tempfile.TemporaryDirectory() as folder:
            media_dir = Path(folder) / "media"
            media_dir.mkdir()
            path = media_dir / "vyron_20261214_170000_1234abcd_000.mp4"
            path.write_bytes(b"fake-mp4-data")
            old = time.time() - 10
            import os
            os.utime(path, (old, old))
            worker = MediaSyncWorker(
                media_dir, Path(folder) / "state.sqlite", client,
                stable_age_seconds=5, scan_interval_seconds=5,
            )
            try:
                worker.scan_once()
                result = worker.delete_recording(path.name)
                self.assertTrue(result["deleted"])
                self.assertTrue(result["cloud_deleted"])
                self.assertFalse(path.exists())
                delete_call = [call for call in fake.calls if call[0] == "DELETE"][-1]
                self.assertEqual(delete_call[2]["Content-Type"], "application/json")
                self.assertIn(b"recordings/2026/12/", delete_call[3])
                self.assertEqual(worker.status()["tracked_files"], 0)
            finally:
                worker.close()

    def test_remote_delete_failure_keeps_local_recording(self):
        class DeleteFailure(FakeTusTransport):
            def __call__(self, method, url, headers, body):
                if method == "DELETE":
                    self.calls.append((method, url, dict(headers), body))
                    return 500, {}, b""
                return super().__call__(method, url, headers, body)

        fake = DeleteFailure()
        client = SupabaseStorageClient(
            "https://project.supabase.co", "sb_secret_x", "vyron-media", transport=fake
        )
        with tempfile.TemporaryDirectory() as folder:
            media_dir = Path(folder) / "media"
            media_dir.mkdir()
            path = media_dir / "vyron_20261214_170000_1234abcd_000.mp4"
            path.write_bytes(b"fake-mp4-data")
            old = time.time() - 10
            import os
            os.utime(path, (old, old))
            worker = MediaSyncWorker(
                media_dir, Path(folder) / "state.sqlite", client,
                stable_age_seconds=5, scan_interval_seconds=5,
            )
            try:
                worker.scan_once()
                with self.assertRaises(Exception):
                    worker.delete_recording(path.name)
                self.assertTrue(path.exists())
            finally:
                worker.close()

    def test_worker_scans_only_stable_mp4_and_does_not_duplicate_upload(self):
        fake = FakeTusTransport()
        client = SupabaseStorageClient(
            "https://project.supabase.co", "sb_secret_x", "vyron-media", transport=fake
        )
        with tempfile.TemporaryDirectory() as folder:
            media_dir = Path(folder) / "media"
            media_dir.mkdir()
            path = media_dir / "vyron_20261214_170000_1234abcd_000.mp4"
            path.write_bytes(b"fake-mp4-data")
            # Simulate a completed segment that is stable past the configured age.
            old = time.time() - 10
            import os
            os.utime(path, (old, old))
            worker = MediaSyncWorker(
                media_dir, Path(folder) / "state.sqlite", client,
                stable_age_seconds=5, scan_interval_seconds=5,
            )
            try:
                worker.scan_once()
                first_count = len(fake.calls)
                worker.scan_once()
                self.assertEqual(len(fake.calls), first_count)
                self.assertEqual(worker.status()["uploaded_files"], 1)
            finally:
                worker.close()


if __name__ == "__main__":
    unittest.main()
