import threading
import unittest

from vyron.device import SimulatedDevice
from vyron.hub import Hub
from vyron.telegram_bot import (
    BotConfigError,
    format_snapshot,
    handle_text,
    is_authorised,
    load_config,
    parse_text,
    parse_update,
    TelegramNotifier,
)

ALLOWED = {101, 202}


class TelegramPureTest(unittest.TestCase):
    def setUp(self):
        self.hub = Hub(SimulatedDevice())

    def reply(self, chat_id, text):
        return handle_text(self.hub, chat_id, text, ALLOWED)

    def test_unknown_chat_is_refused_everywhere(self):
        assert not is_authorised(303, ALLOWED)
        for text in ("/forward", "/estop", "/status", "/help"):
            assert "not an authorised" in self.reply(303, text)

    def test_authorised_help(self):
        assert "VYRON-X remote commands" in self.reply(101, "/help")

    def test_forward_moves_the_simulated_vehicle(self):
        reply = self.reply(101, "/forward 40")
        assert reply.startswith("ACCEPTED"), reply
        assert self.hub.device.telemetry().motor == "FORWARD"

    def test_stop_is_accepted(self):
        assert self.reply(101, "/stop").startswith("ACCEPTED")

    def test_pump_rejected_without_fire_class(self):
        reply = self.reply(101, "/pump")
        assert reply.startswith("REJECTED")
        assert "PUMP_BLOCKED" in reply

    def test_pump_accepted_after_fire_class(self):
        self.hub.device.simulate("fire_class", "A")
        assert self.reply(101, "/pump").startswith("ACCEPTED")

    def test_unknown_command(self):
        assert "Unknown command" in self.reply(101, "/launch")

    def test_status_includes_simulation_label(self):
        text = format_snapshot(self.hub.snapshot())
        assert "SIMULATED" in text
        assert "state:" in text

    def test_parse_text_strips_bot_suffix_and_reads_speed(self):
        assert parse_text("/forward@VyronXBot 25") == ("motion.forward", {"speed": 25})
        assert parse_text("/stop") == ("motion.stop", {})
        assert parse_text("/forward fast") == ("motion.forward", {"speed": "fast"})
        assert parse_text("hello") is None

    def test_parse_update(self):
        update = {"message": {"chat": {"id": 101}, "text": " /stop "}}
        assert parse_update(update) == (101, "/stop")
        # Edited messages are ignored so an edit cannot replay a command.
        assert parse_update({"edited_message": {"chat": {"id": 7}, "text": "/x"}}) is None
        assert parse_update({"message": {"chat": {}}}) is None
        assert parse_update({}) is None

    def test_config_requires_token_and_chat_ids(self):
        with self.assertRaises(BotConfigError):
            load_config({})
        with self.assertRaises(BotConfigError):
            load_config({
                "VYRON_TELEGRAM_TOKEN": "CHANGE_ME",
                "VYRON_TELEGRAM_CHAT_IDS": "1",
            })
        token, ids = load_config({
            "VYRON_TELEGRAM_TOKEN": "123:abc",
            "VYRON_TELEGRAM_CHAT_IDS": "1, 2",
        })
        self.assertEqual(token, "123:abc")
        self.assertEqual(ids, {1, 2})

    def test_notifier_sends_only_to_allowlisted_chats(self):
        sent = []
        completed = threading.Event()

        def fake_api(token, method, payload, timeout=40):
            sent.append((token, method, payload, timeout))
            completed.set()
            return {"ok": True}

        notifier = TelegramNotifier("test-token", {101, 202}, api=fake_api)
        notifier.start()
        try:
            self.assertTrue(notifier.notify("sensor warning"))
            self.assertTrue(completed.wait(1.0))
        finally:
            notifier.close()
        self.assertEqual({item[2]["chat_id"] for item in sent}, {101, 202})
        self.assertTrue(all(item[1] == "sendMessage" for item in sent))


if __name__ == "__main__":
    unittest.main()
