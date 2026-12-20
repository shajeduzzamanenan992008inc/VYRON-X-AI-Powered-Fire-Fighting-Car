import json
import unittest

from vyron.device import SimulatedDevice
from vyron.hub import Hub
from vyron.mcp import McpService
from vyron.voice import VoiceConversationService


def request(service, method, params=None, request_id=1):
    return service.handle(json.dumps({
        "jsonrpc": "2.0",
        "id": request_id,
        "method": method,
        "params": params or {},
    }).encode())


class McpServiceTest(unittest.TestCase):
    def setUp(self):
        self.device = SimulatedDevice()
        self.device.connect()
        self.hub = Hub(self.device)
        self.service = McpService(
            self.hub, voice_service=VoiceConversationService(hub=self.hub)
        )

    def call_tool(self, name, arguments=None):
        return request(self.service, "tools/call", {
            "name": name,
            "arguments": arguments or {},
        })["result"]

    def test_initialize_and_tool_discovery_use_xiaozhi_compatible_mcp(self):
        initialized = request(self.service, "initialize", {
            "protocolVersion": "2024-11-05",
            "capabilities": {},
            "clientInfo": {"name": "test-client", "version": "1"},
        })
        self.assertEqual(
            initialized["result"]["protocolVersion"], "2024-11-05"
        )
        tools = request(self.service, "tools/list")["result"]["tools"]
        self.assertEqual(
            {tool["name"] for tool in tools},
            {
                "vehicle.get_status",
                "vehicle.submit_command",
                "vehicle.voice_query",
                "vehicle.camera_status",
            },
        )

    def test_command_tool_uses_hub_safety_gate(self):
        result = self.call_tool("vehicle.submit_command", {
            "type": "pump.on",
        })
        self.assertTrue(result["isError"])
        ack = json.loads(result["content"][0]["text"])
        self.assertFalse(ack["accepted"])
        self.assertEqual(ack["source"], "mcp")
        self.assertEqual(self.device.telemetry().pump, False)

    def test_command_tool_rejects_extra_arguments(self):
        result = request(self.service, "tools/call", {
            "name": "vehicle.submit_command",
            "arguments": {
                "type": "motion.forward",
                "args": {"speed": 30, "bypass_safety": True},
            },
        })["result"]
        self.assertTrue(result["isError"])
        ack = json.loads(result["content"][0]["text"])
        self.assertFalse(ack["accepted"])
        self.assertEqual(ack["reason"], "MALFORMED")
        self.assertEqual(self.device.telemetry().motor, "STOP")

    def test_notification_cannot_execute_command(self):
        result = self.service.handle(json.dumps({
            "jsonrpc": "2.0",
            "method": "tools/call",
            "params": {
                "name": "vehicle.submit_command",
                "arguments": {"type": "safety.estop"},
            },
        }).encode())
        self.assertIsNone(result)
        self.assertFalse(self.device.telemetry().estop)

    def test_voice_query_cannot_authenticate_control_commands(self):
        result = self.call_tool("vehicle.voice_query", {"text": "move forward"})
        reply = json.loads(result["content"][0]["text"])["reply"]
        self.assertIn("authenticate", reply.lower())
        self.assertEqual(self.device.telemetry().motor, "STOP")

    def test_voice_provider_failure_is_reported_as_tool_error(self):
        from vyron.cloud_ai import AIProviderError

        class FailingProvider:
            def converse(self, *_args):
                raise AIProviderError("all configured AI providers failed")

        service = McpService(
            self.hub,
            voice_service=VoiceConversationService(
                provider=FailingProvider(), hub=self.hub
            ),
        )
        result = request(service, "tools/call", {
            "name": "vehicle.voice_query",
            "arguments": {"text": "a question with no matching intent"},
        })["result"]
        self.assertTrue(result["isError"])
        self.assertIn(
            "all configured AI providers failed",
            result["content"][0]["text"],
        )

    def test_camera_status_does_not_expose_source_credentials(self):
        class Camera:
            def status(self):
                return {
                    "configured": True,
                    "preview_running": False,
                    "source_url": "rtsp://operator:secret@example.invalid/live",
                }

        service = McpService(self.hub, camera=Camera())
        result = request(service, "tools/call", {
            "name": "vehicle.camera_status",
        })
        text = result["result"]["content"][0]["text"]
        self.assertIn('"configured":true', text)
        self.assertNotIn("secret", text)
        self.assertNotIn("source_url", text)

    def test_invalid_json_and_unknown_method_return_json_rpc_errors(self):
        self.assertEqual(
            self.service.handle(b"{bad")["error"]["code"], -32700
        )
        self.assertEqual(
            self.service.handle(b'{"method":"tools/call"}')["error"]["code"],
            -32600,
        )
        self.assertEqual(
            request(self.service, "tools/execute")["error"]["code"], -32601
        )


if __name__ == "__main__":
    unittest.main()
