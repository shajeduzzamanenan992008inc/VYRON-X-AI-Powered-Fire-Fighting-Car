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
                "vehicle.get_health",
                "sensors.get_all",
                "sensors.get_flame_status",
                "sensors.get_distance",
                "sensors.get_battery_status",
                "vehicle.submit_command",
                "vehicle.voice_query",
            },
        )
        command = next(tool for tool in tools if tool["name"] == "vehicle.submit_command")
        self.assertEqual(command["inputSchema"]["type"], "object")
        self.assertIn("oneOf", command["inputSchema"])
        self.assertIn("outputSchema", command)
        self.assertEqual(command["_meta"]["vyron-x/safety"], "Hub/SafetyGate-required")

    def test_optional_tools_only_register_when_the_service_exists(self):
        names = set(self.service.status()["tools"])
        self.assertIn("vehicle.voice_query", names)
        self.assertNotIn("vehicle.camera_status", names)

        class Camera:
            def status(self):
                return {"configured": False}

        camera_service = McpService(self.hub, camera=Camera())
        camera_names = set(camera_service.status()["tools"])
        self.assertNotIn("vehicle.voice_query", camera_names)
        self.assertIn("vehicle.camera_status", camera_names)

    def test_tool_output_includes_schema_validated_structured_content(self):
        result = self.call_tool("vehicle.get_status")
        structured = result["structuredContent"]
        self.assertEqual(
            json.loads(result["content"][0]["text"]),
            structured,
        )
        self.assertEqual(structured["device_link"], "simulated")

    def test_sensor_tools_report_live_values_and_validity(self):
        self.device.simulate("flame", [True, False, True])
        self.device.simulate("gas", True)
        self.device.simulate("battery_v", 11.7)
        self.device.simulate("distance_cm", 37)
        self.device.simulate("distance_valid", True)

        health = self.call_tool("vehicle.get_health", request_id=121)["structuredContent"]
        self.assertTrue(health["connected"])
        self.assertEqual(health["state"], self.device.telemetry().state)

        sensors = self.call_tool("sensors.get_all", request_id=122)["structuredContent"]
        self.assertEqual(sensors["flame"], [True, False, True])
        self.assertTrue(sensors["gas"])
        self.assertTrue(sensors["battery_valid"])
        self.assertEqual(sensors["battery_v"], 11.7)
        self.assertTrue(sensors["distance_valid"])
        self.assertEqual(sensors["distance_cm"], 37)
        self.assertTrue(sensors["connected"])
        self.assertTrue(sensors["simulated"])

        flame = self.call_tool("sensors.get_flame_status", request_id=123)["structuredContent"]
        self.assertTrue(flame["detected"])
        self.assertFalse(flame["fault_suspected"])
        distance = self.call_tool("sensors.get_distance", request_id=124)["structuredContent"]
        self.assertEqual(
            distance, {"distance_cm": 37, "valid": True, "connected": True}
        )
        battery = self.call_tool("sensors.get_battery_status", request_id=125)["structuredContent"]
        self.assertEqual(battery["battery_v"], 11.7)
        self.assertTrue(battery["valid"])
        self.assertTrue(battery["connected"])

    def test_sensor_tools_reject_arguments(self):
        result = request(self.service, "tools/call", {
            "name": "sensors.get_distance",
            "arguments": {"units": "feet"},
        }, request_id=4)
        self.assertEqual(result["error"]["code"], -32602)
        activity = self.service.recent_activity()[-1]
        self.assertEqual(activity["outcome"], "rejected")
        self.assertEqual(activity["tool"], "sensors.get_distance")

    def test_read_tool_calls_are_rate_limited_and_audited(self):
        from unittest.mock import patch
        from vyron import mcp as mcp_module

        with patch.object(mcp_module, "READ_CALLS_PER_WINDOW", 1):
            first = request(self.service, "tools/call", {
                "name": "vehicle.get_status",
            }, request_id=141)
            limited = request(self.service, "tools/call", {
                "name": "vehicle.get_status",
            }, request_id=142)
        self.assertIn("result", first)
        self.assertEqual(limited["error"]["code"], -32005)
        activity = self.service.recent_activity()[-1]
        self.assertEqual(activity["outcome"], "rejected")
        self.assertEqual(activity["detail"], "Tool rate limit exceeded")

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

    def test_safe_control_call_returns_a_structured_hub_ack(self):
        result = self.call_tool("vehicle.submit_command", {
            "type": "motion.stop",
            "command_id": "mcp-safe-stop-1",
        }, request_id=131)
        self.assertFalse(result["isError"])
        ack = result["structuredContent"]
        self.assertTrue(ack["accepted"])
        self.assertEqual(ack["source"], "mcp")
        self.assertEqual(ack["command_id"], "mcp-safe-stop-1")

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
