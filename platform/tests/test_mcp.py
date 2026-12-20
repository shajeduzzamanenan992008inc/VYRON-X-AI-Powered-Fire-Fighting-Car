import json
import unittest

from vyron.device import SimulatedDevice
from vyron.hub import Hub
from vyron.mcp import McpService
from vyron.protocol import CommandType
from vyron.voice import VoiceConversationService


def request(service, method, params=None, request_id=1, session_id="test-session"):
    return service.handle(json.dumps({
        "jsonrpc": "2.0",
        "id": request_id,
        "method": method,
        "params": params or {},
    }).encode(), session_id=session_id)


class McpServiceTest(unittest.TestCase):
    def setUp(self):
        self.device = SimulatedDevice()
        self.device.connect()
        self.hub = Hub(self.device)
        self.service = McpService(
            self.hub, voice_service=VoiceConversationService(hub=self.hub)
        )
        request(self.service, "initialize", {
            "protocolVersion": "2024-11-05",
            "capabilities": {},
            "clientInfo": {"name": "test-client", "version": "1"},
        }, request_id=100)
        self.service.handle(json.dumps({
            "jsonrpc": "2.0",
            "method": "notifications/initialized",
        }).encode())

    def call_tool(self, name, arguments=None, request_id=1):
        return request(self.service, "tools/call", {
            "name": name,
            "arguments": arguments or {},
        }, request_id=request_id)["result"]

    def test_initialize_and_tool_discovery_use_xiaozhi_compatible_mcp(self):
        initialized = request(self.service, "initialize", {
            "protocolVersion": "2024-11-05",
            "capabilities": {},
            "clientInfo": {"name": "test-client", "version": "1"},
        }, request_id=101)
        self.assertEqual(
            initialized["result"]["protocolVersion"], "2024-11-05"
        )
        not_ready = request(self.service, "tools/list", request_id=102)
        self.assertEqual(not_ready["error"]["code"], -32002)
        self.service.handle(json.dumps({
            "jsonrpc": "2.0",
            "method": "notifications/initialized",
        }).encode())
        tools = request(self.service, "tools/list", request_id=103)["result"]["tools"]
        self.assertEqual(
            {tool["name"] for tool in tools},
            {
                "vehicle.get_status",
                "vehicle.submit_command",
                "vehicle.voice_query",
                "vehicle.camera_status",
            },
        )
        command = next(tool for tool in tools if tool["name"] == "vehicle.submit_command")
        self.assertEqual(command["inputSchema"]["type"], "object")
        self.assertIn("oneOf", command["inputSchema"])
        self.assertIn("outputSchema", command)
        self.assertEqual(command["_meta"]["vyron-x/safety"], "Hub/SafetyGate-required")

    def test_tool_output_includes_schema_validated_structured_content(self):
        result = self.call_tool("vehicle.get_status")
        structured = result["structuredContent"]
        self.assertEqual(
            json.loads(result["content"][0]["text"]),
            structured,
        )
        self.assertEqual(structured["device_link"], "simulated")

    def test_command_tool_uses_hub_safety_gate(self):
        result = self.call_tool("vehicle.submit_command", {
            "type": "pump.on",
            "command_id": "pump-request-1",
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
                "command_id": "forward-request-1",
                "args": {"speed": 30, "bypass_safety": True},
            },
        }, request_id=2)["result"]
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

    def test_control_command_replay_is_rejected(self):
        first = self.call_tool("vehicle.submit_command", {
            "type": "pump.on",
            "command_id": "replay-test-1",
        }, request_id=10)
        second = self.call_tool("vehicle.submit_command", {
            "type": "pump.on",
            "command_id": "replay-test-1",
        }, request_id=11)
        self.assertTrue(first["isError"])
        self.assertTrue(second["isError"])
        result = json.loads(second["content"][0]["text"])
        self.assertEqual(result["reason"], "REPLAYED_COMMAND")
        self.assertFalse(self.device.telemetry().pump)

    def test_duplicate_json_rpc_request_id_is_rejected(self):
        first = request(self.service, "tools/list", request_id=20)
        replay = request(self.service, "tools/list", request_id=20)
        self.assertIn("result", first)
        self.assertEqual(replay["error"]["code"], -32600)
        self.assertIn("Duplicate", replay["error"]["message"])

    def test_emergency_stop_is_not_blocked_by_control_rate_limit(self):
        from vyron.mcp import CONTROL_CALLS_PER_WINDOW

        for i in range(CONTROL_CALLS_PER_WINDOW):
            self.service._allow_control("test-session", CommandType.MOTION_FORWARD)
        self.assertTrue(self.service._allow_control(
            "test-session", CommandType.ESTOP
        ))

    def test_invalid_notifications_and_duplicate_json_keys_are_rejected_safely(self):
        invalid = self.service.handle(b'{"method":"tools/call"}')
        self.assertEqual(invalid["error"]["code"], -32600)
        duplicate = self.service.handle(
            b'{"jsonrpc":"2.0","id":50,"method":"ping","method":"tools/call"}'
        )
        self.assertEqual(duplicate["error"]["code"], -32700)

    def test_voice_query_cannot_authenticate_control_commands(self):
        result = self.call_tool("vehicle.voice_query", {"text": "move forward"}, request_id=30)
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
        request(service, "initialize", {
            "protocolVersion": "2024-11-05",
            "capabilities": {},
            "clientInfo": {"name": "test-client", "version": "1"},
        }, request_id=70)
        service.handle(json.dumps({
            "jsonrpc": "2.0",
            "method": "notifications/initialized",
        }).encode())
        result = request(service, "tools/call", {
            "name": "vehicle.voice_query",
            "arguments": {"text": "a question with no matching intent"},
        }, request_id=71)["result"]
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
        request(service, "initialize", {
            "protocolVersion": "2024-11-05",
            "capabilities": {},
            "clientInfo": {"name": "test-client", "version": "1"},
        }, request_id=79)
        service.handle(json.dumps({
            "jsonrpc": "2.0",
            "method": "notifications/initialized",
        }).encode())
        result = request(service, "tools/call", {
            "name": "vehicle.camera_status",
        }, request_id=80)
        self.assertNotIn("error", result)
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
            request(self.service, "tools/execute", request_id=90)["error"]["code"], -32601
        )


if __name__ == "__main__":
    unittest.main()
