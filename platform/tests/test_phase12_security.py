"""Phase 12 security checks: rate limits, TLS, sessions, secret boundaries."""

import http.client
import json
import re
import shutil
import ssl
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path

from vyron import server as server_module
from vyron.device import SimulatedDevice
from vyron.hub import Hub
from vyron.server import (
    ConfigError,
    DashboardSessions,
    DashboardServer,
    SlidingWindowLimiter,
    build_tls_context,
)

TOKEN = "unit-test-token"
WEB_DIR = Path(__file__).resolve().parent.parent / "web"
ROOT = Path(__file__).resolve().parents[2]


def make_hub():
    device = SimulatedDevice()
    device.connect()
    return Hub(device), device


class ServerContext:
    """Start an isolated dashboard server for one test."""

    def __init__(self):
        self.hub, self.device = make_hub()
        self.server = DashboardServer(("127.0.0.1", 0), self.hub, TOKEN, WEB_DIR)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def login(self, token=TOKEN):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        connection.request(
            "POST", "/api/session", "{}",
            {
                "Content-Type": "application/json",
                "X-VYRON-Token": token,
                "Origin": "http://127.0.0.1:%d" % self.port,
            },
        )
        response = connection.getresponse()
        raw = response.read()
        cookie = response.getheader("Set-Cookie") or ""
        connection.close()
        return response.status, raw, cookie.split(";", 1)[0]

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.device.close()


class SlidingWindowLimiterTest(unittest.TestCase):
    def test_limit_and_window_reset(self):
        now = [100.0]
        limiter = SlidingWindowLimiter(2, 60, clock=lambda: now[0])
        self.assertFalse(limiter.is_limited("client"))
        limiter.record("client")
        limiter.record("client")
        self.assertTrue(limiter.is_limited("client"))
        self.assertFalse(limiter.is_limited("other"))
        now[0] += 61
        self.assertFalse(limiter.is_limited("client"))


class SessionLimitTest(unittest.TestCase):
    def test_oldest_sessions_are_evicted_when_cap_is_reached(self):
        original = server_module.MAX_ACTIVE_SESSIONS
        server_module.MAX_ACTIVE_SESSIONS = 2
        try:
            sessions = DashboardSessions()
            first, _ = sessions.create()
            second, _ = sessions.create()
            third, _ = sessions.create()
            self.assertIsNone(sessions.csrf_token(first))
            self.assertIsNotNone(sessions.csrf_token(second))
            self.assertIsNotNone(sessions.csrf_token(third))
        finally:
            server_module.MAX_ACTIVE_SESSIONS = original


class TlsConfigTest(unittest.TestCase):
    def test_tls_requires_both_files(self):
        with self.assertRaises(ConfigError):
            build_tls_context("", "")
        with self.assertRaises(ConfigError):
            build_tls_context("missing.pem", "missing.key")

    def test_https_server_sets_secure_cookie_and_hsts(self):
        openssl = shutil.which("openssl")
        if not openssl:
            self.skipTest("openssl is not available")
        hub, device = make_hub()
        server = None
        with tempfile.TemporaryDirectory() as tmp:
            cert = Path(tmp) / "cert.pem"
            key = Path(tmp) / "key.pem"
            subprocess.run(
                [openssl, "req", "-x509", "-newkey", "rsa:2048", "-nodes",
                 "-keyout", str(key), "-out", str(cert), "-days", "1",
                 "-subj", "/CN=127.0.0.1"],
                check=True, capture_output=True, timeout=60,
            )
            context = build_tls_context(str(cert), str(key))
            try:
                server = DashboardServer(("127.0.0.1", 0), hub, TOKEN, WEB_DIR)
                port = server.server_address[1]
                server.socket = context.wrap_socket(server.socket, server_side=True)
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                client_ssl = ssl._create_unverified_context()
                connection = http.client.HTTPSConnection(
                    "127.0.0.1", port, timeout=5, context=client_ssl
                )
                connection.request(
                    "POST", "/api/session", "{}",
                    {
                        "Content-Type": "application/json",
                        "X-VYRON-Token": TOKEN,
                        "Origin": "https://127.0.0.1:%d" % port,
                    },
                )
                response = connection.getresponse()
                response.read()
                cookie = response.getheader("Set-Cookie") or ""
                hsts = response.getheader("Strict-Transport-Security") or ""
                connection.close()
                self.assertEqual(response.status, 200)
                self.assertIn("Secure", cookie)
                self.assertIn("HttpOnly", cookie)
                self.assertIn("max-age=31536000", hsts)

                connection = http.client.HTTPSConnection(
                    "127.0.0.1", port, timeout=5, context=client_ssl
                )
                connection.request(
                    "POST", "/api/session", "{}",
                    {
                        "Content-Type": "application/json",
                        "X-VYRON-Token": "wrong-token",
                        "Origin": "https://127.0.0.1:%d" % port,
                    },
                )
                response = connection.getresponse()
                response.read()
                connection.close()
                self.assertEqual(response.status, 401)
            finally:
                if server is not None:
                    server.shutdown()
                    server.server_close()
                device.close()


