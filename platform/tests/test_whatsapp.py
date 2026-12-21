import hashlib
import hmac
import json
import threading
import unittest

from vyron.whatsapp import WhatsAppConfig, WhatsAppConfigError, WhatsAppIntegration


ENV = {
    "WHATSAPP_ACCESS_TOKEN": "test-token",
    "WHATSAPP_PHONE_NUMBER_ID": "123456",
    "WHATSAPP_VERIFY_TOKEN": "verify-secret",
    "WHATSAPP_APP_SECRET": "app-secret",
    "WHATSAPP_ALLOWED_NUMBERS": "+8801712345678,8801812345678",
}


class WhatsAppTest(unittest.TestCase):
    def setUp(self):
        self.config = WhatsAppConfig.from_env(ENV)

    def test_requires_complete_configuration(self):
        self.assertIsNone(WhatsAppConfig.from_env({}))
        with self.assertRaises(WhatsAppConfigError):
            WhatsAppConfig.from_env({"WHATSAPP_ACCESS_TOKEN": "only-one"})

    def test_verification_challenge(self):
        client = WhatsAppIntegration(self.config)
        self.assertEqual(client.verify_challenge({
            "hub.mode": ["subscribe"],
            "hub.verify_token": ["verify-secret"],
            "hub.challenge": ["abc123"],
        }), "abc123")
        self.assertIsNone(client.verify_challenge({
            "hub.mode": ["subscribe"],
            "hub.verify_token": ["wrong"],
            "hub.challenge": ["abc123"],
        }))

    def test_signature_is_verified(self):
        client = WhatsAppIntegration(self.config)
        body = b'{"object":"whatsapp_business_account","entry":[]}'
        digest = hmac.new(b"app-secret", body, hashlib.sha256).hexdigest()
        self.assertTrue(client.verify_signature(body, "sha256=" + digest))
        self.assertFalse(client.verify_signature(body, "sha256=bad"))

    def test_inbound_allowlisted_message_is_queued_once(self):
        handled = []
        replied = threading.Event()

        def handler(sender, body):
            handled.append((sender, body))
            replied.set()
            return "VYRON-X status: ready"

        sent = []
        def fake_api(url, headers, payload, timeout=15):
            sent.append((url, headers, payload))
            return {"messages": [{"id": "out-1"}]}

        client = WhatsAppIntegration(self.config, on_message=handler, api=fake_api)
        client.start()
        try:
            data = {
                "object": "whatsapp_business_account",
                "entry": [{"changes": [{"value": {"messages": [{
                    "from": "8801712345678", "id": "wamid.1",
                    "type": "text", "text": {"body": "battery status"},
                }]}}]}],
            }
            raw = json.dumps(data).encode()
            signature = "sha256=" + hmac.new(b"app-secret", raw, hashlib.sha256).hexdigest()
            self.assertTrue(client.accept_webhook(raw, signature))
            self.assertTrue(client.accept_webhook(raw, signature))
            self.assertTrue(replied.wait(1.0))
        finally:
            client.close()
        self.assertEqual(handled, [("+8801712345678", "battery status")])
        self.assertEqual(len(sent), 1)
        self.assertEqual(sent[0][2]["to"], "8801712345678")

    def test_full_inbound_queue_does_not_consume_webhook_deduplication_id(self):
        handled = []
        processed = threading.Event()

        def handler(sender, body):
            handled.append((sender, body))
            processed.set()
            return ""

        client = WhatsAppIntegration(self.config, on_message=handler, queue_size=1)
        self.assertTrue(client.notify("occupy queue"))
        data = {
            "object": "whatsapp_business_account",
            "entry": [{"changes": [{"value": {"messages": [{
                "from": "8801712345678", "id": "wamid.retry",
                "type": "text", "text": {"body": "battery status"},
            }]}}]}],
        }
        raw = json.dumps(data).encode()
        signature = "sha256=" + hmac.new(b"app-secret", raw, hashlib.sha256).hexdigest()

        self.assertFalse(client.accept_webhook(raw, signature))
        client._queue.get_nowait()
        client._queue.task_done()
        client.start()
        try:
            self.assertTrue(client.accept_webhook(raw, signature))
            self.assertTrue(processed.wait(1.0))
        finally:
            client.close()
        self.assertEqual(handled, [("+8801712345678", "battery status")])

    def test_unknown_sender_is_ignored(self):
        client = WhatsAppIntegration(self.config)
        payload = {
            "object": "whatsapp_business_account",
            "entry": [{"changes": [{"value": {"messages": [{
                "from": "8801999999999", "id": "wamid.2",
                "type": "text", "text": {"body": "motor forward"},
            }]}}]}],
        }
        raw = json.dumps(payload).encode()
        signature = "sha256=" + hmac.new(b"app-secret", raw, hashlib.sha256).hexdigest()
        self.assertTrue(client.accept_webhook(raw, signature))
        self.assertEqual(client._queue.qsize(), 0)

    def test_malformed_signed_text_payload_is_ignored(self):
        client = WhatsAppIntegration(self.config)
        payload = {
            "object": "whatsapp_business_account",
            "entry": [{"changes": [{"value": {"messages": [{
                "from": "8801712345678", "id": "wamid.bad-text",
                "type": "text", "text": ["not", "an", "object"],
            }]}}]}],
        }
        raw = json.dumps(payload).encode()
        signature = "sha256=" + hmac.new(b"app-secret", raw, hashlib.sha256).hexdigest()

        self.assertTrue(client.accept_webhook(raw, signature))
        self.assertEqual(client.status()["queue_depth"], 0)

    def test_send_text_restricts_recipient_and_uses_graph_api(self):
        captured = {}
        def fake_api(url, headers, payload, timeout=15):
            captured.update(url=url, headers=headers, payload=payload)
            return {"messages": [{"id": "sent"}]}
        client = WhatsAppIntegration(self.config, api=fake_api)
        self.assertFalse(client.send_text("+8801999999999", "hello"))
        self.assertTrue(client.send_text("+8801712345678", "hello"))
        self.assertIn("/v27.0/123456/messages", captured["url"])
        self.assertEqual(captured["headers"]["Authorization"], "Bearer test-token")
        self.assertEqual(captured["payload"]["text"]["body"], "hello")


if __name__ == "__main__":
    unittest.main()
