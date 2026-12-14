"""HTTP dashboard: static page, JSON state, Server-Sent Events, commands.

Standard library only. No WebSocket dependency is needed: telemetry is pushed
with SSE and commands are small POSTs.

Security: one bearer token from VYRON_DASHBOARD_TOKEN. The server refuses to
start with an empty token or a placeholder, exactly like the firmware
dashboard refuses placeholder credentials.
"""

from __future__ import annotations

import argparse
import hmac
import json
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .hub import Hub
from .protocol import ProtocolError, Reject

MAX_BODY = 8192
PLACEHOLDER_PREFIX = "CHANGE_ME"
STATIC_FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/index.html": ("index.html", "text/html; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
}


class ConfigError(RuntimeError):
    pass


def load_token(env=None) -> str:
    env = os.environ if env is None else env
    token = (env.get("VYRON_DASHBOARD_TOKEN") or "").strip()
    if not token:
        raise ConfigError("VYRON_DASHBOARD_TOKEN is not set")
    if token.startswith(PLACEHOLDER_PREFIX):
        raise ConfigError("VYRON_DASHBOARD_TOKEN is still a placeholder")
    return token


class DashboardServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address, hub: Hub, token: str, web_dir: Path, telephony=None):
        super().__init__(address, _make_handler(hub, token, web_dir, telephony))
        self.hub = hub
        self.telephony = telephony


def _make_handler(hub: Hub, token: str, web_dir: Path, telephony=None):
    token_bytes = token.encode()

    class Handler(BaseHTTPRequestHandler):
        server_version = "VYRON-X-AI/0.1"
        protocol_version = "HTTP/1.1"

        def log_message(self, *args):  # keep the console clean
            return

        # -- helpers --------------------------------------------------------

        def _authorised(self, params: dict) -> bool:
            header = self.headers.get("X-VYRON-Token", "")
            supplied = header or (params.get("token") or [""])[0]
            if not supplied:
                return False
            return hmac.compare_digest(supplied.encode(), token_bytes)

        def _json(self, code: int, payload: dict) -> None:
            body = json.dumps(payload).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _read_json(self) -> dict:
            length = int(self.headers.get("Content-Length") or 0)
            if length <= 0 or length > MAX_BODY:
                raise ProtocolError(Reject.MALFORMED, "body must be 1..%d bytes" % MAX_BODY)
            raw = self.rfile.read(length)
            try:
                data = json.loads(raw.decode())
            except (ValueError, UnicodeDecodeError):
                raise ProtocolError(Reject.MALFORMED, "body is not valid JSON")
            if not isinstance(data, dict):
                raise ProtocolError(Reject.MALFORMED, "body must be a JSON object")
            return data

        # -- routes ---------------------------------------------------------

        def do_GET(self):  # noqa: N802 - http.server API
            parsed = urlparse(self.path)
            params = parse_qs(parsed.query)
            path = parsed.path

            if path in STATIC_FILES:
                name, content_type = STATIC_FILES[path]
                self._send_static(web_dir / name, content_type)
                return

            if path == "/api/health":
                self._json(200, {"ok": True, "device_link": hub.device.name})
                return

            if path in ("/api/state", "/api/events", "/api/eventlog"):
                if not self._authorised(params):
                    self._json(401, {"error": "unauthorized"})
                    return
                if path == "/api/state":
                    self._json(200, hub.snapshot())
                elif path == "/api/eventlog":
                    since = int((params.get("since") or ["0"])[0] or 0)
                    self._json(200, {"events": hub.events(since), "last_seq": hub.seq})
                else:
                    self._stream_events(params)
                return

            if path == "/api/telephony":
                if not self._authorised(params):
                    self._json(401, {"error": "unauthorized"})
                    return
                if telephony is None:
                    self._json(503, {"error": "telephony not configured"})
                    return
                self._json(200, telephony.status())
                return

            self._json(404, {"error": "not found"})

        def do_POST(self):  # noqa: N802 - http.server API
            path = urlparse(self.path).path
            if not self._authorised({}):
                self._json(401, {"error": "unauthorized"})
                return
            try:
                payload = self._read_json()
            except ProtocolError as error:
                self._json(400, {"accepted": False, "reason": error.reason.value,
                                 "detail": error.detail})
                return

            if path == "/api/command":
                ack = hub.submit_payload(payload, payload.get("source") or "web")
                self._json(200, ack.to_dict())
                return

            if path == "/api/sim":
                if not hub.device.simulated:
                    self._json(409, {"error": "device link is not a simulation"})
                    return
                field = payload.get("field")
                try:
                    hub.device.simulate(str(field), payload.get("value"))
                except ProtocolError as error:
                    self._json(400, {"error": error.reason.value, "detail": error.detail})
                    return
                hub.tick()
                self._json(200, {"ok": True, "snapshot": hub.snapshot()})
                return

            if path == "/api/deadman":
                ack = hub.deadman_stop(str(payload.get("source") or "web"))
                self._json(200, ack.to_dict() if ack else {"accepted": False,
                                                           "reason": "NO_HELD_MOTION"})
                return

            if path == "/api/call":
                if telephony is None:
                    self._json(503, {"error": "telephony not configured"})
                    return
                number = str(payload.get("number") or "")
                reason = str(payload.get("reason") or "operator_request")
                from .telephony import CallSeverity
                sev_name = str(payload.get("severity") or "warning").lower()
                severity = CallSeverity.CRITICAL if sev_name == "critical" else \
                    (CallSeverity.INFO if sev_name == "info" else CallSeverity.WARNING)
                call = telephony.request_outgoing(number, reason, severity,
                                                 event_id=str(payload.get("event_id") or ""))
                if call is None:
                    self._json(200, {"accepted": False, "reason": "rejected", "detail": "call not placed"})
                    return
                self._json(200, {"accepted": True, "call_id": call.call_id, "number": call.number})
                return

            if path == "/api/call/answer":
                if telephony is None:
                    self._json(503, {"error": "telephony not configured"})
                    return
                ok = telephony.answer_incoming()
                self._json(200, {"accepted": ok})
                return

            if path == "/api/call/hangup":
                if telephony is None:
                    self._json(503, {"error": "telephony not configured"})
                    return
                telephony.hangup()
                self._json(200, {"accepted": True})
                return

            self._json(404, {"error": "not found"})

        # -- static and SSE --------------------------------------------------

        def _send_static(self, path: Path, content_type: str) -> None:
            try:
                body = path.read_bytes()
            except OSError:
                self._json(404, {"error": "not found"})
                return
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            self.wfile.write(body)

        def _stream_events(self, params: dict) -> None:
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            self.end_headers()
            revision = int((params.get("since") or ["0"])[0] or 0)
            try:
                while True:
                    revision, snapshot = hub.wait(revision, 1.0)
                    chunk = "data: %s\n\n" % json.dumps(snapshot)
                    self.wfile.write(chunk.encode())
                    self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError):
                return

    return Handler