class HttpRateLimitTest(unittest.TestCase):
    def test_failed_logins_are_rate_limited(self):
        context = ServerContext()
        try:
            for _ in range(10):
                status, _raw, _cookie = context.login("wrong-token")
                self.assertEqual(status, 401)
            status, raw, _cookie = context.login("wrong-token")
            self.assertEqual(status, 429)
            self.assertIn(b"too many failed login attempts", raw)
            status, _raw, _cookie = context.login(TOKEN)
            self.assertEqual(status, 429)
        finally:
            context.close()

    def test_authenticated_post_requests_are_rate_limited(self):
        original = server_module.POST_RATE_LIMIT
        server_module.POST_RATE_LIMIT = 3
        context = ServerContext()
        try:
            status, raw, cookie = context.login()
            self.assertEqual(status, 200)
            csrf = json.loads(raw)["csrf_token"]
            headers = {
                "Content-Type": "application/json",
                "Cookie": cookie,
                "Origin": "http://127.0.0.1:%d" % context.port,
                "X-VYRON-CSRF": csrf,
            }
            statuses = []
            for _ in range(4):
                connection = http.client.HTTPConnection("127.0.0.1", context.port, timeout=5)
                connection.request("POST", "/api/deadman", "{}", headers)
                response = connection.getresponse()
                response.read()
                statuses.append(response.status)
                connection.close()
            self.assertEqual(statuses, [200, 200, 200, 429])
        finally:
            context.close()
            server_module.POST_RATE_LIMIT = original

    def test_vision_status_requires_session_and_is_advisory_only(self):
        context = ServerContext()
        try:
            connection = http.client.HTTPConnection("127.0.0.1", context.port, timeout=5)
            connection.request("GET", "/api/vision/status")
            response = connection.getresponse()
            response.read()
            connection.close()
            self.assertEqual(response.status, 401)

            status, raw, cookie = context.login()
            self.assertEqual(status, 200)
            connection = http.client.HTTPConnection("127.0.0.1", context.port, timeout=5)
            connection.request("GET", "/api/vision/status", headers={"Cookie": cookie})
            response = connection.getresponse()
            payload = json.loads(response.read())
            connection.close()
            self.assertEqual(response.status, 200)
            self.assertEqual(payload["authority"], "advisory_only")
            self.assertEqual(payload["actuator_action"], "none")
            self.assertFalse(payload["production_ready"])
            self.assertEqual(payload["model"]["status"], "NOT_CONFIGURED")
            self.assertFalse(payload["model"]["validated"])
        finally:
            context.close()


class SecretBoundaryTest(unittest.TestCase):
    def test_browser_assets_do_not_contain_secret_values(self):
        # Env var names and "sb_secret_..." placeholders are allowed; actual
        # credential-shaped values are not. JWT-shaped values are also checked.
        patterns = (
            r"sb_secret_[A-Za-z0-9_\-]{16,}",
            r"eyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}",
            r"sk-proj-[A-Za-z0-9]{10,}",
            r"BEGIN (RSA |EC )?PRIVATE KEY",
            r"EAA[A-Za-z0-9]{20,}",
        )
        for path in list(WEB_DIR.glob("*.js")) + list(WEB_DIR.glob("*.html")):
            text = path.read_text(encoding="utf-8")
            for pattern in patterns:
                self.assertIsNone(re.search(pattern, text), "%s matched %s" % (path.name, pattern))

    def test_firmware_does_not_embed_cloud_privileged_credentials(self):
        firmware = ROOT / "VYRON_X_Fire_Fighting_Car"
        for path in firmware.rglob("*"):
            if path.is_file() and path.suffix in (".cpp", ".h", ".cc", ".ino", ".md"):
                text = path.read_text(encoding="utf-8", errors="ignore")
                self.assertNotIn("SUPABASE_SECRET_KEY", text, str(path))
                self.assertNotIn("sb_secret_", text, str(path))
                self.assertNotIn("service_role", text, str(path))

    def test_env_file_is_git_ignored(self):
        ignored = (ROOT / ".gitignore").read_text(encoding="utf-8")
        self.assertTrue(re.search(r"(?m)^\.env$", ignored))

    def test_supabase_sql_enforces_rls_and_private_bucket(self):
        sql = (ROOT / "platform" / "docs" / "SUPABASE_ARCHIVE_SETUP.sql").read_text(
            encoding="utf-8"
        ).lower()
        self.assertIn("enable row level security", sql)
        self.assertIn("revoke all on table public.vyron_records from anon,authenticated", sql)
        self.assertRegex(sql, r"grant [^;]+ on table public\.vyron_records to service_role")
        self.assertNotRegex(sql, r"grant [^;]+ to anon")
        self.assertIn("values ('vyron-media', 'vyron-media', false", sql)


if __name__ == "__main__":
    unittest.main()
