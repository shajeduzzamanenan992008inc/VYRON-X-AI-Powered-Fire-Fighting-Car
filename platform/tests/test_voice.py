import unittest

from vyron.device import SimulatedDevice
from vyron.hub import Hub
from vyron.voice import VoiceConversationService, parse_intent, ConversationContext
from vyron.protocol import CommandType


class VoiceTest(unittest.TestCase):
    def setUp(self):
        self.device = SimulatedDevice()
        self.device.connect()
        self.device.simulate("fire_class", "A")
        self.hub = Hub(self.device)
        self.voice = VoiceConversationService(hub=self.hub)

    def test_parse_intent_battery(self):
        intent = parse_intent("what is the battery", "en")
        self.assertEqual(intent.reply_hint, "battery")

    def test_battery_reply(self):
        turn = self.voice.handle_text("battery status", caller_authenticated=True)
        self.assertIn("Battery", turn["reply"] or turn["reply"])
        self.assertEqual(turn["language"], "en")

    def test_fire_reply(self):
        turn = self.voice.handle_text("is there fire", caller_authenticated=True)
        self.assertTrue("fire" in turn["reply"].lower() or "Fire" in turn["reply"])

    def test_command_requires_auth(self):
        turn = self.voice.handle_text("pump off", caller_authenticated=False)
        self.assertIn("authenticate", turn["reply"].lower())

    def test_command_with_auth(self):
        turn = self.voice.handle_text("pump off", caller_authenticated=True)
        self.assertIsNotNone(turn["command_result"])
        self.assertTrue(turn["command_result"]["accepted"])

    def test_language_switch_bengali(self):
        turn = self.voice.handle_text("তোমার ব্যাটারি কত", caller_authenticated=True)
        self.assertEqual(turn["language"], "bn")

    def test_context_from_telemetry(self):
        ctx = self.voice.context()
        self.assertFalse(ctx.simulated is None)
        self.assertEqual(ctx.fire_class, "A")

    def test_emergency_stop_is_not_downgraded_to_motion_stop(self):
        intent = parse_intent("emergency stop", "en")
        self.assertEqual(intent.command_type, CommandType.ESTOP)

    def test_unknown_reply(self):
        turn = self.voice.handle_text("blah blah", caller_authenticated=True)
        self.assertTrue(len(turn["reply"]) > 0)

    def test_provider_failure_is_not_replaced_with_a_success_shaped_reply(self):
        from vyron.cloud_ai import AIProviderError

        class FailingProvider:
            def converse(self, *_args):
                raise AIProviderError("all configured AI providers failed")

        self.voice.provider = FailingProvider()
        with self.assertRaisesRegex(AIProviderError, "all configured AI providers failed"):
            self.voice.handle_text("blah blah", caller_authenticated=True)


if __name__ == "__main__":
    unittest.main()
