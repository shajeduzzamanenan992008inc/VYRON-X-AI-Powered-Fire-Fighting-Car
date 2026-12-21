"""Phase 14 resilience tests: Telegram, WhatsApp, DTMF and archive restore."""

import hashlib
import hmac
import json
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

from vyron.archive import ArchiveStore
from vyron.caller_auth import AuthorizedCaller, CallerAuthenticator, CallerRole
from vyron.telegram_bot import parse_update
from vyron.telephony import CallState, TelephonyConfig, TelephonyManager
from vyron.whatsapp import WhatsAppConfig, WhatsAppIntegration


class FakeBackend:
    def __init__(self):
        self.ringing = False
        self.in_call = False
        self.caller = ""

    def dial(self, number):
        self.in_call = True
        return True

    def answer(self):
        self.in_call = True
        return True

    def hangup(self):
        self.in_call = False
        return True

    def is_ringing(self):
        return self.ringing

    def is_in_call(self):
        return self.in_call

    def caller_id(self):
        return self.caller


class TelegramSafetyTest(unittest.TestCase):
    def test_edited_message_is_never_a_command(self):
        self.assertIsNone(parse_update({
            "edited_message": {"chat": {"id": 7}, "text": "/estop"},
        }))
        # The regular message is still parsed; the edited copy is ignored.
        self.assertEqual(
            parse_update({
                "message": {"chat": {"id": 7}, "text": "/stop"},
                "edited_message": {"chat": {"id": 7}, "text": "/estop"},
            }),
            (7, "/stop"),
        )

    def test_notifier_deduplicates_and_reports_status(self):
        sent = []
        completed = threading.Event()

        def fake_api(token, method, payload, timeout=40):
            sent.append(payload["chat_id"])
            completed.set()
            return {"ok": True}

        clock = [100.0]
        notifier = __import__("vyron.telegram_bot", fromlist=["TelegramNotifier"]).TelegramNotifier(
            "tok", {101, 202}, api=fake_api, dedupe_window_s=5.0, clock=lambda: clock[0])
        notifier.start()
        try:
            self.assertTrue(notifier.notify("fire warning"))
            self.assertFalse(notifier.notify("fire warning"))
            self.assertTrue(completed.wait(1.0))
            clock[0] = 106.0
            self.assertTrue(notifier.notify("fire warning"))
        finally:
            notifier.close(timeout=3.0)
        status = notifier.status()
        self.assertTrue(status["configured"])
        self.assertFalse(status["worker_running"])
        self.assertEqual(status["deduplicated"], 1)
        self.assertGreaterEqual(status["sent"], 4)
        self.assertEqual(status["failed"], 0)

    def test_notifier_queue_full_reports_dropped(self):
        from vyron.telegram_bot import TelegramNotifier

        notifier = TelegramNotifier("tok", {101}, api=lambda *a, **k: {"ok": True}, max_queue=1)
        self.assertTrue(notifier.notify("first"))
        self.assertFalse(notifier.notify("second"))
        status = notifier.status()
        self.assertEqual(status["dropped"], 1)
        self.assertEqual(status["queue_depth"], 1)


class TelegramPhotoTest(unittest.TestCase):
    def test_notifier_sends_photo_through_photo_api(self):
        from vyron.telegram_bot import TelegramNotifier

        sent = []
        done = threading.Event()

        def fake_photo(token, chat_id, photo, caption):
            sent.append((chat_id, len(photo), caption))
            done.set()
            return {"ok": True}

        notifier = TelegramNotifier(
            "tok", {101}, api=lambda *a, **k: {"ok": True}, photo_api=fake_photo)
        self.assertFalse(notifier.notify_photo(b"not an image"))
        self.assertFalse(notifier.notify_photo(b""))
        jpeg = b"\xff\xd8\xff\xe0" + b"x" * 10
        self.assertTrue(notifier.notify_photo(jpeg, "evidence"))
        notifier.start()
        try:
            self.assertTrue(done.wait(1.0))
        finally:
            notifier.close(timeout=3.0)
        self.assertEqual(sent, [(101, len(jpeg), "evidence")])
        status = notifier.status()
        self.assertEqual(status["photos_sent"], 1)
        self.assertEqual(status["photo_failed"], 0)

    def test_multipart_request_is_bounded_and_validated(self):
        from unittest.mock import patch
        from vyron import telegram_bot

        captured = {}

        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self):
                return b'{"ok": true}'

        def fake_urlopen(request, timeout=0):
            captured["url"] = request.full_url
            captured["body"] = request.data
            captured["headers"] = {k.lower(): v for k, v in request.header_items()}
            captured["timeout"] = timeout
            return FakeResponse()

        with patch.object(telegram_bot.urllib.request, "urlopen", fake_urlopen):
            result = telegram_bot._send_photo_request(
                "123:abc", 101, b"\xff\xd8\xff\xe0data", "caption text")
        self.assertEqual(result, {"ok": True})
        self.assertTrue(captured["url"].endswith("/bot123:abc/sendPhoto"))
        self.assertIn(b'name="chat_id"', captured["body"])
        self.assertIn(b"101", captured["body"])
        self.assertIn(b'filename="evidence.jpg"', captured["body"])
        self.assertIn(b"caption text", captured["body"])
        self.assertIn("multipart/form-data; boundary=", captured["headers"]["content-type"])
        with self.assertRaises(ValueError):
            telegram_bot._send_photo_request("t", 1, b"GIF89a")
        with self.assertRaises(ValueError):
            telegram_bot._send_photo_request("t", 1, b"")


