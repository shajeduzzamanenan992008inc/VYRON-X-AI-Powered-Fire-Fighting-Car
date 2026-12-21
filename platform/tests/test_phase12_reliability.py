"""Phase 12: cloud archive, messaging and telephony reliability regressions."""

import hashlib
import hmac
import json
import threading
import time
import unittest
import urllib.error
from pathlib import Path
import tempfile

from vyron.archive import ArchiveStore, ArchiveWorker, SupabaseArchiveClient
from vyron.caller_auth import AuthorizedCaller, CallerAuthenticator, CallerRole
from vyron.device import SimulatedDevice, Telemetry
from vyron.emergency_calls import (
    EmergencyCallEngine,
    EmergencyContact,
    EmergencyEvent,
    EmergencyPolicy,
    EmergencyType,
)
from vyron.hub import Hub
from vyron.telegram_bot import TelegramNotifier, parse_update
from vyron.telephony import CallSeverity, CallState, TelephonyConfig, TelephonyManager
from vyron.whatsapp import WhatsAppConfig, WhatsAppIntegration


WHATSAPP_ENV = {
    "WHATSAPP_ACCESS_TOKEN": "test-token",
    "WHATSAPP_PHONE_NUMBER_ID": "123456",
    "WHATSAPP_VERIFY_TOKEN": "verify-secret",
    "WHATSAPP_APP_SECRET": "app-secret",
    "WHATSAPP_ALLOWED_NUMBERS": "+8801712345678",
}


def signed_whatsapp(message_payload):
    body = {
        "object": "whatsapp_business_account",
        "entry": [{"changes": [{"value": {"messages": [message_payload]}}]}],
    }
    raw = json.dumps(body).encode()
    signature = "sha256=" + hmac.new(b"app-secret", raw, hashlib.sha256).hexdigest()
    return raw, signature


class ArchiveCloudTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = ArchiveStore(Path(self.tmp.name) / "archive.sqlite3")

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def test_duplicate_record_id_is_idempotent(self):
        first = self.store.record("event", {"value": 1}, record_id="r1")
        second = self.store.record("event", {"value": 2}, record_id="r1")
        self.assertEqual(first, "r1")
        self.assertEqual(second, "r1")
        listing = self.store.list_records()
        self.assertEqual(listing["total"], 1)
        self.assertEqual(listing["records"][0]["payload"], {"value": 1})

    def test_prune_removes_only_records_older_than_retention(self):
        now = 10_000_000_000_000
        old = now - 100 * 86400 * 1000
        self.store.record("event", {"old": True}, record_id="old", recorded_at_ms=old)
        self.store.record("event", {"old": False}, record_id="new", recorded_at_ms=now)
        deleted = self.store.prune(90, now_ms=now)
        self.assertEqual(deleted, ["old"])
        self.assertEqual(self.store.pending_deletions(), ["old"])
        remaining = {item["record_id"] for item in self.store.list_records()["records"]}
        self.assertEqual(remaining, {"new"})
        with self.assertRaises(ValueError):
            self.store.prune(0)
        with self.assertRaises(ValueError):
            self.store.prune(999999)

    def test_upsert_is_idempotent_and_uses_conflict_key(self):
        calls = []

        def transport(method, url, payload):
            calls.append((method, url, payload))
            return {}

        client = SupabaseArchiveClient(
            "https://example.supabase.co", "sb_secret_unit_test", transport=transport
        )
        self.store.record("event", {"n": 1}, record_id="dup", recorded_at_ms=1000)
        rows = self.store.unsynced()
        client.upsert(rows)
        client.upsert(rows)
        self.assertEqual(len(calls), 2)
        self.assertIn("on_conflict=record_id", calls[0][1])
        self.assertEqual(calls[0][2][0]["record_id"], "dup")
        self.assertTrue(calls[0][2][0]["recorded_at"].endswith("Z"))
        self.assertEqual(calls[0], calls[1])

    def test_archive_worker_retries_after_cloud_failure(self):
        attempts = []

        class FlakyCloud:
            def __init__(self):
                self.failures = 0

            def upsert(self, records):
                attempts.append(len(records))
                if self.failures < 1:
                    self.failures += 1
                    raise RuntimeError("network offline")

            def delete_ids(self, ids):
                return None

        cloud = FlakyCloud()
        store = ArchiveStore(Path(self.tmp.name) / "worker.sqlite3")
        hub = Hub(SimulatedDevice())
        worker = ArchiveWorker(store, cloud, telemetry_interval_s=60, sync_interval_s=0.5)
        store.record("event", {"queued": True}, record_id="q1")
        worker.start(hub)
        try:
            deadline = time.monotonic() + 5.0
            while time.monotonic() < deadline:
                if store.stats()["unsynced_records"] == 0:
                    break
                time.sleep(0.1)
            self.assertEqual(store.stats()["unsynced_records"], 0)
            self.assertGreaterEqual(len(attempts), 2)
            self.assertEqual(worker.status()["last_error"], "")
        finally:
            worker.close()