def build_device(args):
    if args.serial:
        from .console_link import ConsoleDevice

        return ConsoleDevice(args.serial)
    from .device import SimulatedDevice

    return SimulatedDevice()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="VYRON-X AI dashboard")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--serial", default="", help="serial port for the real firmware")
    args = parser.parse_args(argv)

    try:
        token = load_token()
    except ConfigError as error:
        print("Refusing to start: %s" % error, file=sys.stderr)
        print("Set a real token, for example:", file=sys.stderr)
        print('  export VYRON_DASHBOARD_TOKEN="$(python3 -c '
              '\'import secrets;print(secrets.token_urlsafe(24))\')"', file=sys.stderr)
        return 2

    hub = Hub(build_device(args))
    hub.device.connect()

    from .telephony import TelephonyManager, TelephonyConfig
    from .caller_auth import CallerAuthenticator
    telephony = TelephonyManager(
        config=TelephonyConfig(),
        auth=CallerAuthenticator(),
        telemetry_provider=lambda: hub.telemetry(),
    )

    web_dir = Path(__file__).resolve().parent.parent / "web"
    server = DashboardServer((args.host, args.port), hub, token, web_dir, telephony=telephony)

    stop = threading.Event()

    def poll() -> None:
        while not stop.wait(0.25):
            hub.tick()
            try:
                telephony.update()
            except Exception:
                pass

    threading.Thread(target=poll, name="hub-poll", daemon=True).start()

    print("VYRON-X AI dashboard on http://%s:%d  (device link: %s)"
          % (args.host, args.port, hub.device.name))
    if hub.device.simulated:
        print("WARNING: device link is SIMULATION. No hardware is connected.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        hub.device.close()
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
