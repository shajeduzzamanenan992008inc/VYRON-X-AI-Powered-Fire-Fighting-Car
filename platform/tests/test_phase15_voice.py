"""Phase 15 voice confirmation and normalization tests."""

import unittest

from vyron.device import SimulatedDevice
from vyron.hub import Hub
from vyron.voice import VoiceConversationService, normalize_text


class Clock:
    def __init__(self):
        self.value = 1000.0

    def __call__(self):
        return self.value


class VoiceConfirmationTest(unittest.TestCase):
    def setUp(self):
        self.device = SimulatedDevice()
        self.device.connect()
        self.device.simulate("fire_class", "A")
        self.hub = Hub(self.device)
        self.clock = Clock()
        self.voice = VoiceConversationService(
            hub=self.hub, pending_ttl_s=10, clock=self.clock,
        )

    def test_normalization(self):
        self.assertEqual(normalize_text("  PUMP\u200b   ON  "), "PUMP ON")
        self.assertEqual(normalize_text("\uff30\uff35\uff2d\uff30"), "PUMP")

    def test_sensitive_command_requires_confirmation(self):
        turn = self.voice.handle_text(
            "pump on", caller_authenticated=True, require_confirmation=True,
        )
        self.assertTrue(turn["confirmation_required"])
        self.assertIsNone(turn["command_result"])
        self.assertTrue(turn["confirmation_token"])
        self.assertEqual(self.hub.seq, 0)

        confirmed = self.voice.confirm_pending(
            turn["confirmation_token"], caller_authenticated=True,
        )
        self.assertTrue(confirmed["command_result"]["accepted"])
        # The token is one-use.
        again = self.voice.confirm_pending(
            turn["confirmation_token"], caller_authenticated=True,
        )
        self.assertIn("expired or invalid", again["reply"])
        self.assertIsNone(again["command_result"])

    def test_safe_command_does_not_require_confirmation(self):
        turn = self.voice.handle_text(
            "pump off", caller_authenticated=True, require_confirmation=True,
        )
        self.assertFalse(turn.get("confirmation_required", False))
        self.assertIsNotNone(turn["command_result"])

    def test_confirmation_token_expires(self):
        turn = self.voice.handle_text(
            "forward", caller_authenticated=True, require_confirmation=True,
        )
        self.clock.value += 11
        expired = self.voice.confirm_pending(
            turn["confirmation_token"], caller_authenticated=True,
        )
        self.assertIsNone(expired["command_result"])
        self.assertIn("expired or invalid", expired["reply"])

    def test_confirmation_requires_authentication(self):
        turn = self.voice.handle_text(
            "pump on", caller_authenticated=True, require_confirmation=True,
        )
        refusal = self.voice.confirm_pending(turn["confirmation_token"])
        self.assertIn("authenticate", refusal["reply"].lower())
        self.assertIsNone(refusal["command_result"])

    def test_commands_still_require_authentication(self):
        turn = self.voice.handle_text(
            "pump on", caller_authenticated=False, require_confirmation=True,
        )
        self.assertIn("authenticate", turn["reply"].lower())
        self.assertIsNone(turn["command_result"])
        self.assertFalse(turn.get("confirmation_required", False))

    def test_confirmation_only_valid_for_its_command(self):
        first = self.voice.handle_text(
            "pump on", caller_authenticated=True, require_confirmation=True,
        )
        second = self.voice.handle_text(
            "forward", caller_authenticated=True, require_confirmation=True,
            confirmation_token=first["confirmation_token"],
        )
        # A token issued for pump.on must not authorize motion.
        self.assertTrue(second["confirmation_required"])
        self.assertNotEqual(second["confirmation_token"], first["confirmation_token"])


if __name__ == "__main__":
    unittest.main()