class TelegramReliabilityTest(unittest.TestCase):
    def test_malformed_update_is_ignored(self):
        self.assertIsNone(parse_update({}))
        self.assertIsNone(parse_update({"message": {}}))
        self.assertIsNone(parse_update({"callback_query": {"data": "/pump"}}))
        self.assertIsNone(parse_update({"message": {"chat": {"id": 1}}}))
        self.assertIsNone(parse_update({"message": {"chat": {"id": "1"}, "text": "hi"}}))

    def test_notifier_backpressure_and_network_failure_survival(self):
        failures = {"count": 0}

        def flaky_api(token, method, payload, timeout=15):
            failures["count"] += 1
            raise urllib.error.URLError("provider timeout")

        notifier = TelegramNotifier("token", {101, 202}, api=flaky_api, max_queue=2)
        notifier.start()
        try:
            self.assertTrue(notifier.notify("first alert"))
            self.assertTrue(notifier.notify("second alert"))
            deadline = time.monotonic() + 2.0
            while failures["count"] < 2 and time.monotonic() < deadline:
                time.sleep(0.05)
            self.assertGreaterEqual(failures["count"], 2)
            # The worker survives a provider timeout and stays available.
            notifier.close(timeout=1.0)
            self.assertFalse(notifier.notify("after close"))

            idle = TelegramNotifier("token", {101}, api=flaky_api, max_queue=1)
            self.assertTrue(idle.notify("queued"))
            self.assertFalse(idle.notify("over capacity"))
        finally:
            notifier.close(timeout=1.0)

    def test_provider_retry_storm_is_rate_separated(self):
        calls = []
        stop = threading.Event()

        def slow_api(token, method, payload, timeout=15):
            calls.append(time.monotonic())
            raise urllib.error.URLError("telegram unavailable")

        notifier = TelegramNotifier("token", {101}, api=slow_api, max_queue=8)
        notifier.start()
        try:
            for index in range(4):
                notifier.notify("alert %d" % index)
            deadline = time.monotonic() + 2.0
            while len(calls) < 4 and time.monotonic() < deadline:
                time.sleep(0.02)
            self.assertEqual(len(calls), 4)
        finally:
            notifier.close(timeout=1.0)
            stop.set()


class WhatsAppReliabilityTest(unittest.TestCase):
    def setUp(self):
        self.config = WhatsAppConfig.from_env(WHATSAPP_ENV)

    def test_malformed_signed_payloads_are_ignored_without_error(self):
        client = WhatsAppIntegration(self.config)
        for message in (
            {"from": "8801712345678", "id": "m1", "type": "text", "text": "not-an-object"},
            {"from": "8801712345678", "id": "m2", "type": "image"},
            {"from": "8801712345678", "id": "", "type": "text", "text": {"body": "hi"}},
            {"from": "8801999999999", "id": "m3", "type": "text",
             "text": {"body": "pump on"}},
        ):
            raw, signature = signed_whatsapp(message)
            self.assertTrue(client.accept_webhook(raw, signature))
        self.assertEqual(client.status()["queue_depth"], 0)

    def test_malformed_signatures_and_replayed_messages(self):
        client = WhatsAppIntegration(self.config)
        raw, signature = signed_whatsapp({
            "from": "8801712345678", "id": "replay-1",
            "type": "text", "text": {"body": "status"},
        })
        self.assertFalse(client.accept_webhook(raw, "sha256="))
        self.assertFalse(client.accept_webhook(raw, "sha1=abc"))
        self.assertFalse(client.accept_webhook(raw, "sha256=" + "0" * 64))
        self.assertTrue(client.accept_webhook(raw, signature))
        self.assertTrue(client.accept_webhook(raw, signature))
        self.assertEqual(client.status()["queue_depth"], 1)

    def test_full_queue_rejects_without_marking_message_seen(self):
        client = WhatsAppIntegration(self.config, queue_size=1)
        raw1, sig1 = signed_whatsapp({
            "from": "8801712345678", "id": "full-1",
            "type": "text", "text": {"body": "first"},
        })
        raw2, sig2 = signed_whatsapp({
            "from": "8801712345678", "id": "full-2",
            "type": "text", "text": {"body": "second"},
        })
        self.assertTrue(client.accept_webhook(raw1, sig1))
        self.assertFalse(client.accept_webhook(raw2, sig2))
        self.assertEqual(client.status()["last_error"], "WhatsApp inbound queue full")
        # Drain one item and retry the provider's redelivery.
        client._queue.get_nowait()
        self.assertTrue(client.accept_webhook(raw2, sig2))
        self.assertEqual(client.status()["queue_depth"], 1)

    def test_send_and_notify_reject_unauthorized_or_empty_messages(self):
        sent = []

        def api(url, headers, payload, timeout=15):
            sent.append(payload)
            return {"messages": [{"id": "ok"}]}

        client = WhatsAppIntegration(self.config, api=api)
        self.assertFalse(client.send_text("+8801999999999", "hello"))
        self.assertFalse(client.send_text("+8801712345678", ""))
        self.assertFalse(client.notify(""))
        self.assertTrue(client.send_text("+8801712345678", "hello"))
        self.assertEqual(len(sent), 1)


