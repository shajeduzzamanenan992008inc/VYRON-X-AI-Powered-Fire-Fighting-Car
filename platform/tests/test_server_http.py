"""HTTP-level tests against a real DashboardServer on an ephemeral port."""

import http.client
import json
import threading
import unittest
from pathlib import Path

from vyron.device import SimulatedDevice
from vyron.hub import Hub
from vyron.server import (
    DashboardServer,
    DashboardSessions,
    EVENT_TICKET_TTL_SECONDS,
    SESSION_TTL_SECONDS,
)

TOKEN = "unit-test-token"
WEB_DIR = Path(__file__).resolve().parent.parent / "web"


class ServerHttpTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.device = SimulatedDevice()
        cls.device.connect()
        cls.hub = Hub(cls.device)
        cls.server = DashboardServer(("127.0.0.1", 0), cls.hub, TOKEN, WEB_DIR)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    def setUp(self):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        connection.request(
            "POST", "/api/session", "{}",
            {
                "Content-Type": "application/json",
                "X-VYRON-Token": TOKEN,
                "Origin": "http://127.0.0.1:%d" % self.port,
            },
        )
        response = connection.getresponse()
        raw = response.read()
        assert response.status == 200
        self.csrf = json.loads(raw)["csrf_token"]
        self.cookie = response.getheader("Set-Cookie").split(";", 1)[0]
        self.cookie_attributes = response.getheader("Set-Cookie")
        connection.close()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.device.close()

    def request(self, method, path, body=None, token=None, csrf=True,
                content_type="application/json"):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        headers = {"Connection": "close"}
        if token == TOKEN:
            headers["Cookie"] = self.cookie
            if method == "POST":
                headers["Origin"] = "http://127.0.0.1:%d" % self.port
                if csrf:
                    headers["X-VYRON-CSRF"] = self.csrf
        elif token is not None:
            headers["X-VYRON-Token"] = token
        if body is not None:
            headers["Content-Type"] = content_type
        connection.request(method, path, json.dumps(body) if body is not None else None, headers)
        response = connection.getresponse()
        raw = response.read()
        connection.close()
        return response.status, raw

    def command(self, payload, token=TOKEN):
        status, raw = self.request("POST", "/api/command", payload, token)
        return status, json.loads(raw)

    # -- auth --------------------------------------------------------------

    def test_state_without_token_is_401(self):
        status, _ = self.request("GET", "/api/state")
        assert status == 401

    def test_state_with_wrong_token_is_401(self):
        status, _ = self.request("GET", "/api/state?token=nope", token="nope")
        assert status == 401

    def test_long_lived_token_in_query_or_header_is_not_api_auth(self):
        status, _ = self.request("GET", "/api/state?token=" + TOKEN)
        assert status == 401
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        connection.request("GET", "/api/state", headers={"X-VYRON-Token": TOKEN})
        response = connection.getresponse()
        response.read()
        assert response.status == 401
        connection.close()

    def test_session_cookie_is_http_only_and_same_site(self):
        assert "HttpOnly" in self.cookie_attributes
        assert "SameSite=Strict" in self.cookie_attributes
        assert "Max-Age=1800" in self.cookie_attributes

    def test_expired_session_invalidates_its_event_tickets(self):
        now = [100.0]
        sessions = DashboardSessions(clock=lambda: now[0])
        session_id, _ = sessions.create()
        ticket = sessions.issue_event_ticket(session_id)
        now[0] += SESSION_TTL_SECONDS + 1
        assert sessions.csrf_token(session_id) is None
        assert sessions.consume_event_ticket(ticket) is None

    def test_expired_event_ticket_cannot_be_consumed(self):
        now = [100.0]
        sessions = DashboardSessions(clock=lambda: now[0])
        session_id, _ = sessions.create()
        ticket = sessions.issue_event_ticket(session_id)
        now[0] += EVENT_TICKET_TTL_SECONDS + 1
        assert sessions.csrf_token(session_id) is not None
        assert sessions.consume_event_ticket(ticket) is None

    def test_login_rotates_existing_session(self):
        sessions = DashboardSessions()
        old_id, _ = sessions.create()
        new_id, _ = sessions.create(old_id)
        assert new_id != old_id
        assert sessions.csrf_token(old_id) is None
        assert sessions.csrf_token(new_id) is not None

    def test_logout_revokes_the_current_session(self):
        status, _ = self.request(
            "POST", "/api/session/logout", {}, TOKEN
        )
        assert status == 200
        status, _ = self.request("GET", "/api/state", token=TOKEN)
        assert status == 401

    def test_json_body_size_is_bounded(self):
        status, _ = self.request("POST", "/api/command", "x" * 8192, TOKEN)
        assert status == 400

    def test_mutation_requires_csrf_and_same_origin(self):
        status, _ = self.request(
            "POST", "/api/command", {"type": "safety.estop"}, TOKEN, csrf=False
        )
        assert status == 403
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        connection.request(
            "POST", "/api/command", json.dumps({"type": "safety.estop"}),
            {
                "Cookie": self.cookie, "X-VYRON-CSRF": self.csrf,
                "Origin": "https://attacker.example", "Content-Type": "application/json",
                "Connection": "close",
            },
        )
        response = connection.getresponse()
        response.read()
        assert response.status == 403
        connection.close()

    def test_event_ticket_is_single_use(self):
        status, payload = self.request(
            "POST", "/api/events/ticket", {}, TOKEN
        )
        assert status == 200
        ticket = json.loads(payload)["ticket"]

        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        connection.request("GET", "/api/events?ticket=" + ticket)
        response = connection.getresponse()
        assert response.status == 200
        response.read(1)
        connection.close()

        status, _ = self.request("GET", "/api/events?ticket=" + ticket)
        assert status == 401

    def test_json_content_type_is_required(self):
        status, raw = self.request(
            "POST", "/api/command", {"type": "motion.stop"}, TOKEN,
            content_type="text/plain",
        )
        assert status == 400
        assert "content type" in json.loads(raw)["detail"]
        status, _ = self.request(
            "POST", "/api/session/logout", {}, TOKEN, content_type="text/plain"
        )
        assert status == 400

    def test_unsupported_method_returns_405(self):
        status, _ = self.request("PUT", "/api/state")
        assert status == 405
        status, _ = self.request("POST", "/api/state", {})
        assert status == 405
        status, _ = self.request("GET", "/api/events/ticket")
        assert status == 405

    def test_command_without_token_is_401(self):
        status, _ = self.request("POST", "/api/command", {"type": "motion.stop"})
        assert status == 401

    def test_mcp_endpoint_requires_session_and_csrf(self):
        body = {"jsonrpc": "2.0", "id": 1, "method": "initialize"}
        status, _ = self.request("POST", "/api/mcp", body)
        assert status == 401
        status, _ = self.request("POST", "/api/mcp", body, TOKEN, csrf=False)
        assert status == 403

    def test_mcp_endpoint_discovers_tools_after_authenticated_initialize(self):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        connection.request("GET", "/api/mcp", headers={
            "Cookie": self.cookie,
            "Origin": "http://127.0.0.1:%d" % self.port,
            "Accept": "text/event-stream",
        })
        stream = connection.getresponse()
        assert stream.status == 200
        assert stream.readline() == b"event: endpoint\n"
        assert stream.readline() == b"data: /api/mcp\n"
        assert stream.readline() == b"\n"

        def post_message(body):
            status, _ = self.request("POST", "/api/mcp", body, TOKEN)
            assert status == 202
            assert stream.readline() == b"event: message\n"
            message = json.loads(stream.readline()[6:])
            assert stream.readline() == b"\n"
            return message

        initialized = post_message({
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "http-test", "version": "1"},
            },
        })
        assert initialized["result"]["protocolVersion"] == "2024-11-05"

        status, raw = self.request("POST", "/api/mcp", {
            "jsonrpc": "2.0",
            "method": "notifications/initialized",
        }, TOKEN)
        assert status == 202

        tools_message = post_message({
            "jsonrpc": "2.0", "id": 2, "method": "tools/list",
        })
        tools = tools_message["result"]["tools"]
        assert "vehicle.submit_command" in {tool["name"] for tool in tools}
        assert all("outputSchema" in tool for tool in tools)
        connection.close()

    def test_mcp_sse_transport_is_authenticated_and_advertises_post_endpoint(self):
        status, _ = self.request("GET", "/api/mcp")
        assert status == 401

        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        connection.request("GET", "/api/mcp", headers={
            "Cookie": self.cookie,
            "Origin": "http://127.0.0.1:%d" % self.port,
            "Accept": "text/event-stream",
            "Connection": "close",
        })
        response = connection.getresponse()
        assert response.status == 200
        lines = []
        while True:
            line = response.fp.readline()
            if not line or line in (b"\r\n", b"\n"):
                break
            lines.append(line)
        connection.close()
        assert b"event: endpoint" in b"".join(lines)
        assert b"data: /api/mcp" in b"".join(lines)

    def test_mcp_sse_transport_delivers_responses_on_event_stream(self):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        connection.request("GET", "/api/mcp", headers={
            "Cookie": self.cookie,
            "Origin": "http://127.0.0.1:%d" % self.port,
            "Accept": "text/event-stream",
        })
        response = connection.getresponse()
        assert response.status == 200
        assert response.readline() == b"event: endpoint\n"
        assert response.readline() == b"data: /api/mcp\n"
        assert response.readline() == b"\n"

        status, _ = self.request("POST", "/api/mcp", {
            "jsonrpc": "2.0",
            "id": 101,
            "method": "initialize",
            "params": {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "http-test", "version": "1"},
            },
        }, TOKEN)
        assert status == 202
        assert response.readline() == b"event: message\n"
        initialize_message = json.loads(response.readline()[6:])
        assert initialize_message["id"] == 101
        assert initialize_message["result"]["protocolVersion"] == "2024-11-05"
        assert response.readline() == b"\n"

        status, _ = self.request("POST", "/api/mcp", {
            "jsonrpc": "2.0", "method": "notifications/initialized",
        }, TOKEN)
        assert status == 202
        status, _ = self.request("POST", "/api/mcp", {
            "jsonrpc": "2.0", "id": 102, "method": "tools/list",
        }, TOKEN)
        assert status == 202
        assert response.readline() == b"event: message\n"
        tools_message = json.loads(response.readline()[6:])
        assert tools_message["id"] == 102
        assert "vehicle.get_status" in {
            tool["name"] for tool in tools_message["result"]["tools"]
        }
        response.readline()
        connection.close()

    def test_voice_and_mcp_status_are_authenticated_and_report_real_capabilities(self):
        status, _ = self.request("GET", "/api/voice/status")
        assert status == 401
        status, raw = self.request("GET", "/api/voice/status", token=TOKEN)
        assert status == 200
        voice = json.loads(raw)
        assert voice["embedded_audio"]["microphone"] == "not_configured"
        assert voice["embedded_audio"]["speaker"] == "not_configured"
        assert voice["embedded_audio"]["codec"] == "not_identified"
        assert voice["embedded_audio"]["wake_word"] == "unavailable"
        assert voice["embedded_audio"]["physical_hardware_verified"] is False
        assert "OPENAI_API_KEY" not in raw.decode()

        status, _ = self.request("GET", "/api/mcp/status")
        assert status == 401
        status, raw = self.request("GET", "/api/mcp/status", token=TOKEN)
        assert status == 200
        mcp = json.loads(raw)
        assert mcp["protocol_version"] == "2024-11-05"
        assert "vehicle.submit_command" in mcp["tools"]

    # -- static ------------------------------------------------------------

    def test_dashboard_page_is_served(self):
        status, raw = self.request("GET", "/")
        assert status == 200
        assert b"VYRON-X AI" in raw
        assert b"settingsSaveBtn" in raw
        assert b"voiceRecordStart" in raw
        assert b"archiveMediaSync" in raw
        assert b"modeManual" in raw
        assert b"modeAssisted" in raw
        assert b"nozzleSetBtn" in raw
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        connection.request("GET", "/")
        response = connection.getresponse()
        response.read()
        assert response.getheader("X-Content-Type-Options") == "nosniff"
        assert response.getheader("X-Frame-Options") == "DENY"
        assert response.getheader("Referrer-Policy") == "no-referrer"
        assert "frame-ancestors 'none'" in response.getheader("Content-Security-Policy")
        connection.close()

    def test_path_traversal_is_not_served(self):
        status, _ = self.request("GET", "/../platform/vyron/server.py")
        assert status == 404

    # -- state and commands ------------------------------------------------

    def test_state_is_json_with_simulation_label(self):
        status, raw = self.request("GET", "/api/state", token=TOKEN)
        assert status == 200
        snapshot = json.loads(raw)
        assert snapshot["telemetry"]["simulated"] is True
        assert "SIMULATION" in snapshot["telemetry"]["firmware"]

    def test_accepted_motion_command(self):
        status, ack = self.command({"type": "motion.forward", "args": {"speed": 30}})
        assert status == 200
        assert ack["accepted"] is True, ack
        assert ack["state"] == "NAVIGATION"
        assert self.device.telemetry().motor == "FORWARD"

    def test_pump_is_rejected_until_fire_class_is_set(self):
        status, ack = self.command({"type": "pump.on"})
        assert status == 200
        assert ack["accepted"] is False
        assert ack["reason"] == "PUMP_BLOCKED"

        status, _ = self.request(
            "POST", "/api/sim", {"field": "fire_class", "value": "A"}, TOKEN
        )
        assert status == 200
        status, ack = self.command({"type": "pump.on"})
        assert ack["accepted"] is True, ack

        status, ack = self.command({"type": "pump.off"})
        assert ack["accepted"] is True

    def test_estop_flow_over_http(self):
        status, ack = self.command({"type": "safety.estop"})
        assert ack["accepted"] is True
        status, ack = self.command({"type": "motion.forward", "args": {"speed": 50}})
        assert ack["accepted"] is False
        assert ack["reason"] == "ESTOP_ACTIVE"

        status, _ = self.request(
            "POST", "/api/sim", {"field": "estop", "value": False}, TOKEN
        )
        status, ack = self.command({"type": "safety.reset"})
        assert ack["accepted"] is True, ack
        assert self.device.telemetry().estop is False

    def test_invalid_json_is_400(self):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        connection.request(
            "POST",
            "/api/command",
            "{not json",
            {
                "Cookie": self.cookie, "X-VYRON-CSRF": self.csrf,
                "Origin": "http://127.0.0.1:%d" % self.port,
                "Content-Type": "application/json", "Connection": "close",
            },
        )
        response = connection.getresponse()
        raw = response.read()
        connection.close()
        assert response.status == 400
        assert json.loads(raw)["reason"] == "MALFORMED"

    def test_event_log_is_json(self):
        self.command({"type": "motion.stop"})
        status, raw = self.request("GET", "/api/eventlog?since=0", token=TOKEN)
        assert status == 200
        data = json.loads(raw)
        assert data["last_seq"] >= 1
        assert isinstance(data["events"], list)

    def test_phone_call_is_unavailable_without_backend(self):
        status, raw = self.request("POST", "/api/call",
                                   {"number": "+8801712345678", "reason": "test"},
                                   TOKEN)
        assert status == 503
        assert json.loads(raw)["accepted"] is False

    def test_audio_transcription_requires_api_key_and_audio_mime(self):
        import os
        from unittest.mock import patch
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        with patch.dict(os.environ, {"OPENAI_API_KEY": ""}):
            connection.request(
                "POST", "/api/voice/transcribe", b"audio-data",
                {
                    "Cookie": self.cookie, "X-VYRON-CSRF": self.csrf,
                    "Origin": "http://127.0.0.1:%d" % self.port,
                    "Content-Type": "audio/webm", "Connection": "close",
                },
            )
            response = connection.getresponse()
            raw = response.read()
        connection.close()
        assert response.status == 503
        assert json.loads(raw)["accepted"] is False

    def test_audio_transcription_rejects_unsupported_mime(self):
        import os
        from unittest.mock import patch
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        with patch.dict(os.environ, {"OPENAI_API_KEY": "test-key"}):
            connection.request(
                "POST", "/api/voice/transcribe", b"audio-data",
                {
                    "Cookie": self.cookie, "X-VYRON-CSRF": self.csrf,
                    "Origin": "http://127.0.0.1:%d" % self.port,
                    "Content-Type": "application/octet-stream", "Connection": "close",
                },
            )
            response = connection.getresponse()
            raw = response.read()
        connection.close()
        assert response.status == 415
        assert json.loads(raw)["accepted"] is False

    def test_camera_ai_analysis_is_unavailable_without_camera(self):
        status, raw = self.request("POST", "/api/camera/analyze", {}, TOKEN)
        assert status == 503
        assert json.loads(raw)["accepted"] is False

    def test_camera_media_delete_requires_media_sync_service(self):
        status, raw = self.request(
            "POST", "/api/camera/recording/delete", {"name": "vyron_20261214_120000_1234abcd_000.mp4"}, TOKEN
        )
        assert status == 503
        assert json.loads(raw)["deleted"] is False

    def test_archive_status_includes_media_sync_disabled_state(self):
        status, raw = self.request("GET", "/api/archive/status", token=TOKEN)
        assert status == 200
        data = json.loads(raw)
        assert data["media_sync"]["configured"] is False
        assert data["media_sync"]["uploaded_files"] == 0

    def test_settings_status_requires_authentication_and_hides_secrets(self):
        status, _ = self.request("GET", "/api/settings")
        assert status == 401
        status, raw = self.request("GET", "/api/settings", token=TOKEN)
        assert status == 200
        data = json.loads(raw)
        assert data["secrets_are_hidden"] is True
        assert "OPENAI_API_KEY" not in data.get("values", {})

    def test_settings_save_is_unavailable_when_store_is_not_injected(self):
        status, raw = self.request("POST", "/api/settings", {"VYRON_AI_PROVIDER": "openai"}, TOKEN)
        assert status == 503
        assert json.loads(raw)["saved"] is False

    def test_text_voice_endpoint_is_unavailable_without_voice_service(self):
        status, raw = self.request("POST", "/api/voice/text", {"text": "battery status"}, TOKEN)
        assert status == 503
        assert json.loads(raw)["accepted"] is False

    def test_ai_status_reports_fallback_and_provider_error_is_explicit(self):
        from vyron.cloud_ai import AIProviderError
        from vyron.voice import VoiceConversationService

        class FailingProvider:
            provider_name = "gemini"
            fallback_provider_names = ("openai",)
            last_provider_name = "openai"

            def converse(self, *_args):
                raise AIProviderError("all configured AI providers failed")

        server = DashboardServer(
            ("127.0.0.1", 0), self.hub, TOKEN, WEB_DIR,
            voice_service=VoiceConversationService(
                provider=FailingProvider(), hub=self.hub
            ),
        )
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        port = server.server_address[1]
        try:
            connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            origin = "http://127.0.0.1:%d" % port
            connection.request(
                "POST", "/api/session", "{}",
                {
                    "Content-Type": "application/json",
                    "X-VYRON-Token": TOKEN,
                    "Origin": origin,
                    "Connection": "close",
                },
            )
            response = connection.getresponse()
            session = json.loads(response.read())
            cookie = response.getheader("Set-Cookie").split(";", 1)[0]
            connection.close()
            assert response.status == 200

            connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            connection.request("GET", "/api/ai/status", headers={"Cookie": cookie})
            response = connection.getresponse()
            status_data = json.loads(response.read())
            connection.close()
            assert response.status == 200
            assert status_data["fallback_providers"] == ["openai"]
            assert status_data["last_provider"] == "openai"

            connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            connection.request(
                "POST", "/api/voice/text", json.dumps({"text": "unknown question"}),
                {
                    "Cookie": cookie,
                    "X-VYRON-CSRF": session["csrf_token"],
                    "Origin": origin,
                    "Content-Type": "application/json",
                    "Connection": "close",
                },
            )
            response = connection.getresponse()
            error_data = json.loads(response.read())
            connection.close()
            assert response.status == 502
            assert error_data["accepted"] is False
            assert "all configured AI providers failed" in error_data["error"]
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)

    def test_call_pin_verification_is_unavailable_without_modem_backend(self):
        status, raw = self.request("POST", "/api/call/verify", {"pin": "1234"}, TOKEN)
        assert status == 503
        assert json.loads(raw)["accepted"] is False

    def test_unknown_route_is_404(self):
        status, _ = self.request("GET", "/api/secret")
        assert status == 404


if __name__ == "__main__":
    unittest.main()
