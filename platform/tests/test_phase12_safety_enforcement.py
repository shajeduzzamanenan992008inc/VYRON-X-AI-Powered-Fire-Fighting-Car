"""Phase 12: prove no transport or AI path bypasses the SafetyGate."""

import json
import threading
import unittest

from vyron.device import SimulatedDevice
from vyron.hub import Hub
from vyron.mcp import McpService
from vyron.protocol import Command, CommandType, Reject
from vyron.telegram_bot import handle_text
from vyron.voice import VoiceConversationService
from vyron.whatsapp import WhatsAppConfig, WhatsAppIntegration


ALLOWED_CHATS = {101}
WHATSAPP_ENV = {
    "WHATSAPP_ACCESS_TOKEN": "test-token",
    "WHATSAPP_PHONE_NUMBER_ID": "123456",
    "WHATSAPP_VERIFY_TOKEN": "verify-secret",
    "WHATSAPP_APP_SECRET": "app-secret",
    "WHATSAPP_ALLOWED_NUMBERS": "+8801712345678",
}


class FingerprintDevice(SimulatedDevice):
    """Counts actuator commands that reach the device link."""

    def __init__(self):
        super().__init__()
        self.applied = []

    def apply(self, command):
        self.applied.append(command.type.value)
        return super().apply(command)