class FakeModemBackend:
    def __init__(self):
        self.in_call = False
        self.dialed = []

    def dial(self, number):
        self.dialed.append(number)
        self.in_call = True
        return True

    def answer(self):
        self.in_call = True
        return True

    def hangup(self):
        self.in_call = False
        return True

    def is_ringing(self):
        return False

    def is_in_call(self):
        return self.in_call

    def caller_id(self):
        return ""


class TelephonyReliabilityTest(unittest.TestCase):
    def test_call_state_transitions_and_pin_lock(self):
        clock = [1000]
        auth = CallerAuthenticator()
        auth.register(AuthorizedCaller(
            number="+8801712345678", label="op",
            role=CallerRole.OPERATOR, pin="1234",
        ))
        manager = TelephonyManager(
            config=TelephonyConfig(manual_answer=True, ring_timeout_ms=5000,
                                   call_cooldown_ms=60000),
            auth=auth,
            backend=FakeModemBackend(),
            now_ms_fn=lambda: clock[0],
        )
        call = manager.on_ring("+8801712345678")
        self.assertEqual(call.state, CallState.RINGING)
        self.assertTrue(manager.answer_incoming(call))
        self.assertEqual(call.state, CallState.AUTHENTICATING)
        # PIN locked until verified with the correct value.
        self.assertFalse(manager.verify_caller_pin("0000")[0])
        self.assertTrue(manager.verify_caller_pin("1234")[0])
        self.assertEqual(call.state, CallState.DETECTING_LANGUAGE)
        self.assertTrue(manager.hangup())
        self.assertIsNone(manager.active_call())

    def test_unauthorized_caller_and_outgoing_cooldown(self):
        auth = CallerAuthenticator()
        auth.register(AuthorizedCaller(number="+8801712345678", role=CallerRole.OPERATOR))
        clock = [1000]
        manager = TelephonyManager(
            config=TelephonyConfig(call_cooldown_ms=60000),
            auth=auth, backend=FakeModemBackend(), now_ms_fn=lambda: clock[0],
        )
        call = manager.on_ring("+8801999999999")
        self.assertEqual(call.outcome.value, "unauthorized")
        self.assertFalse(manager.answer_incoming(call))

        first = manager.request_outgoing("+8801700000000", "operator test")
        self.assertIsNotNone(first)
        self.assertIsNone(manager.request_outgoing("+8801700000000", "operator test"))
        manager.hangup()
        self.assertIsNone(manager.request_outgoing("+8801700000000", "operator test"))

    def test_emergency_engine_refuses_unconfirmed_fire_class(self):
        backend = FakeModemBackend()
        manager = TelephonyManager(backend=backend, now_ms_fn=lambda: 1000)
        policy = EmergencyPolicy(
            contacts=[EmergencyContact(number="+15555550101", language="en", priority=0)],
            cooldown_ms=1000,
        )
        engine = EmergencyCallEngine(manager, policy)
        event = EmergencyEvent(
            event_id="e1",
            event_type=EmergencyType.FIRE_CONFIRMED,
            severity=CallSeverity.CRITICAL,
            telemetry=Telemetry(fire_class="UNKNOWN"),
            timestamp_ms=1000,
        )
        self.assertEqual(engine.trigger(event), [])
        self.assertEqual(backend.dialed, [])


if __name__ == "__main__":
    unittest.main()