class WhatsAppReliabilityTest(unittest.TestCase):
    ENV = {
        "WHATSAPP_ACCESS_TOKEN": "test-token",
        "WHATSAPP_PHONE_NUMBER_ID": "123456",
        "WHATSAPP_VERIFY_TOKEN": "verify-secret",
        "WHATSAPP_APP_SECRET": "app-secret",
        "WHATSAPP_ALLOWED_NUMBERS": "+8801712345678",
    }

    def setUp(self):
        self.config = WhatsAppConfig.from_env(self.ENV)

    def _signed(self, payload):
        raw = json.dumps(payload).encode()
        signature = "sha256=" + hmac.new(b"app-secret", raw, hashlib.sha256).hexdigest()
        return raw, signature

    def test_status_counts_received_duplicates_and_unauthorised(self):
        client = WhatsAppIntegration(self.config)
        payload = {
            "object": "whatsapp_business_account",
            "entry": [{"changes": [{"value": {"messages": [{
                "from": "8801712345678", "id": "wamid.dup",
                "type": "text", "text": {"body": "status"},
            }]}}]}],
        }
        raw, signature = self._signed(payload)
        self.assertTrue(client.accept_webhook(raw, signature))
        self.assertTrue(client.accept_webhook(raw, signature))
        status = client.status()
        self.assertEqual(status["received"], 1)
        self.assertEqual(status["deduplicated"], 1)
        self.assertEqual(status["queue_depth"], 1)

        unauthorised = {
            "object": "whatsapp_business_account",
            "entry": [{"changes": [{"value": {"messages": [{
                "from": "8801999999999", "id": "wamid.bad",
                "type": "text", "text": {"body": "pump on"},
            }]}}]}],
        }
        raw, signature = self._signed(unauthorised)
        self.assertTrue(client.accept_webhook(raw, signature))
        status = client.status()
        self.assertEqual(status["ignored_unauthorised"], 1)
        self.assertEqual(status["queue_depth"], 1)

    def test_worker_counts_sent_and_failed_deliveries(self):
        client = WhatsAppIntegration(self.config, on_message=lambda sender, body: "reply")

        def failing_api(url, headers, payload, timeout=15):
            raise OSError("network down")

        client._api = failing_api
        # A queued outbound alert fails and increments the failure counter.
        payload = {
            "object": "whatsapp_business_account",
            "entry": [{"changes": [{"value": {"messages": [{
                "from": "8801712345678", "id": "wamid.fail",
                "type": "text", "text": {"body": "hello"},
            }]}}]}],
        }
        raw, signature = self._signed(payload)
        self.assertTrue(client.accept_webhook(raw, signature))
        client.start()
        try:
            deadline = time.time() + 2.0
            while time.time() < deadline and client.status()["failed"] == 0:
                time.sleep(0.02)
        finally:
            client.close(timeout=3.0)
        status = client.status()
        self.assertGreaterEqual(status["failed"], 1)
        self.assertEqual(status["sent"], 0)

        sent = []
        client2 = WhatsAppIntegration(self.config, api=lambda url, headers, payload, timeout=15: (
            sent.append(payload) or {"messages": [{"id": "out-1"}]}))
        client2.start()
        try:
            self.assertTrue(client2.notify("alert"))
            deadline = time.time() + 2.0
            while time.time() < deadline and client2.status()["sent"] == 0:
                time.sleep(0.02)
        finally:
            client2.close(timeout=3.0)
        self.assertEqual(client2.status()["sent"], 1)
        self.assertEqual(len(sent), 1)


