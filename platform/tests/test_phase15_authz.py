"""Phase 15 authorization, audit and session-invalidation tests."""

import http.client
import json
import tempfile
import threading
import unittest
from pathlib import Path

from vyron import authz
from vyron.archive import ArchiveStore
from vyron.device import SimulatedDevice
from vyron.hub import Hub
from vyron.server import DashboardSessions, DashboardServer

ROLE_TOKENS = {
    "admin": "admin-token-phase15",
    "operator": "operator-token-phase15",
    "observer": "observer-token-phase15",
    "emergency": "emergency-token-phase15",
}
WEB_DIR = Path(__file__).resolve().parent.parent / "web"


class ArchiveWrapper:
    def __init__(self, path):
        self.store = ArchiveStore(path)

    def close(self):
        self.store.close()


class AuthzUnitTest(unittest.TestCase):
    def test_role_mapping(self):
        self.assertTrue(authz.can("admin", "settings.write"))
        self.assertFalse(authz.can("operator", "settings.write"))
        self.assertFalse(authz.can("observer", "command.safe"))
        self.assertTrue(authz.can("emergency", "command.safe"))
        self.assertFalse(authz.command_allowed("emergency", authz.CommandType.MOTION_FORWARD))
        self.assertTrue(authz.command_allowed("emergency", authz.CommandType.ESTOP))
        self.assertFalse(authz.command_allowed("observer", authz.CommandType.ESTOP))
        self.assertTrue(authz.command_allowed("operator", authz.CommandType.PUMP_ON))

    def test_load_role_tokens_rejects_duplicates_and_placeholders(self):
        tokens = authz.load_role_tokens("admin-token", {
            "VYRON_OPERATOR_TOKEN": "operator-token",
            "VYRON_OBSERVER_TOKEN": "observer-token",
        })
        self.assertEqual(tokens["operator"], "operator-token")
        with self.assertRaises(authz.AuthConfigError):
            authz.load_role_tokens("admin-token", {
                "VYRON_OPERATOR_TOKEN": "admin-token",
            })
        with self.assertRaises(authz.AuthConfigError):
            authz.load_role_tokens("admin-token", {
                "VYRON_OBSERVER_TOKEN": "CHANGE_ME_NOW",
            })
        with self.assertRaises(authz.AuthConfigError):
            authz.load_role_tokens("admin-token", {
                "VYRON_EMERGENCY_TOKEN": "short",
            })

    def test_session_roles_and_revoke_all(self):
        sessions = DashboardSessions()
        sid, _ = sessions.create(role="observer")
        self.assertEqual(sessions.role(sid), "observer")
        self.assertEqual(sessions.revoke_all(), 1)
        self.assertIsNone(sessions.csrf_token(sid))
        self.assertIsNone(sessions.role(sid))


class AuthzServerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.archive = ArchiveWrapper(Path(self.tmp.name) / "archive.sqlite3")
        device = SimulatedDevice()
        device.connect()
        self.device = device
        self.hub = Hub(device)
        self.server = DashboardServer(
            ("127.0.0.1", 0), self.hub, ROLE_TOKENS["admin"], WEB_DIR,
            archive=self.archive, role_tokens=ROLE_TOKENS,
        )
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.device.close()
        self.archive.close()
        self.tmp.cleanup()

    def login(self, token, origin=True):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        headers = {"Content-Type": "application/json", "X-VYRON-Token": token}
        if origin:
            headers["Origin"] = "http://127.0.0.1:%d" % self.port
        connection.request("POST", "/api/session", "{}", headers)
        response = connection.getresponse()
        raw = response.read()
        cookie = (response.getheader("Set-Cookie") or "").split(";", 1)[0]
        connection.close()
        return response.status, raw, cookie

    def request(self, method, path, body=None, session=None, csrf=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        headers = {"Origin": "http://127.0.0.1:%d" % self.port}
        if session:
            headers["Cookie"] = session
        if csrf:
            headers["X-VYRON-CSRF"] = csrf
        data = None
        if body is not None:
            data = json.dumps(body)
            headers["Content-Type"] = "application/json"
        connection.request(method, path, data, headers)
        response = connection.getresponse()
        raw = response.read()
        connection.close()
        try:
            parsed = json.loads(raw.decode())
        except Exception:
            parsed = raw
        return response.status, parsed

    def session(self, role):
        status, raw, cookie = self.login(ROLE_TOKENS[role])
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(raw.decode())["role"], role)
        status, data = self.request("GET", "/api/session", session=cookie)
        self.assertEqual(status, 200)
        return cookie, data["csrf_token"], data

    def test_login_roles_and_bad_token(self):
        for role in ROLE_TOKENS:
            cookie, _, data = self.session(role)
            self.assertEqual(data["role"], role)
            self.assertIn("permissions", data)
        status, raw, _ = self.login("wrong-token")
        self.assertEqual(status, 401)
        self.assertNotIn(b"admin-token-phase15", raw)

    def test_observer_is_read_only(self):
        cookie, csrf, _ = self.session("observer")
        self.assertEqual(self.request("GET", "/api/state", session=cookie)[0], 200)
        self.assertEqual(self.request("GET", "/api/settings", session=cookie)[0], 403)
        self.assertEqual(self.request("GET", "/api/archive/export", session=cookie)[0], 403)
        status, data = self.request(
            "POST", "/api/command", {"type": "motion.stop"},
            session=cookie, csrf=csrf,
        )
        self.assertEqual(status, 403)
        self.assertEqual(data["permission"], "command.general")
        self.assertEqual(self.request(
            "POST", "/api/archive/delete", {"confirm": True, "before_ms": 1},
            session=cookie, csrf=csrf,
        )[0], 403)

    def test_operator_can_command_but_not_settings(self):
        cookie, csrf, data = self.session("operator")
        self.assertNotIn("settings.write", data["permissions"])
        self.assertEqual(self.request("GET", "/api/settings", session=cookie)[0], 403)
        status, ack = self.request(
            "POST", "/api/command", {"type": "motion.stop"},
            session=cookie, csrf=csrf,
        )
        self.assertEqual(status, 200)
        self.assertTrue(ack["accepted"])

    def test_emergency_role_only_safe_commands(self):
        cookie, csrf, _ = self.session("emergency")
        status, ack = self.request(
            "POST", "/api/command", {"type": "safety.estop"},
            session=cookie, csrf=csrf,
        )
        self.assertEqual(status, 200)
        self.assertTrue(ack["accepted"])
        status, data = self.request(
            "POST", "/api/command", {"type": "motion.forward", "args": {"speed": 30}},
            session=cookie, csrf=csrf,
        )
        self.assertEqual(status, 403)
        self.assertEqual(data["role"], "emergency")

    def test_admin_only_routes(self):
        cookie, csrf, _ = self.session("admin")
        self.assertEqual(self.request("GET", "/api/security/status", session=cookie)[0], 200)
        self.assertEqual(self.request("GET", "/api/auth/events", session=cookie)[0], 200)
        status, _ = self.request(
            "POST", "/api/sim", {"field": "battery_v", "value": 12.4},
            session=cookie, csrf=csrf,
        )
        self.assertEqual(status, 200)

    def test_auth_events_are_persisted_and_hide_tokens(self):
        cookie, csrf, _ = self.session("observer")
        self.request("POST", "/api/command", {"type": "motion.stop"},
                     session=cookie, csrf=csrf)
        admin_cookie, _, _ = self.session("admin")
        status, data = self.request("GET", "/api/auth/events", session=admin_cookie)
        self.assertEqual(status, 200)
        events = [item["payload"] for item in data["records"]]
        kinds = {event["event"] for event in events}
        self.assertIn("auth.login_succeeded", kinds)
        self.assertIn("auth.permission_denied", kinds)
        serialized = json.dumps(data)
        self.assertNotIn(ROLE_TOKENS["observer"], serialized)
        self.assertNotIn("csrf", serialized.lower())

    def test_secret_change_revokes_sessions(self):
        from vyron.settings import SettingsStore
        env_path = Path(self.tmp.name) / ".env"
        store = SettingsStore(env_path)
        self.server.settings = store
        # Rebuild handler is not possible; use a separate server for settings.
        self.server.shutdown()
        self.server.server_close()
        self.device.close()
        device = SimulatedDevice()
        device.connect()
        self.device = device
        self.hub = Hub(device)
        self.server = DashboardServer(
            ("127.0.0.1", 0), self.hub, ROLE_TOKENS["admin"], WEB_DIR,
            archive=self.archive, settings=store, role_tokens=ROLE_TOKENS,
        )
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        cookie, csrf, _ = self.session("admin")
        status, data = self.request(
            "POST", "/api/settings", {"OPENAI_API_KEY": "sk-test-phase15-credential"},
            session=cookie, csrf=csrf,
        )
        self.assertEqual(status, 200)
        self.assertTrue(data["secrets_changed"])
        self.assertTrue(data["session_invalidated"])
        self.assertEqual(self.request("GET", "/api/session", session=cookie)[0], 401)
        events = [item["payload"]["event"] for item in
                  self.archive.store.list_records("auth.event")["records"]]
        self.assertIn("auth.sessions_revoked", events)


if __name__ == "__main__":
    unittest.main()