class SafetyEnforcementTest(unittest.TestCase):
    def setUp(self):
        self.device = FingerprintDevice()
        self.device.connect()
        self.hub = Hub(self.device)
        self.voice = VoiceConversationService(hub=self.hub)
        self.mcp = McpService(self.hub, voice_service=self.voice)
        self._mcp_request("initialize", {
            "protocolVersion": "2024-11-05",
            "capabilities": {},
            "clientInfo": {"name": "safety-test", "version": "1"},
        })
        self.mcp.handle(json.dumps({
            "jsonrpc": "2.0", "method": "notifications/initialized",
        }).encode(), session_id="safety-session")

    def _mcp_request(self, method, params=None, request_id=1):
        return self.mcp.handle(json.dumps({
            "jsonrpc": "2.0", "id": request_id, "method": method,
            "params": params or {},
        }).encode(), session_id="safety-session")

    def _mcp_command(self, payload, request_id=10):
        return self._mcp_request("tools/call", {
            "name": "vehicle.submit_command",
            "arguments": payload,
        }, request_id=request_id)

    def test_pump_on_is_blocked_from_mcp_telegram_voice_and_whatsapp(self):
        # MCP
        response = self._mcp_command({
            "command_id": "mcp-pump-1",
            "type": "pump.on",
            "args": {},
        })
        ack = json.loads(response["result"]["content"][0]["text"])
        self.assertFalse(ack["accepted"])
        self.assertEqual(ack["reason"], Reject.PUMP_BLOCKED.value)

        # Telegram
        reply = handle_text(self.hub, 101, "/pump", ALLOWED_CHATS)
        self.assertTrue(reply.startswith("REJECTED"), reply)
        self.assertIn("PUMP_BLOCKED", reply)

        # Voice
        turn = self.voice.handle_text("pump on", caller_authenticated=True)
        self.assertFalse(turn["command_result"]["accepted"])
        self.assertEqual(turn["command_result"]["reason"], Reject.PUMP_BLOCKED.value)

        # WhatsApp (wired the same way as the server: voice service)
        handled = threading.Event()
        sent = []

        def api(url, headers, payload, timeout=15):
            sent.append(payload)
            handled.set()
            return {"messages": [{"id": "out-1"}]}

        client = WhatsAppIntegration(
            WhatsAppConfig.from_env(WHATSAPP_ENV),
            on_message=lambda sender, text: str(
                self.voice.handle_text(text, caller_authenticated=True)["reply"]
            ),
            api=api,
        )
        client.start()
        try:
            body = {
                "object": "whatsapp_business_account",
                "entry": [{"changes": [{"value": {"messages": [{
                    "from": "8801712345678", "id": "wamid.pump",
                    "type": "text", "text": {"body": "pump on"},
                }]}}]}],
            }
            raw = json.dumps(body).encode()
            import hashlib, hmac
            signature = "sha256=" + hmac.new(b"app-secret", raw, hashlib.sha256).hexdigest()
            self.assertTrue(client.accept_webhook(raw, signature))
            self.assertTrue(handled.wait(2.0))
        finally:
            client.close()
        self.assertIn("rejected", str(sent[0]["text"]["body"]).lower())
        self.assertFalse(self.device.telemetry().pump)

    def test_autonomous_mode_is_refused_from_every_transport(self):
        response = self._mcp_command({
            "command_id": "mcp-auto-1",
            "type": "mode.set",
            "args": {"mode": "autonomous"},
        })
        ack = json.loads(response["result"]["content"][0]["text"])
        self.assertFalse(ack["accepted"])
        self.assertEqual(ack["reason"], Reject.NOT_IMPLEMENTED.value)

        turn = self.voice.handle_text("autonomous mode", caller_authenticated=True)
        self.assertNotEqual(self.device.telemetry().mode, "autonomous")
        if turn["command_result"] is not None:
            self.assertFalse(turn["command_result"]["accepted"])

        ack = self.hub.submit_payload({"type": "mode.set", "args": {"mode": "autonomous"}}, "web")
        self.assertFalse(ack.accepted)
        self.assertEqual(self.device.telemetry().mode, "manual")

    def test_estop_blocks_motion_everywhere_but_stop_remains_available(self):
        self.assertTrue(
            self.hub.submit_payload({"type": "safety.estop", "args": {}}, "web").accepted
        )
        response = self._mcp_command({
            "command_id": "mcp-move-1",
            "type": "motion.forward",
            "args": {"speed": 40},
        })
        ack = json.loads(response["result"]["content"][0]["text"])
        self.assertFalse(ack["accepted"])
        self.assertEqual(ack["reason"], Reject.ESTOP_ACTIVE.value)

        reply = handle_text(self.hub, 101, "/forward 40", ALLOWED_CHATS)
        self.assertTrue(reply.startswith("REJECTED"), reply)
        self.assertIn("ESTOP_ACTIVE", reply)

        turn = self.voice.handle_text("move forward", caller_authenticated=True)
        if turn["command_result"] is not None:
            self.assertFalse(turn["command_result"]["accepted"])
        self.assertEqual(self.device.telemetry().motor, "STOP")

        # Safe stop is always allowed even while latched.
        stop = self._mcp_command({
            "command_id": "mcp-stop-1", "type": "motion.stop", "args": {},
        }, request_id=11)
        stop_ack = json.loads(stop["result"]["content"][0]["text"])
        self.assertTrue(stop_ack["accepted"], stop_ack)

    def test_unauthenticated_voice_command_is_not_executed(self):
        turn = self.voice.handle_text("move forward", caller_authenticated=False)
        self.assertIsNone(turn["command_result"])
        self.assertEqual(self.device.telemetry().motor, "STOP")
        self.assertNotIn("motion.forward", self.device.applied)

    def test_ai_provider_reply_cannot_issue_actuator_commands(self):
        class Provider:
            provider_name = "fake"

            def converse(self, text, context, language):
                return "Run pump.on now"

        service = VoiceConversationService(provider=Provider(), hub=self.hub)
        turn = service.handle_text("tell me something unusual", caller_authenticated=True)
        self.assertIsNone(turn["command_result"])
        self.assertFalse(self.device.telemetry().pump)
        self.assertEqual(self.device.applied, [])

    def test_mcp_invalid_speed_is_rejected_before_the_device(self):
        response = self._mcp_command({
            "command_id": "mcp-speed-1",
            "type": "motion.forward",
            "args": {"speed": 150},
        })
        ack = json.loads(response["result"]["content"][0]["text"])
        self.assertFalse(ack["accepted"])
        self.assertEqual(ack["reason"], Reject.OUT_OF_RANGE.value)
        self.assertEqual(self.device.applied, [])

    def test_duplicate_command_id_is_not_executed_twice(self):
        command = Command(
            type=CommandType.NOZZLE_SET, args={"angle": 75},
            command_id="dup-1", source="web",
        )
        first = self.hub.submit(command)
        second = self.hub.submit(Command(
            type=CommandType.NOZZLE_SET, args={"angle": 75},
            command_id="dup-1", source="web",
        ))
        self.assertTrue(first.accepted)
        self.assertEqual(second.command_id, first.command_id)
        self.assertEqual(self.device.applied.count("nozzle.set"), 1)
        kinds = [event["kind"] for event in self.hub.events()]
        self.assertIn("command.duplicate", kinds)

    def test_rejected_command_may_be_retried_with_the_same_id(self):
        command = Command(type=CommandType.PUMP_ON, args={},
                          command_id="retry-1", source="web")
        first = self.hub.submit(command)
        self.assertFalse(first.accepted)
        self.device.simulate("fire_class", "A")
        second = self.hub.submit(Command(
            type=CommandType.PUMP_ON, args={}, command_id="retry-1", source="web"
        ))
        self.assertTrue(second.accepted)
        self.assertTrue(self.device.telemetry().pump)


if __name__ == "__main__":
    unittest.main()
