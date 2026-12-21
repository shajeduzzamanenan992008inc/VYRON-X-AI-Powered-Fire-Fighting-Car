"""Phase 15 messaging retry/backoff tests (no live services)."""

import threading
import unittest

from vyron.telegram_bot import TelegramNotifier
from vyron.whatsapp import WhatsAppConfig, WhatsAppIntegration


class FlakyTelegramAPI:
    def __init__(self):
        self.calls = []
        self.sent = threading.Event()

    def __call__(self, token, method, payload=None, timeout=15):
        self.calls.append((method, payload))
        if len(self.calls) == 1:
            raise TimeoutError("temporary Telegram outage")
        self.sent.set()
        return {"ok": True, "result": {}}


class TelegramRetryTest(unittest.TestCase):
    def test_transient_send_failure_is_retried(self):
        api = FlakyTelegramAPI()
        notifier = TelegramNotifier(
            "token", {123}, api=api, retry_attempts=2,
            retry_backoff_s=0, sleeper=lambda _seconds: None,
        )
        notifier.start()
        try:
            self.assertTrue(notifier.notify("fire warning"))
            self.assertTrue(api.sent.wait(2.0))
        finally:
            notifier.close(timeout=3.0)
        self.assertEqual(notifier.sent, 1)
        self.assertEqual(notifier.failed, 0)
        self.assertEqual(notifier.retried, 1)
        self.assertEqual([call[0] for call in api.calls], ["sendMessage", "sendMessage"])

    def test_status_reports_retry_counter(self):
        notifier = TelegramNotifier("token", {1})
        self.assertIn("retried", notifier.status())


class WhatsAppRetryTest(unittest.TestCase):
    def setUp(self):
        self.config = WhatsAppConfig(
            access_token="test-token",
            phone_number_id="123456789",
            verify_token="verify",
            app_secret="app-secret",
            allowed_numbers={"+8801712345678"},
        )

    def test_transient_outbound_failure_is_retried(self):
        calls = []

        def api(url, headers, payload, timeout=15):
            calls.append(payload)
            if len(calls) == 1:
                raise TimeoutError("temporary Graph API outage")
            return {"messages": [{"id": "wamid.out"}]}

        client = WhatsAppIntegration(
            self.config, api=api, retry_attempts=2,
            retry_backoff_s=0, sleeper=lambda _seconds: None,
        )
        self.assertTrue(client.send_text("+8801712345678", "status ready"))
        self.assertEqual(len(calls), 2)
        self.assertEqual(client.retried_count, 1)

    def test_status_reports_retry_counter(self):
        client = WhatsAppIntegration(self.config)
        self.assertIn("retried", client.status())


if __name__ == "__main__":
    unittest.main()
