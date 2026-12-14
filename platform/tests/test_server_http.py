"""HTTP-level tests against a real DashboardServer on an ephemeral port."""

import http.client
import json
import threading
import unittest
from pathlib import Path

from vyron.device import SimulatedDevice
from vyron.hub import Hub
from vyron.server import DashboardServer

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

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.device.close()

    def request(self, method, path, body=None, token=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        headers = {"Connection": "close"}
        if token is not None:
            headers["X-VYRON-Token"] = token
        if body is not None:
            headers["Content-Type"] = "application/json"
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

    def test_command_without_token_is_401(self):
        status, _ = self.request("POST", "/api/command", {"type": "motion.stop"})
        assert status == 401

    # -- static ------------------------------------------------------------

    def test_dashboard_page_is_served(self):
        status, raw = self.request("GET", "/")
        assert status == 200
        assert b"VYRON-X AI" in raw

    def test_path_traversal_is_not_served(self):
        status, _ = self.request("GET", "/../platform/vyron/server.py")
        assert status == 404

    # -- state and commands ------------------------------------------------

    def test_state_is_json_with_simulation_label(self):
        status, raw = self.request("GET", "/api/state?token=" + TOKEN)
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
            {"X-VYRON-Token": TOKEN, "Content-Type": "application/json", "Connection": "close"},
        )
        response = connection.getresponse()
        raw = response.read()
        connection.close()
        assert response.status == 400
        assert json.loads(raw)["reason"] == "MALFORMED"

    def test_event_log_is_json(self):
        self.command({"type": "motion.stop"})
        status, raw = self.request("GET", "/api/eventlog?token=" + TOKEN + "&since=0")
        assert status == 200
        data = json.loads(raw)
        assert data["last_seq"] >= 1
        assert isinstance(data["events"], list)

    def test_unknown_route_is_404(self):
        status, _ = self.request("GET", "/api/secret")
        assert status == 404


if __name__ == "__main__":
    unittest.main()