class DtmfLanguageTest(unittest.TestCase):
    def setUp(self):
        self.backend = FakeBackend()
        self.auth = CallerAuthenticator()
        self.auth.register(AuthorizedCaller(
            number="+8801712345678", label="op", role=CallerRole.OPERATOR, language="en"))
        self.mgr = TelephonyManager(
            config=TelephonyConfig(auto_answer=False),
            auth=self.auth, backend=self.backend, now_ms_fn=lambda: 1000,
        )

    def test_dtmf_selects_language_only_after_pin_verification(self):
        self.assertEqual(self.mgr.handle_dtmf("2"), (False, "no active call"))
        self.mgr.on_ring("+8801712345678")
        ok = self.mgr.answer_incoming()
        self.assertTrue(ok)
        call = self.mgr.active_call()
        self.assertEqual(call.state, CallState.DETECTING_LANGUAGE)
        self.assertEqual(self.mgr.handle_dtmf("2"), (True, "bn"))
        self.assertEqual(call.language, "bn")
        ok, detail = self.mgr.handle_dtmf("*")
        self.assertFalse(ok)
        self.assertIn("no language mapping", detail)
        self.assertFalse(self.mgr.handle_dtmf("x")[0])
        kinds = [event["kind"] for event in self.mgr.events()]
        self.assertIn("call.dtmf_language", kinds)

    def test_unverified_pin_caller_cannot_change_language(self):
        self.mgr.on_ring("+8801712345678")
        # Force the call into AUTHENTICATING with PIN not verified.
        self.mgr._active.auth_verified = False
        self.mgr._active.direction = self.mgr._active.direction.INCOMING
        ok, detail = self.mgr.handle_dtmf("2")
        self.assertFalse(ok)
        self.assertIn("PIN", detail)


class ArchiveRestoreTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "archive.db"
        self.store = ArchiveStore(self.path)

    def tearDown(self):
        self.store.close()
        self.temp.cleanup()

    def test_export_delete_restore_is_idempotent(self):
        first = self.store.record("event", {"detail": "flame"}, record_id="r1", sequence=1)
        self.store.record("telemetry", {"battery_v": 12.3}, record_id="r2", sequence=2)
        backup = self.store.export_json()
        self.store.delete(record_ids=[first, "r2"])
        self.assertEqual(self.store.stats()["total_records"], 0)
        result = self.store.import_records(backup)
        self.assertEqual(result["imported"], 2)
        self.assertEqual(result["skipped"], 0)
        self.assertEqual(result["invalid"], 0)
        restored = self.store.list_records()
        self.assertEqual(restored["total"], 2)
        self.assertTrue(all(not record["cloud_synced"] for record in restored["records"]))
        again = self.store.import_records(backup)
        self.assertEqual(again["imported"], 0)
        self.assertEqual(again["skipped"], 2)

    def test_invalid_backup_and_invalid_records_are_rejected(self):
        with self.assertRaises(ValueError):
            self.store.import_records(b"not json")
        with self.assertRaises(ValueError):
            self.store.import_records({"schema_version": 2, "records": []})
        result = self.store.import_records({
            "schema_version": 1,
            "records": [
                {"record_id": "ok1", "record_type": "event",
                 "recorded_at_ms": 1000, "payload": {"x": 1}},
                {"record_id": "", "record_type": "event",
                 "recorded_at_ms": 1000, "payload": {}},
                {"record_id": "bad2", "record_type": "event",
                 "recorded_at_ms": 1000, "payload": "not-an-object"},
                {"record_id": "bad3", "record_type": "../evil",
                 "recorded_at_ms": 1000, "payload": {}},
            ],
        })
        self.assertEqual(result["imported"], 1)
        self.assertEqual(result["invalid"], 3)

    def test_restore_cli_dry_run_and_import(self):
        self.store.record("event", {"detail": "gas"}, record_id="cli1")
        backup_bytes = self.store.export_json()
        backup_file = Path(self.temp.name) / "backup.json"
        backup_file.write_bytes(backup_bytes)
        self.store.delete(record_ids=["cli1"])
        tool = Path(__file__).resolve().parent.parent / "tools" / "restore_archive.py"
        dry = subprocess.run(
            [sys.executable, str(tool), "--archive", str(self.path),
             "--input", str(backup_file), "--dry-run"],
            capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(dry.returncode, 0, dry.stdout + dry.stderr)
        self.assertEqual(self.store.stats()["total_records"], 0)
        real = subprocess.run(
            [sys.executable, str(tool), "--archive", str(self.path),
             "--input", str(backup_file)],
            capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(real.returncode, 0, real.stdout + real.stderr)
        self.assertEqual(self.store.stats()["total_records"], 1)
        bad = subprocess.run(
            [sys.executable, str(tool), "--archive", str(self.path),
             "--input", str(backup_file) + ".missing"],
            capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(bad.returncode, 1)


if __name__ == "__main__":
    unittest.main()
