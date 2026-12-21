"""HTTP dashboard: static page, JSON state, Server-Sent Events, commands.

Standard library only. No WebSocket dependency is needed: telemetry is pushed
with SSE and commands are small POSTs.

Security: VYRON_DASHBOARD_TOKEN is used only to bootstrap short-lived browser
sessions. It is not accepted as a URL or per-request API credential. The server
refuses to start with an empty token or a placeholder, exactly like the
firmware dashboard refuses placeholder credentials.
"""

from __future__ import annotations

import argparse
import http.cookies
import hmac
import json
import os
import queue
import re
import secrets
import ssl
import sys
import threading
import time
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse, urlsplit

from .authz import (
    AuthConfigError, allowed_commands, can, command_allowed, load_role_tokens,
    match_role, role_permissions, valid_role,
)
from .config import load_dotenv
from .hub import Hub
from .mcp import McpService
from .protocol import CommandType, ProtocolError, Reject

MAX_BODY = 8192
SESSION_TTL_SECONDS = 30 * 60
EVENT_TICKET_TTL_SECONDS = 15
MAX_ACTIVE_SESSIONS = 512
LOGIN_FAILURE_LIMIT = 10
LOGIN_FAILURE_WINDOW_SECONDS = 60
POST_RATE_LIMIT = 120
POST_RATE_WINDOW_SECONDS = 60
SESSION_COOKIE = "vyron_session"
PLACEHOLDER_PREFIX = "CHANGE_ME"
STATIC_FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/index.html": ("index.html", "text/html; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
}
ASSETS_DIR = Path(__file__).resolve().parents[2] / "assets"
ASSET_CONTENT_TYPES = {
    "png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg",
    "webp": "image/webp", "gif": "image/gif", "svg": "image/svg+xml",
    "ico": "image/x-icon",
}
VISION_CONFIRM_DECISIONS = {
    "fire_observed": "flame",
    "smoke_observed": "smoke",
    "false_alarm": None,
    "needs_inspection": None,
}
GET_ONLY_PATHS = {
    "/api/health", "/api/state", "/api/events", "/api/eventlog",
    "/api/telephony", "/api/archive/status", "/api/archive",
    "/api/archive/export", "/api/whatsapp/status", "/api/camera/status",
    "/api/camera/frame", "/api/camera/media", "/api/voice/status",
    "/api/mcp/status", "/api/vision/status", "/api/vision/history",
    "/api/telegram/status", "/api/ai/status", "/api/security/status",
    "/api/auth/events",
}
POST_ONLY_PATHS = {
    "/api/session/logout", "/api/events/ticket", "/api/voice/transcribe",
    "/api/camera/recording/delete", "/api/camera/analyze",
    "/api/camera/record/start", "/api/camera/record/stop",
    "/api/archive/delete", "/api/vision/confirm", "/api/command", "/api/sim",
    "/api/deadman", "/api/voice/text", "/api/call", "/api/call/answer",
    "/api/call/verify", "/api/call/hangup", "/api/telegram/photo",
    "/api/voice/confirm",
}


class ConfigError(RuntimeError):
    pass


class SlidingWindowLimiter:
    """Thread-safe per-key counter used for login and request rate limits."""

    def __init__(self, limit: int, window_seconds: float, clock=None):
        self.limit = max(1, int(limit))
        self.window_seconds = float(window_seconds)
        self._clock = clock or time.monotonic
        self._events: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def _prune(self, events: deque[float], now: float) -> None:
        cutoff = now - self.window_seconds
        while events and events[0] <= cutoff:
            events.popleft()

    def is_limited(self, key: str) -> bool:
        now = self._clock()
        with self._lock:
            events = self._events.setdefault(key, deque())
            self._prune(events, now)
            if not events:
                self._events.pop(key, None)
                return False
            return len(events) >= self.limit

    def record(self, key: str) -> None:
        now = self._clock()
        with self._lock:
            events = self._events.setdefault(key, deque())
            self._prune(events, now)
            events.append(now)
            if len(self._events) > 4096:
                # Drop the oldest tracked key to keep memory bounded.
                oldest = next(iter(self._events))
                if oldest != key:
                    self._events.pop(oldest, None)

    def reset(self, key: str) -> None:
        with self._lock:
            self._events.pop(key, None)


class DashboardSessions:
    """Short-lived in-memory browser sessions and one-use SSE tickets."""

    def __init__(self, clock=None):
        self._lock = threading.RLock()
        self._sessions: dict[str, tuple[str, float, str]] = {}
        self._tickets: dict[str, tuple[str, float]] = {}
        self._clock = clock or time.monotonic

    def _prune(self, now: float) -> None:
        self._sessions = {
            sid: value for sid, value in self._sessions.items() if value[1] > now
        }
        self._tickets = {
            ticket: value for ticket, value in self._tickets.items()
            if value[1] > now and value[0] in self._sessions
        }

    def create(self, previous_id: str | None = None,
               role: str = "admin") -> tuple[str, str]:
        if not valid_role(role):
            raise ValueError("unknown session role")
        now = self._clock()
        with self._lock:
            self._prune(now)
            if previous_id:
                self._sessions.pop(previous_id, None)
            while len(self._sessions) >= MAX_ACTIVE_SESSIONS:
                oldest = next(iter(self._sessions))
                self.revoke(oldest)
            session_id = secrets.token_urlsafe(32)
            csrf_token = secrets.token_urlsafe(32)
            self._sessions[session_id] = (
                csrf_token, now + SESSION_TTL_SECONDS, role
            )
            return session_id, csrf_token

    def role(self, session_id: str) -> str | None:
        now = self._clock()
        with self._lock:
            self._prune(now)
            value = self._sessions.get(session_id)
            return value[2] if value else None

    def count(self) -> int:
        with self._lock:
            self._prune(self._clock())
            return len(self._sessions)

    def revoke_all(self) -> int:
        """Revoke every browser session (credential rotation / admin action)."""
        with self._lock:
            count = len(self._sessions)
            self._sessions.clear()
            self._tickets.clear()
            return count

    def csrf_token(self, session_id: str) -> str | None:
        now = self._clock()
        with self._lock:
            self._prune(now)
            value = self._sessions.get(session_id)
            return value[0] if value else None

    def revoke(self, session_id: str) -> None:
        with self._lock:
            self._sessions.pop(session_id, None)
            for ticket, value in list(self._tickets.items()):
                if value[0] == session_id:
                    self._tickets.pop(ticket, None)

    def issue_event_ticket(self, session_id: str) -> str | None:
        now = self._clock()
        with self._lock:
            self._prune(now)
            if session_id not in self._sessions:
                return None
            ticket = secrets.token_urlsafe(24)
            self._tickets[ticket] = (
                session_id, now + EVENT_TICKET_TTL_SECONDS
            )
            return ticket

    def consume_event_ticket(self, ticket: str) -> str | None:
        now = self._clock()
        with self._lock:
            self._prune(now)
            value = self._tickets.pop(ticket, None)
            if not value or value[0] not in self._sessions:
                return None
            return value[0]


def _is_valid_emergency_number(number: str) -> bool:
    return re.fullmatch(r"\+[1-9][0-9]{7,14}", str(number or "").strip()) is not None


def build_telephony(hub: Hub, env=None):
    """Attach the telephony manager only to a real serial modem backend.

    Incoming numbers are deny-by-default. Populate VYRON_CALLER_ALLOWLIST with
    comma-separated E.164 numbers before any inbound call can be answered.
    """
    from .caller_auth import AuthorizedCaller, CallerAuthenticator, CallerRole
    from .telephony import TelephonyConfig, TelephonyManager

    env = os.environ if env is None else env
    auth = CallerAuthenticator()
    role = {
        "viewer": CallerRole.VIEWER,
        "operator": CallerRole.OPERATOR,
        "admin": CallerRole.ADMIN,
    }.get(str(env.get("VYRON_CALLER_ROLE", "viewer")).lower(), CallerRole.VIEWER)
    language = str(env.get("VYRON_CALLER_LANGUAGE", "bn"))[:12]
    pin = str(env.get("VYRON_CALLER_PIN", ""))

    for raw_number in str(env.get("VYRON_CALLER_ALLOWLIST", "")).split(","):
        number = raw_number.strip()
        if re.fullmatch(r"\+[1-9][0-9]{7,14}", number):
            auth.register(AuthorizedCaller(
                number=number,
                label="Dashboard allowlist",
                role=role,
                language=language,
                pin=pin,
            ))

    device = hub.device
    required = ("dial", "answer", "hangup", "is_ringing", "is_in_call", "caller_id")
    backend = device if all(callable(getattr(device, name, None)) for name in required) else None
    return TelephonyManager(
        config=TelephonyConfig(),
        auth=auth,
        backend=backend,
        telemetry_provider=lambda: hub.telemetry(),
    )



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

    def __init__(self, address, hub: Hub, token: str, web_dir: Path,
                 telephony=None, voice_service=None, whatsapp=None, archive=None,
                 camera=None, settings=None, media_sync=None, vision=None,
                 telegram_status=None, telegram_photo_sender=None,
                 role_tokens=None):
        super().__init__(
            address, _make_handler(hub, token, web_dir, telephony, voice_service,
                                   whatsapp, archive, camera, settings, media_sync,
                                   vision, telegram_status, telegram_photo_sender,
                                   role_tokens)
        )
        self.role_tokens = dict(role_tokens or {"admin": token})
        self.hub, self.telephony, self.voice_service = hub, telephony, voice_service
        self.whatsapp, self.archive, self.camera = whatsapp, archive, camera
        self.settings, self.media_sync = settings, media_sync
        self.vision = vision
        self.telegram_status = telegram_status
        self.telegram_photo_sender = telegram_photo_sender


def _make_handler(hub: Hub, token: str, web_dir: Path,
                  telephony=None, voice_service=None, whatsapp=None, archive=None,
                  camera=None, settings=None, media_sync=None, vision=None,
                  telegram_status=None, telegram_photo_sender=None,
                  role_tokens=None):
    token_roles = dict(role_tokens or {"admin": token})
    if "admin" not in token_roles:
        token_roles["admin"] = token
    sessions = DashboardSessions()
    login_limiter = SlidingWindowLimiter(LOGIN_FAILURE_LIMIT, LOGIN_FAILURE_WINDOW_SECONDS)
    post_limiter = SlidingWindowLimiter(POST_RATE_LIMIT, POST_RATE_WINDOW_SECONDS)
    if vision is None:
        from .vision import pipeline_from_environment

        vision = pipeline_from_environment({"VYRON_VISION_MODEL_DIR": ""})
    mcp_service = McpService(hub, voice_service=voice_service, camera=camera)
    mcp_stream_slots = threading.BoundedSemaphore(16)
    mcp_streams: dict[str, queue.Queue] = {}
    mcp_streams_lock = threading.Lock()
    mcp_post_locks: dict[str, threading.Lock] = {}
    vision_confirmations: deque = deque(maxlen=100)

    class Handler(BaseHTTPRequestHandler):
        server_version = "VYRON-X-AI/0.1"
        protocol_version = "HTTP/1.1"

        def log_message(self, *args):  # keep the console clean
            return

        def end_headers(self):
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header(
                "Permissions-Policy", "camera=(), microphone=(self), geolocation=()"
            )
            self.send_header("Cross-Origin-Resource-Policy", "same-origin")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; base-uri 'none'; object-src 'none'; "
                "frame-ancestors 'none'; form-action 'self'; script-src 'self'; "
                "style-src 'self' 'unsafe-inline'; img-src 'self' blob: data:; "
                "connect-src 'self'; media-src 'self' blob:",
            )
            if isinstance(self.connection, ssl.SSLSocket):
                self.send_header("Strict-Transport-Security", "max-age=31536000")
            super().end_headers()

        # -- helpers --------------------------------------------------------

        def _session_id(self) -> str | None:
            cookie = http.cookies.SimpleCookie()
            try:
                cookie.load(self.headers.get("Cookie", ""))
            except http.cookies.CookieError:
                return None
            morsel = cookie.get(SESSION_COOKIE)
            if morsel is None:
                return None
            session_id = morsel.value
            return session_id if sessions.csrf_token(session_id) else None

        def _authorised(self, params: dict | None = None) -> bool:
            return self._session_id() is not None

        def _role(self) -> str | None:
            session_id = self._session_id()
            return sessions.role(session_id) if session_id else None

        def _audit(self, event: str, success: bool = True, detail: str = "",
                   role: str | None = None, permission: str = "") -> None:
            if archive is None:
                return
            try:
                archive.store.record("auth.event", {
                    "event": str(event)[:64],
                    "success": bool(success),
                    "role": role if valid_role(role) else "",
                    "permission": str(permission)[:64],
                    "detail": str(detail)[:240],
                    "client": str(self.client_address[0] if self.client_address else "")[:64],
                })
            except Exception:
                # Audit failure must not turn a valid response into a 500.
                pass

        def _forbidden(self, permission: str, detail: str = "") -> None:
            role = self._role()
            self._audit("auth.permission_denied", False, detail or "denied", role, permission)
            self._json(403, {
                "error": "forbidden", "permission": permission, "role": role or "",
            })

        def _origin_valid(self) -> bool:
            origin = self.headers.get("Origin", "")
            host = self.headers.get("Host", "")
            parsed = urlsplit(origin)
            return (
                parsed.scheme in ("http", "https")
                and bool(parsed.netloc)
                and parsed.netloc.lower() == host.lower()
                and not parsed.path
                and not parsed.query
                and not parsed.fragment
                and self.headers.get("Sec-Fetch-Site", "same-origin") != "cross-site"
            )

        def _csrf_valid(self, session_id: str | None = None) -> bool:
            session_id = session_id or self._session_id()
            expected = sessions.csrf_token(session_id) if session_id else None
            supplied = self.headers.get("X-VYRON-CSRF", "")
            return bool(
                expected
                and supplied
                and self._origin_valid()
                and hmac.compare_digest(supplied.encode(), expected.encode())
            )

        def _set_session_cookie(self, session_id: str, clear: bool = False) -> None:
            max_age = 0 if clear else SESSION_TTL_SECONDS
            value = "" if clear else session_id
            secure = isinstance(self.connection, ssl.SSLSocket)
            secure = secure or urlsplit(self.headers.get("Origin", "")).scheme == "https"
            cookie = (
                "%s=%s; Path=/; HttpOnly; SameSite=Strict; Max-Age=%d"
                % (SESSION_COOKIE, value, max_age)
            )
            if secure:
                cookie += "; Secure"
            self.send_header("Set-Cookie", cookie)

        def _json(self, code: int, payload: dict, headers: dict | None = None) -> None:
            body = json.dumps(payload).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            for name, value in (headers or {}).items():
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(body)

        def _text(self, code: int, value: str) -> None:
            body = str(value).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _read_body(self, expected_type: str = "application/json",
                       max_bytes: int = MAX_BODY) -> bytes:
            if self.headers.get("Transfer-Encoding"):
                raise ProtocolError(Reject.MALFORMED, "transfer encoding is not supported")
            media_type = self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
            if media_type != expected_type:
                raise ProtocolError(
                    Reject.MALFORMED, "content type must be %s" % expected_type
                )
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                raise ProtocolError(Reject.MALFORMED, "invalid content length") from None
            if length <= 0 or length > max_bytes:
                raise ProtocolError(
                    Reject.MALFORMED, "body must be 1..%d bytes" % max_bytes
                )
            body = self.rfile.read(length)
            if len(body) != length:
                raise ProtocolError(Reject.MALFORMED, "incomplete request body")
            return body

        def _read_json(self) -> dict:
            raw = self._read_body()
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

            if path in POST_ONLY_PATHS or path.startswith("/api/camera/record/"):
                self._method_not_allowed()
                return

            if path == "/webhooks/whatsapp":
                if whatsapp is None:
                    self._json(503, {"error": "WhatsApp integration not configured"})
                    return
                challenge = whatsapp.verify_challenge(params)
                if challenge is None:
                    self._json(403, {"error": "invalid WhatsApp verification token"})
                else:
                    self._text(200, challenge)
                return

            if path == "/favicon.ico":
                self._send_asset("favicon.ico")
                return

            if path.startswith("/assets/"):
                self._send_asset(path[len("/assets/"):])
                return

            if path in STATIC_FILES:
                name, content_type = STATIC_FILES[path]
                self._send_static(web_dir / name, content_type)
                return

            if path == "/api/health":
                self._json(200, {"ok": True, "device_link": hub.device.name})
                return

            if path == "/api/session":
                session_id = self._session_id()
                csrf_token = sessions.csrf_token(session_id) if session_id else None
                if not csrf_token:
                    self._json(401, {"error": "unauthorized"})
                    return
                role = sessions.role(session_id) or ""
                self._json(200, {
                    "csrf_token": csrf_token,
                    "expires_in": SESSION_TTL_SECONDS,
                    "role": role,
                    "permissions": role_permissions(role) if role else [],
                    "commands": allowed_commands(role) if role else [],
                })
                return

            if path == "/api/security/status":
                if not self._authorised(params):
                    self._json(401, {"error": "unauthorized"})
                    return
                if not can(self._role(), "settings.read"):
                    self._forbidden("settings.read", "security status")
                    return
                self._json(200, {
                    "roles_configured": sorted(token_roles),
                    "active_sessions": sessions.count(),
                    "session_ttl_seconds": SESSION_TTL_SECONDS,
                    "max_active_sessions": MAX_ACTIVE_SESSIONS,
                    "login_failure_limit": LOGIN_FAILURE_LIMIT,
                    "login_failure_window_seconds": LOGIN_FAILURE_WINDOW_SECONDS,
                    "csrf_required_for_posts": True,
                    "tokens_exposed": False,
                })
                return

            if path == "/api/auth/events":
                if not self._authorised(params):
                    self._json(401, {"error": "unauthorized"})
                    return
                if not can(self._role(), "auth.audit.read"):
                    self._forbidden("auth.audit.read", "auth events")
                    return
                if archive is None:
                    self._json(503, {"error": "archive unavailable"})
                    return
                try:
                    limit = int((params.get("limit") or ["100"])[0])
                except ValueError:
                    self._json(400, {"error": "invalid limit"})
                    return
                limit = max(1, min(limit, 500))
                self._json(200, archive.store.list_records("auth.event", limit=limit))
                return

            if path == "/api/mcp":
                session_id = self._session_id()
                if not session_id or not sessions.csrf_token(session_id):
                    self._json(401, {"error": "unauthorized"})
                    return
                if not self._origin_valid():
                    self._json(403, {"error": "request origin is invalid"})
                    return
                if "text/event-stream" not in self.headers.get("Accept", ""):
                    self._json(406, {"error": "Accept: text/event-stream is required"})
                    return
                if not mcp_stream_slots.acquire(blocking=False):
                    self._json(503, {"error": "MCP event stream capacity reached"})
                    return
                stream = queue.Queue(maxsize=256)
                with mcp_streams_lock:
                    if session_id in mcp_streams:
                        mcp_stream_slots.release()
                        self._json(409, {"error": "MCP event stream already exists"})
                        return
                    mcp_streams[session_id] = stream
                    mcp_post_locks[session_id] = threading.Lock()
                try:
                    self.send_response(200)
                    self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                    self.send_header("Cache-Control", "no-cache, no-store")
                    self.send_header("Connection", "keep-alive")
                    self.send_header("X-Accel-Buffering", "no")
                    self.end_headers()
                    self.wfile.write(b"event: endpoint\ndata: /api/mcp\n\n")
                    self.wfile.flush()
                    while sessions.csrf_token(session_id):
                        try:
                            message = stream.get(timeout=15)
                        except queue.Empty:
                            self.wfile.write(b": keepalive\n\n")
                        else:
                            payload = json.dumps(
                                message, ensure_ascii=False, separators=(",", ":"),
                                allow_nan=False,
                            )
                            self.wfile.write(
                                ("event: message\ndata: %s\n\n" % payload).encode("utf-8")
                            )
                        self.wfile.flush()
                except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError):
                    pass
                finally:
                    with mcp_streams_lock:
                        if mcp_streams.get(session_id) is stream:
                            mcp_streams.pop(session_id, None)
                            mcp_post_locks.pop(session_id, None)
                    mcp_stream_slots.release()
                return

            if path == "/api/events":
                ticket = (params.get("ticket") or [""])[0]
                session_id = sessions.consume_event_ticket(ticket)
                if not session_id:
                    self._json(401, {"error": "invalid or expired event ticket"})
                    return
                self._stream_events(session_id)
                return

            if path == "/api/voice/status":
                if not self._authorised(params):
                    self._json(401, {"error": "unauthorized"})
                    return
                provider = getattr(voice_service, "provider", None)
                stt_key = str(os.environ.get("OPENAI_API_KEY") or "").strip()
                self._json(200, {
                    "voice_service_available": voice_service is not None,
                    "language": getattr(voice_service, "language", None),
                    "ai_provider_configured": provider is not None,
                    "speech_to_text_configured": bool(
                        stt_key and not stt_key.startswith(PLACEHOLDER_PREFIX)
                    ),
                    "provider_tts_available": callable(
                        getattr(provider, "synthesize", None)
                    ),
                    "embedded_audio": {
                        "microphone": "not_configured",
                        "speaker": "not_configured",
                        "codec": "not_identified",
                        "wake_word": "unavailable",
                        "physical_hardware_verified": False,
                    },
                })
                return

            if path == "/api/mcp/status":
                if not self._authorised(params):
                    self._json(401, {"error": "unauthorized"})
                    return
                self._json(200, mcp_service.status())
                return

            if path == "/api/vision/status":
                if not self._authorised(params):
                    self._json(401, {"error": "unauthorized"})
                    return
                self._json(200, vision.status())
                return

            if path == "/api/vision/history":
                if not self._authorised(params):
                    self._json(401, {"error": "unauthorized"})
                    return
                try:
                    limit = int((params.get("limit") or ["50"])[0])
                except ValueError:
                    self._json(400, {"error": "invalid limit"})
                    return
                limit = max(1, min(limit, 200))
                self._json(200, {
                    "events": vision.history(limit) if vision is not None else [],
                    "confirmations": list(vision_confirmations)[-limit:],
                    "authority": "advisory_only",
                    "actuator_action": "none",
                })
                return

            if path == "/api/telegram/status":
                if not self._authorised(params):
                    self._json(401, {"error": "unauthorized"})
                    return
                if callable(telegram_status):
                    payload_status = telegram_status()
                else:
                    payload_status = {
                        "configured": False, "polling_running": False,
                        "authorised_chats": 0, "error": "",
                        "notifier": {
                            "configured": False, "worker_running": False,
                            "allowed_recipients": 0, "queue_depth": 0,
                            "sent": 0, "failed": 0, "dropped": 0,
                            "deduplicated": 0,
                        },
                    }
                self._json(200, payload_status)
                return

            if path in ("/api/state", "/api/eventlog"):
                if not self._authorised(params):
                    self._json(401, {"error": "unauthorized"})
                    return
                if path == "/api/state":
                    self._json(200, hub.snapshot())
                else:
                    try:
                        since = int((params.get("since") or ["0"])[0] or 0)
                    except ValueError:
                        self._json(400, {"error": "invalid event sequence"})
                        return
                    if since < 0:
                        self._json(400, {"error": "invalid event sequence"})
                        return
                    self._json(200, {"events": hub.events(since), "last_seq": hub.seq})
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

            if path == "/api/archive/status":
                if not self._authorised(params):
                    self._json(401, {"error": "unauthorized"})
                    return
                archive_status = archive.status() if archive else {
                    "total_records": 0, "unsynced_records": 0, "cloud_enabled": False,
                }
                archive_status["media_sync"] = media_sync.status() if media_sync else {
                    "configured": False, "worker_running": False,
                    "tracked_files": 0, "uploaded_files": 0, "pending_files": 0,
                    "last_error": "",
                }
                self._json(200, archive_status)
                return

            if path in ("/api/archive", "/api/archive/export"):
                if not self._authorised(params):
                    self._json(401, {"error": "unauthorized"})
                    return
                if archive is None:
                    self._json(503, {"error": "archive unavailable"})
                    return
                try:
                    kind = (params.get("kind") or [None])[0]
                    since_raw = (params.get("since_ms") or [None])[0]
                    before_raw = (params.get("before_ms") or [None])[0]
                    since = int(since_raw) if since_raw else None
                    before = int(before_raw) if before_raw else None
                    if path.endswith("/export"):
                        if not can(self._role(), "archive.export"):
                            self._forbidden("archive.export", "archive export")
                            return
                        body = archive.store.export_json(kind, since, before)
                        self.send_response(200)
                        self.send_header("Content-Type", "application/json; charset=utf-8")
                        self.send_header("Content-Disposition", 'attachment; filename="vyron-archive.json"')
                        self.send_header("Content-Length", str(len(body)))
                        self.send_header("Cache-Control", "no-store")
                        self.end_headers()
                        self.wfile.write(body)
                    else:
                        search = (params.get("q") or [""])[0]
                        limit = int((params.get("limit") or ["100"])[0])
                        offset = int((params.get("offset") or ["0"])[0])
                        self._json(200, archive.store.list_records(
                            kind, since, before, search, limit, offset
                        ))
                except (TypeError, ValueError):
                    self._json(400, {"error": "invalid archive filter"})
                return

            if path == "/api/whatsapp/status":
                if not self._authorised(params):
                    self._json(401, {"error": "unauthorized"})
                    return
                self._json(200, whatsapp.status() if whatsapp else {
                    "configured": False, "worker_running": False,
                    "allowed_recipients": 0, "queue_depth": 0,
                })
                return

            if path == "/api/camera/status":
                if not self._authorised(params):
                    self._json(401, {"error":"unauthorized"}); return
                self._json(200, camera.status() if camera else {
                    "configured":False,"ffmpeg_available":False,"preview_running":False,
                    "recording":False,"recordings":[],"last_error":""})
                return

            if path == "/api/camera/frame":
                if not self._authorised(params):
                    self._json(401, {"error":"unauthorized"}); return
                frame=camera.get_frame() if camera else None
                if not frame:
                    self._json(503, {"error":"camera frame unavailable"}); return
                self.send_response(200); self.send_header("Content-Type","image/jpeg")
                self.send_header("Content-Length",str(len(frame)))
                self.send_header("Cache-Control","no-store"); self.end_headers()
                self.wfile.write(frame); return

            if path == "/api/camera/media":
                if not self._authorised(params):
                    self._json(401, {"error":"unauthorized"}); return
                name = (params.get("name") or [""])[0]
                media_path = camera.recording_path(name) if camera else None
                if media_path is None:
                    self._json(404, {"error":"recording not found"}); return
                try:
                    size = media_path.stat().st_size
                    self.send_response(200)
                    self.send_header("Content-Type","video/mp4")
                    self.send_header("Content-Length",str(size))
                    self.send_header("Content-Disposition",'attachment; filename="%s"' % media_path.name)
                    self.send_header("Cache-Control","no-store")
                    self.end_headers()
                    with media_path.open("rb") as source:
                        while True:
                            chunk = source.read(1024 * 1024)
                            if not chunk: break
                            self.wfile.write(chunk)
                except (OSError, BrokenPipeError):
                    return
                return

            if path == "/api/settings":
                if not self._authorised(params):
                    self._json(401, {"error": "unauthorized"})
                    return
                if not can(self._role(), "settings.read"):
                    self._forbidden("settings.read", "settings")
                    return
                self._json(200, settings.status() if settings else {
                    "configured": {}, "values": {},
                    "restart_required": False, "secrets_are_hidden": True,
                })
                return

            if path == "/api/ai/status":
                if not self._authorised(params):
                    self._json(401, {"error": "unauthorized"})
                    return
                provider = getattr(voice_service, "provider", None) if voice_service else None
                self._json(200, {
                    "available": provider is not None,
                    "provider": getattr(provider, "provider_name", "none"),
                    "fallback_providers": list(
                        getattr(provider, "fallback_provider_names", ())
                    ),
                    "last_provider": getattr(provider, "last_provider_name", ""),
                    "text_only": True,
                })
                return

            self._json(404, {"error": "not found"})

        def do_POST(self):  # noqa: N802 - http.server API
            path = urlparse(self.path).path
            if (path in STATIC_FILES or path in GET_ONLY_PATHS
                    or path.startswith("/assets/") or path == "/favicon.ico"):
                self._method_not_allowed()
                return

            if path == "/api/session":
                try:
                    self._read_json()
                except ProtocolError as error:
                    self._json(400, {"error": error.detail})
                    return
                client_ip = self.client_address[0] if self.client_address else "unknown"
                if login_limiter.is_limited(client_ip):
                    self._json(429, {"error": "too many failed login attempts"},
                               {"Retry-After": str(LOGIN_FAILURE_WINDOW_SECONDS)})
                    return
                supplied = self.headers.get("X-VYRON-Token", "")
                role = match_role(supplied, token_roles) if self._origin_valid() else None
                if not role:
                    if supplied:
                        login_limiter.record(client_ip)
                    self._audit("auth.login_failed", False,
                                "bad token or origin", "")
                    self._json(401, {"error": "unauthorized"})
                    return
                login_limiter.reset(client_ip)
                previous_id = self._session_id()
                session_id, csrf_token = sessions.create(previous_id, role=role)
                self._audit("auth.login_succeeded", True, "dashboard login", role)
                response = json.dumps({
                    "csrf_token": csrf_token,
                    "expires_in": SESSION_TTL_SECONDS,
                    "role": role,
                    "permissions": role_permissions(role),
                    "commands": allowed_commands(role),
                }).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(response)))
                self.send_header("Cache-Control", "no-store")
                self._set_session_cookie(session_id)
                self.end_headers()
                self.wfile.write(response)
                return

            if path == "/webhooks/whatsapp":
                if whatsapp is None:
                    self._json(503, {"error": "WhatsApp integration not configured"})
                    return
                try:
                    raw_body = self._read_body()
                except ProtocolError as error:
                    self._json(400, {"accepted": False, "detail": error.detail})
                    return
                signature = self.headers.get("X-Hub-Signature-256", "")
                if not whatsapp.accept_webhook(raw_body, signature):
                    self._json(401, {"accepted": False, "error": "invalid signature or payload"})
                    return
                self._json(200, {"ok": True})
                return

            session_id = self._session_id()
            if not session_id:
                self._json(401, {"error": "unauthorized"})
                return
            if not self._csrf_valid(session_id):
                self._json(403, {"error": "request origin or CSRF token is invalid"})
                return
            if path not in ("/api/session/logout", "/api/events/ticket", "/api/mcp"):
                if not post_limiter.is_limited("post:" + session_id):
                    post_limiter.record("post:" + session_id)
                else:
                    self._json(429, {"error": "request rate limit exceeded"},
                               {"Retry-After": str(POST_RATE_WINDOW_SECONDS)})
                    return

            if path == "/api/mcp":
                if not can(self._role(), "mcp"):
                    self._forbidden("mcp", "MCP stream")
                    return
                try:
                    body = self._read_body()
                except ProtocolError:
                    self._json(400, {
                        "jsonrpc": "2.0", "id": None,
                        "error": {"code": -32600, "message": "Invalid request body"},
                    })
                    return
                with mcp_streams_lock:
                    stream = mcp_streams.get(session_id)
                    post_lock = mcp_post_locks.get(session_id)
                if stream is None or post_lock is None:
                    self._json(400, {
                        "jsonrpc": "2.0", "id": None,
                        "error": {"code": -32000, "message": "MCP event stream is not connected"},
                    })
                    return
                with post_lock:
                    if stream.full():
                        self._json(503, {
                            "jsonrpc": "2.0", "id": None,
                            "error": {"code": -32000, "message": "MCP event stream is busy"},
                        })
                        return
                    response = mcp_service.handle(body, session_id=session_id)
                    if response is not None:
                        stream.put_nowait(response)
                self.send_response(202)
                self.send_header("Content-Length", "0")
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                return

            if path == "/api/session/logout":
                try:
                    self._read_json()
                except ProtocolError as error:
                    self._json(400, {"error": error.detail})
                    return
                role = sessions.role(session_id)
                sessions.revoke(session_id)
                self._audit("auth.logout", True, "dashboard logout", role)
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(b'{"logged_out":true}')))
                self.send_header("Cache-Control", "no-store")
                self._set_session_cookie("", clear=True)
                self.end_headers()
                self.wfile.write(b'{"logged_out":true}')
                return

            if path == "/api/events/ticket":
                try:
                    self._read_json()
                except ProtocolError as error:
                    self._json(400, {"error": error.detail})
                    return
                ticket = sessions.issue_event_ticket(session_id)
                if not ticket:
                    self._json(401, {"error": "session expired"})
                    return
                self._json(200, {
                    "ticket": ticket,
                    "expires_in": EVENT_TICKET_TTL_SECONDS,
                })
                return

            if path == "/api/voice/transcribe":
                media_type = self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
                allowed_audio = {
                    "audio/webm", "audio/ogg", "audio/wav", "audio/x-wav",
                    "audio/mpeg", "audio/mp4", "audio/m4a",
                }
                if media_type not in allowed_audio:
                    self._json(415, {"accepted": False, "error": "unsupported audio type"})
                    return
                if voice_service is None:
                    self._json(503, {"accepted": False, "error": "voice service unavailable"})
                    return
                voice_can_command = can(self._role(), "voice.command")
                api_key = str(os.environ.get("OPENAI_API_KEY") or "").strip()
                if not api_key or api_key.startswith("CHANGE_ME"):
                    self._json(503, {"accepted": False, "error": "OpenAI speech-to-text is not configured"})
                    return
                try:
                    length = int(self.headers.get("Content-Length") or 0)
                except ValueError:
                    length = 0
                if (self.headers.get("Transfer-Encoding") or
                        length < 1 or length > 20 * 1024 * 1024):
                    self._json(413, {"accepted": False, "error": "audio must be 1 byte to 20 MB"})
                    return
                audio = self.rfile.read(length)
                if len(audio) != length:
                    self._json(400, {"accepted": False, "error": "incomplete audio upload"})
                    return
                from .cloud_ai import AIProviderError, transcribe_audio
                try:
                    transcript = transcribe_audio(
                        api_key, audio, media_type,
                        model=os.environ.get("VYRON_STT_MODEL", "gpt-4o-mini-transcribe"),
                    )
                    turn = voice_service.handle_text(
                        transcript, caller_authenticated=voice_can_command,
                        require_confirmation=voice_can_command,
                        confirmation_token=self.headers.get("X-VYRON-Confirmation", ""),
                    )
                    if archive is not None:
                        result = turn.get("command_result") or {}
                        try:
                            archive.store.record("ai.turn", {
                                "input": transcript[:500],
                                "reply": str(turn.get("reply") or "")[:500],
                                "language": str(turn.get("language") or ""),
                                "input_mode": "voice",
                                "command_accepted": result.get("accepted") if isinstance(result, dict) else None,
                            })
                        except Exception:
                            pass
                except AIProviderError as error:
                    self._json(502, {"accepted": False, "error": str(error)})
                    return
                turn["transcript"] = transcript
                turn["speech_to_text"] = "openai_transcriptions"
                self._json(200, turn)
                return

            try:
                payload = self._read_json()
            except ProtocolError as error:
                self._json(400, {"accepted": False, "reason": error.reason.value,
                                 "detail": error.detail})
                return

            if path == "/api/settings":
                if not can(self._role(), "settings.write"):
                    self._forbidden("settings.write", "settings save")
                    return
                if settings is None:
                    self._json(503, {"saved": False, "error": "settings store unavailable"})
                    return
                secret_epoch_before = settings.secret_epoch()
                try:
                    result = settings.save(payload)
                except Exception as error:
                    from .settings import SettingsError
                    if isinstance(error, (SettingsError, ValueError)):
                        self._json(400, {"saved": False, "error": str(error)})
                    else:
                        self._json(500, {"saved": False, "error": "settings could not be saved"})
                    return
                device_wifi = "not_configured"
                ssid = os.environ.get("VYRON_DEVICE_WIFI_SSID", "")
                password = os.environ.get("VYRON_DEVICE_WIFI_PASSWORD", "")
                if ssid and password:
                    provision = getattr(hub.device, "provision_wifi", None)
                    if callable(provision):
                        provision_ok = provision(ssid, password, token)
                        detail_reader = getattr(hub.device, "last_command_detail", None)
                        detail = detail_reader() if callable(detail_reader) else ""
                        if provision_ok and detail == "WIFI_STORED_REBOOT_REQUIRED":
                            device_wifi = "stored_reboot_required"
                        elif provision_ok and detail == "WIFI_CONFIGURED_RECONNECTING":
                            device_wifi = "reconnecting"
                        elif provision_ok:
                            device_wifi = "provisioned"
                        else:
                            device_wifi = detail or "provisioning_failed"
                    else:
                        device_wifi = "saved_on_server_only"
                secret_changed = settings.secret_epoch() != secret_epoch_before
                if secret_changed:
                    revoked = sessions.revoke_all()
                    self._audit("auth.sessions_revoked", True,
                                "credential changed; %d session(s) revoked" % revoked,
                                self._role())
                self._json(200, {
                    "saved": True,
                    "restart_required": result["restart_required"],
                    "device_wifi": device_wifi,
                    "settings": result,
                    "secrets_changed": secret_changed,
                    "session_invalidated": secret_changed,
                })
                return

            if path == "/api/camera/recording/delete":
                if not can(self._role(), "media.delete"):
                    self._forbidden("media.delete", "recording delete")
                    return
                if media_sync is None:
                    self._json(503, {"deleted": False, "error": "media service unavailable"})
                    return
                filename = str(payload.get("name") or "")
                from .media_sync import MediaSyncError
                try:
                    result = media_sync.delete_recording(filename)
                except MediaSyncError as error:
                    message = str(error)
                    code = 404 if "not found" in message else 502 if "Supabase" in message else 400
                    self._json(code, {"deleted": False, "error": message})
                    return
                except OSError:
                    self._json(500, {"deleted": False, "error": "local recording could not be deleted"})
                    return
                self._json(200, result)
                return

            if path == "/api/camera/analyze":
                if not can(self._role(), "camera.control"):
                    self._forbidden("camera.control", "camera analyse")
                    return
                if camera is None:
                    self._json(503, {"accepted": False, "error": "camera service unavailable"})
                    return
                provider = getattr(voice_service, "provider", None) if voice_service else None
                if provider is None or not callable(getattr(provider, "analyze_image", None)):
                    self._json(503, {"accepted": False, "error": "vision AI is not configured"})
                    return
                frame = camera.get_frame()
                if not frame:
                    self._json(503, {"accepted": False, "error": "camera frame unavailable"})
                    return
                try:
                    telemetry = hub.snapshot()
                    observation = provider.analyze_image(frame, telemetry=telemetry, language="bn")
                except Exception as error:
                    from .cloud_ai import AIProviderError
                    if isinstance(error, AIProviderError):
                        self._json(502, {"accepted": False, "error": str(error)})
                    else:
                        self._json(500, {"accepted": False, "error": "visual analysis failed"})
                    return
                frame_id = "analyze-%d" % int(time.time() * 1000)
                captured_at_ms = int(time.time() * 1000)
                pipeline_event = None
                if vision is not None:
                    from .vision import FrameMeta, FrameRejected, jpeg_dimensions
                    try:
                        frame_width, frame_height = jpeg_dimensions(frame)
                    except FrameRejected:
                        frame_width = frame_height = 0
                    pipeline_event = vision.process(frame, FrameMeta(
                        width=frame_width, height=frame_height, format="jpeg",
                        frame_id=frame_id, captured_at_ms=captured_at_ms,
                    )).to_dict()
                if archive is not None:
                    archive.store.record("vision.advisory", {
                        "observation": observation,
                        "actuator_action": "none",
                        "authority": "advisory_only",
                        "frame_id": frame_id,
                        "pipeline_event": pipeline_event,
                    })
                model_status = vision.status()["model"] if vision is not None else {
                    "status": "NOT_CONFIGURED", "available": False,
                    "reason": "vision pipeline unavailable", "validated": False,
                }
                self._json(200, {
                    "accepted": True,
                    "advisory_only": True,
                    "actuator_action": "none",
                    "observation": observation,
                    "fire_detection": {
                        "authority": "advisory_only",
                        "actuator_action": "none",
                        "model": model_status,
                        "event": pipeline_event,
                        "note": "generic image description is not a validated fire detector",
                    },
                })
                return

            if path == "/api/camera/record/start":
                if not can(self._role(), "camera.control"):
                    self._forbidden("camera.control", "recording start")
                    return
                if camera is None:
                    self._json(503,{"accepted":False,"error":"camera unavailable"}); return
                result=camera.start_recording()
                if result.get("accepted") and archive is not None:
                    archive.store.record("camera.recording",{"action":"started","pid":result.get("pid")})
                self._json(200 if result.get("accepted") else 409,result); return

            if path == "/api/camera/record/stop":
                if not can(self._role(), "camera.control"):
                    self._forbidden("camera.control", "recording stop")
                    return
                if camera is None:
                    self._json(503,{"accepted":False,"error":"camera unavailable"}); return
                result=camera.stop_recording()
                if result.get("accepted") and archive is not None:
                    archive.store.record("camera.recording",{"action":"stopped",
                        "duration_seconds":result.get("duration_seconds"),
                        "recordings":result.get("recordings",[])})
                self._json(200 if result.get("accepted") else 409,result); return

            if path == "/api/archive/delete":
                if not can(self._role(), "archive.delete"):
                    self._forbidden("archive.delete", "archive delete")
                    return
                if archive is None:
                    self._json(503, {"accepted": False, "error": "archive unavailable"})
                    return
                if payload.get("confirm") is not True:
                    self._json(400, {"accepted": False, "error": "explicit confirm=true required"})
                    return
                if payload.get("record_ids") is not None:
                    ids = payload.get("record_ids")
                    if not isinstance(ids, list) or len(ids) > 5000:
                        self._json(400, {"accepted": False, "error": "record_ids must be a list of at most 5000"})
                        return
                    deleted = archive.delete(record_ids=[str(x) for x in ids])
                elif payload.get("before_ms") is not None:
                    deleted = archive.delete(before_ms=int(payload["before_ms"]))
                else:
                    self._json(400, {"accepted": False, "error": "record_ids or before_ms required"})
                    return
                self._json(200, {"accepted": True, "deleted_local": deleted,
                    "cloud_delete_queued": deleted if archive.cloud is not None else 0})
                return

            if path == "/api/vision/confirm":
                if not can(self._role(), "vision.confirm"):
                    self._forbidden("vision.confirm", "vision confirmation")
                    return
                if vision is None:
                    self._json(503, {"accepted": False, "error": "vision pipeline unavailable"})
                    return
                decision = str(payload.get("decision") or "").strip().lower()
                if decision not in VISION_CONFIRM_DECISIONS:
                    self._json(400, {"accepted": False, "error":
                        "decision must be fire_observed, smoke_observed, false_alarm or needs_inspection"})
                    return
                note = str(payload.get("note") or "").strip()[:240]
                frame_id = str(payload.get("frame_id") or "").strip()[:120]
                events = vision.history(200)
                target = None
                if frame_id:
                    for event in reversed(events):
                        if event.get("frame_id") == frame_id:
                            target = event
                            break
                elif vision.last_event is not None:
                    target = vision.last_event.to_dict()
                if (target is None or not target.get("accepted")
                        or target.get("label") not in ("flame", "smoke")):
                    self._json(409, {"accepted": False,
                        "error": "no advisory flame or smoke event to confirm"})
                    return
                required = VISION_CONFIRM_DECISIONS[decision]
                if required is not None and target.get("label") != required:
                    self._json(409, {"accepted": False,
                        "error": "decision does not match the advisory label"})
                    return
                record = {
                    "decision": decision,
                    "frame_id": str(target.get("frame_id") or ""),
                    "event_timestamp_ms": target.get("timestamp_ms"),
                    "event_label": target.get("label"),
                    "event_state": target.get("state"),
                    "model_id": target.get("model_id") or "",
                    "model_version": target.get("model_version") or "",
                    "note": note,
                    "authority": "advisory_only",
                    "actuator_action": "none",
                    "actor": "dashboard",
                }
                confirmation = {"recorded_at_ms": int(time.time() * 1000), **record}
                vision_confirmations.append(confirmation)
                record_id = None
                if archive is not None:
                    try:
                        record_id = archive.store.record("vision.human_confirmation", record)
                    except Exception:
                        record_id = None
                self._json(200, {
                    "accepted": True, "confirmation": confirmation,
                    "record_id": record_id, "advisory_only": True,
                    "actuator_action": "none",
                })
                return

            if path == "/api/telegram/photo":
                if not can(self._role(), "telegram.photo"):
                    self._forbidden("telegram.photo", "telegram photo")
                    return
                caption = str(payload.get("caption") or "").strip()
                if len(caption) > 1024:
                    self._json(400, {"accepted": False, "error": "caption must be at most 1024 characters"})
                    return
                if camera is None:
                    self._json(503, {"accepted": False, "error": "camera service unavailable"})
                    return
                frame = camera.get_frame()
                if not frame:
                    self._json(503, {"accepted": False, "error": "camera frame unavailable"})
                    return
                if not callable(telegram_photo_sender):
                    self._json(503, {"accepted": False, "error": "Telegram is not configured"})
                    return
                if not caption:
                    caption = "VYRON-X camera snapshot — advisory evidence only; not a verified fire detection."
                if not telegram_photo_sender(frame, caption):
                    self._json(503, {"accepted": False, "error": "Telegram photo delivery is not available"})
                    return
                if archive is not None:
                    try:
                        archive.store.record("telegram.evidence_queued", {
                            "caption": caption[:200], "bytes": len(frame),
                            "advisory_only": True, "actuator_action": "none",
                        })
                    except Exception:
                        pass
                self._json(202, {"accepted": True, "queued": True,
                                 "advisory_only": True, "actuator_action": "none"})
                return

            if path == "/api/command":
                role = self._role()
                raw_type = payload.get("type")
                try:
                    command_type = CommandType(raw_type)
                except (ValueError, TypeError):
                    command_type = None
                if command_type is None:
                    if role not in ("admin", "operator"):
                        self._forbidden("command.general", "unrecognised command")
                        return
                elif not command_allowed(role, command_type):
                    self._forbidden("command.general", "command %s" % command_type.value)
                    return
                ack = hub.submit_payload(payload, payload.get("source") or "web")
                self._json(200, ack.to_dict())
                return

            if path == "/api/sim":
                if not can(self._role(), "device.simulate"):
                    self._forbidden("device.simulate", "simulation control")
                    return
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
                if not can(self._role(), "command.safe"):
                    self._forbidden("command.safe", "deadman stop")
                    return
                ack = hub.deadman_stop(str(payload.get("source") or "web"))
                self._json(200, ack.to_dict() if ack else {"accepted": False,
                                                           "reason": "NO_HELD_MOTION"})
                return

            if path == "/api/voice/confirm":
                if not can(self._role(), "voice.command"):
                    self._forbidden("voice.command", "voice confirmation")
                    return
                if voice_service is None:
                    self._json(503, {"accepted": False, "error": "voice service unavailable"})
                    return
                token = str(payload.get("confirmation_token") or "")
                if not token or len(token) > 256:
                    self._json(400, {"accepted": False, "error": "confirmation_token is required"})
                    return
                turn = voice_service.confirm_pending(token, caller_authenticated=True)
                if archive is not None and turn.get("command_result"):
                    result = turn["command_result"]
                    try:
                        archive.store.record("ai.turn", {
                            "input_mode": "confirmation",
                            "reply": str(turn.get("reply") or "")[:500],
                            "language": str(turn.get("language") or ""),
                            "command_accepted": result.get("accepted"),
                            "command_reason": str(result.get("reason") or ""),
                        })
                    except Exception:
                        pass
                self._json(200, turn)
                return

            if path == "/api/voice/text":
                voice_can_command = can(self._role(), "voice.command")
                if voice_service is None:
                    self._json(503, {"accepted": False, "error": "voice service unavailable"})
                    return
                question = str(payload.get("text") or "").strip()
                if not question or len(question) > 4000:
                    self._json(400, {"accepted": False, "error": "text must be 1..4000 characters"})
                    return
                from .cloud_ai import AIProviderError
                try:
                    turn = voice_service.handle_text(
                        question, caller_authenticated=voice_can_command,
                        require_confirmation=voice_can_command,
                        confirmation_token=str(payload.get("confirmation_token") or ""),
                    )
                except AIProviderError as error:
                    self._json(502, {"accepted": False, "error": str(error)})
                    return
                turn["ai_available"] = getattr(voice_service, "provider", None) is not None
                if archive is not None:
                    result = turn.get("command_result") or {}
                    try:
                        archive.store.record("ai.turn", {
                            "input": question[:500],
                            "reply": str(turn.get("reply") or "")[:500],
                            "language": str(turn.get("language") or ""),
                            "command_accepted": result.get("accepted") if isinstance(result, dict) else None,
                            "command_reason": str(result.get("reason") or "") if isinstance(result, dict) else "",
                        })
                    except Exception:
                        pass
                self._json(200, turn)
                return

            if path == "/api/call":
                if not can(self._role(), "call.control"):
                    self._forbidden("call.control", "outgoing call")
                    return
                if telephony is None or not telephony.status()["backend_available"]:
                    self._json(503, {"accepted": False, "error": "telephony backend not configured"})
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
                    self._json(409, {"accepted": False, "reason": "rejected", "detail": "call not placed; check number, cooldown and call state"})
                    return
                self._json(200, {"accepted": True, "call_id": call.call_id, "number": call.number})
                return

            if path == "/api/call/answer":
                if not can(self._role(), "call.control"):
                    self._forbidden("call.control", "call answer")
                    return
                if telephony is None or not telephony.status()["backend_available"]:
                    self._json(503, {"accepted": False, "error": "telephony backend not configured"})
                    return
                ok = telephony.answer_incoming()
                self._json(200, {"accepted": ok})
                return

            if path == "/api/call/verify":
                if not can(self._role(), "call.control"):
                    self._forbidden("call.control", "call PIN verification")
                    return
                if telephony is None or not telephony.status()["backend_available"]:
                    self._json(503, {"accepted": False, "error": "telephony backend not configured"})
                    return
                pin = str(payload.get("pin") or "")
                if not pin or len(pin) > 64:
                    self._json(400, {"accepted": False, "error": "PIN must be 1..64 characters"})
                    return
                accepted, detail = telephony.verify_caller_pin(pin)
                self._json(200 if accepted else 403, {"accepted": accepted, "detail": detail})
                return

            if path == "/api/call/hangup":
                if not can(self._role(), "call.control"):
                    self._forbidden("call.control", "call hangup")
                    return
                if telephony is None or not telephony.status()["backend_available"]:
                    self._json(503, {"accepted": False, "error": "telephony backend not configured"})
                    return
                ok = telephony.hangup()
                self._json(200 if ok else 409, {"accepted": ok})
                return

            self._json(404, {"error": "not found"})

        # -- static and SSE --------------------------------------------------

        def _send_asset(self, name: str) -> None:
            if not re.fullmatch(
                r"[A-Za-z0-9][A-Za-z0-9._-]{0,80}\.(?:png|jpg|jpeg|webp|gif|svg|ico)",
                name,
            ):
                self._json(404, {"error": "not found"})
                return
            suffix = name.rsplit(".", 1)[1].lower()
            content_type = ASSET_CONTENT_TYPES.get(suffix)
            if content_type is None:
                self._json(404, {"error": "not found"})
                return
            try:
                assets_root = ASSETS_DIR.resolve()
                target = (assets_root / name).resolve()
                target.relative_to(assets_root)
                body = target.read_bytes()
            except (OSError, ValueError):
                self._json(404, {"error": "not found"})
                return
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "public, max-age=3600")
            self.end_headers()
            self.wfile.write(body)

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

        def _stream_events(self, session_id: str) -> None:
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            self.end_headers()
            revision = -1
            try:
                while sessions.csrf_token(session_id):
                    revision, snapshot = hub.wait(revision, 1.0)
                    chunk = "data: %s\n\n" % json.dumps(snapshot)
                    self.wfile.write(chunk.encode())
                    self.wfile.flush()
            except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError):
                return

        def _method_not_allowed(self):
            if self.command == "HEAD":
                self.send_response(405)
                self.send_header("Allow", "GET, POST")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            self._json(
                405, {"error": "method not allowed"},
                headers={"Allow": "GET, POST"},
            )

        do_HEAD = _method_not_allowed
        do_PUT = _method_not_allowed
        do_PATCH = _method_not_allowed
        do_DELETE = _method_not_allowed
        do_OPTIONS = _method_not_allowed
        do_TRACE = _method_not_allowed
        do_CONNECT = _method_not_allowed

    return Handler


def build_tls_context(cert_file: str, key_file: str) -> ssl.SSLContext:
    """Load a TLS 1.2+ server context for the dashboard."""
    if not cert_file or not key_file:
        raise ConfigError("both TLS certificate and key files are required")
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    try:
        context.load_cert_chain(certfile=cert_file, keyfile=key_file)
    except (OSError, ssl.SSLError) as error:
        raise ConfigError("TLS certificate or key could not be loaded: %s" % type(error).__name__) from None
    return context


def build_device(args):
    if args.serial:
        from .console_link import ConsoleDevice

        return ConsoleDevice(args.serial)
    from .device import SimulatedDevice

    return SimulatedDevice()


def main(argv=None) -> int:
    load_dotenv()
    parser = argparse.ArgumentParser(description="VYRON-X AI dashboard")
    parser.add_argument("--host", default="127.0.0.1",
                        help="listen address (use 127.0.0.1 for local-only control)")
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--serial", default="", help="serial port for the real firmware")
    parser.add_argument("--tls-cert", default=os.environ.get("VYRON_TLS_CERT_FILE", ""),
                        help="TLS certificate chain file (PEM)")
    parser.add_argument("--tls-key", default=os.environ.get("VYRON_TLS_KEY_FILE", ""),
                        help="TLS private key file (PEM)")
    args = parser.parse_args(argv)

    try:
        token = load_token()
        role_tokens = load_role_tokens(token)
    except (ConfigError, AuthConfigError) as error:
        print("Refusing to start: %s" % error, file=sys.stderr)
        print("Set a real token, for example:", file=sys.stderr)
        print('  export VYRON_DASHBOARD_TOKEN="$(python3 -c '
              '\'import secrets;print(secrets.token_urlsafe(24))\')"', file=sys.stderr)
        return 2

    tls_context = None
    if args.tls_cert or args.tls_key:
        try:
            tls_context = build_tls_context(args.tls_cert, args.tls_key)
        except ConfigError as error:
            print("Refusing to start: %s" % error, file=sys.stderr)
            return 2

    hub = Hub(build_device(args))
    hub.device.connect()

    from .archive import ArchiveConfigError, ArchiveStore, ArchiveWorker, create_cloud_client
    archive_store = ArchiveStore(
        os.environ.get("VYRON_ARCHIVE_PATH") or
        (Path(__file__).resolve().parents[1] / "data" / "vyron_archive.sqlite3")
    )
    try:
        archive_cloud = create_cloud_client()
    except ArchiveConfigError as error:
        archive_cloud = None
        print("Cloud archive sync disabled: %s" % error)
    try:
        archive_interval = float(os.environ.get("VYRON_ARCHIVE_TELEMETRY_INTERVAL_SECONDS", "5"))
    except ValueError:
        archive_interval = 5.0
    archive_service = ArchiveWorker(
        archive_store, archive_cloud,
        telemetry_interval_s=max(1.0, min(archive_interval, 3600.0)),
    )
    archive_service.start(hub)

    from .camera import CameraConfigError, CameraGateway
    try:
        camera = CameraGateway.from_env()
    except (CameraConfigError, ValueError) as error:
        camera = None
        print("Camera disabled: %s" % type(error).__name__)

    from .settings import SettingsStore
    settings_store = SettingsStore()

    from .media_sync import MediaSyncConfigError, create_media_sync_worker
    media_directory = camera.media_dir if camera is not None else Path(
        os.environ.get("VYRON_MEDIA_DIR") or "platform/data/media"
    )
    archive_database = Path(
        os.environ.get("VYRON_ARCHIVE_PATH") or
        (Path(__file__).resolve().parents[1] / "data" / "vyron_archive.sqlite3")
    )
    media_sync_worker = None
    try:
        media_sync_worker = create_media_sync_worker(
            media_directory,
            archive_database.with_name("vyron_media_sync.sqlite3"),
            archive_store=archive_store,
        )
        media_sync_worker.start()
    except MediaSyncConfigError as error:
        print("Supabase media sync disabled: %s" % error)

    telephony = build_telephony(hub)

    from .voice import VoiceConversationService
    from .cloud_ai import AIConfigError, create_provider
    try:
        ai_provider = create_provider()
    except AIConfigError:
        ai_provider = None
        print("Cloud AI disabled: check provider settings and API key.")
    voice_service = VoiceConversationService(provider=ai_provider, hub=hub)

    whatsapp = None
    try:
        from .whatsapp import WhatsAppConfigError, WhatsAppIntegration, load_config
        whatsapp_config = load_config()
        if whatsapp_config is not None:
            def whatsapp_reply(sender, text):
                turn = voice_service.handle_text(text, caller_authenticated=True)
                return str(turn.get("reply") or "VYRON-X received your message.")
            whatsapp = WhatsAppIntegration(whatsapp_config, on_message=whatsapp_reply)
            whatsapp.start()
    except Exception as error:
        print("WhatsApp integration disabled: %s" % type(error).__name__)

    from .vision import pipeline_from_environment
    vision_pipeline = pipeline_from_environment()

    telegram_notifier = None
    telegram_poll_thread = None
    telegram_state = {"configured": False, "authorised_chats": 0, "error": ""}

    def telegram_status_provider() -> dict:
        notifier_status = telegram_notifier.status() if telegram_notifier is not None else {
            "configured": False, "worker_running": False,
            "allowed_recipients": 0, "queue_depth": 0,
            "sent": 0, "failed": 0, "dropped": 0, "deduplicated": 0,
        }
        return {
            "configured": bool(telegram_state["configured"]),
            "polling_running": bool(telegram_poll_thread and telegram_poll_thread.is_alive()),
            "authorised_chats": int(telegram_state["authorised_chats"]),
            "notifier": notifier_status,
            "error": str(telegram_state["error"]),
        }

    def send_telegram_photo(frame: bytes, caption: str) -> bool:
        if telegram_notifier is None:
            return False
        return bool(telegram_notifier.notify_photo(frame, caption))

    web_dir = Path(__file__).resolve().parent.parent / "web"
    server = DashboardServer(
        (args.host, args.port), hub, token, web_dir,
        telephony=telephony, voice_service=voice_service,
        whatsapp=whatsapp, archive=archive_service, camera=camera,
        settings=settings_store, media_sync=media_sync_worker,
        vision=vision_pipeline, telegram_status=telegram_status_provider,
        telegram_photo_sender=send_telegram_photo, role_tokens=role_tokens,
    )
    if tls_context is not None:
        server.socket = tls_context.wrap_socket(server.socket, server_side=True)

    stop = threading.Event()
    try:
        from .telegram_bot import BotConfigError, TelegramNotifier, load_config, run_polling
        telegram_token, telegram_chats = load_config()
        telegram_notifier = TelegramNotifier(telegram_token, telegram_chats)
        telegram_notifier.start()
        telegram_poll_thread = threading.Thread(
            target=run_polling,
            args=(hub, telegram_token, telegram_chats),
            kwargs={"stop_event": stop},
            name="telegram-command-poller",
            daemon=True,
        )
        telegram_poll_thread.start()
        telegram_state.update({
            "configured": True, "authorised_chats": len(telegram_chats), "error": "",
        })
        print("Telegram integration enabled for %d authorised chat(s)." % len(telegram_chats))
    except Exception as error:
        # Telegram is optional; missing credentials never prevent local control.
        from .telegram_bot import BotConfigError
        telegram_state["error"] = type(error).__name__
        if isinstance(error, BotConfigError):
            print("Telegram integration disabled: configure VYRON_TELEGRAM_TOKEN and VYRON_TELEGRAM_CHAT_IDS.")
        else:
            print("Telegram integration could not start: %s" % type(error).__name__)

    from .emergency_calls import EmergencyCallEngine, EmergencyContact, EmergencyEvent, EmergencyPolicy, EmergencyType
    from .telephony import CallSeverity
    emergency_numbers = []
    emergency_language = str(os.environ.get("VYRON_EMERGENCY_LANGUAGE", "bn"))[:12]
    for raw_number in str(os.environ.get("VYRON_EMERGENCY_CONTACTS", "")).split(","):
        number = raw_number.strip()
        if _is_valid_emergency_number(number):
            emergency_numbers.append(EmergencyContact(
                number=number, language=emergency_language,
                priority=len(emergency_numbers),
            ))
    emergency_policy = EmergencyPolicy(
        contacts=emergency_numbers,
        retry_interval_ms=30000,
        cooldown_ms=300000,
        sms_fallback=False,
    )
    emergency_engine = EmergencyCallEngine(telephony, emergency_policy)
    emergency_calls_requested = os.environ.get("VYRON_ENABLE_EMERGENCY_CALLS", "false").strip().lower() in ("1", "true", "yes")
    emergency_calls_enabled = False
    if emergency_calls_requested:
        print("Automatic emergency calls suppressed: no verified SIM800L audio gateway is installed.")
    previous_alerts: set[str] = set()

    def poll() -> None:
        nonlocal previous_alerts
        while not stop.wait(0.25):
            hub.tick()
            try:
                backend = telephony.backend
                pop_ring = getattr(backend, "pop_ringing_event", None)
                if callable(pop_ring):
                    while True:
                        caller_number = pop_ring()
                        if caller_number is None:
                            break
                        telephony.on_ring(caller_number)
                pop_dtmf = getattr(backend, "pop_dtmf", None)
                if callable(pop_dtmf):
                    while True:
                        digit = pop_dtmf()
                        if digit is None:
                            break
                        telephony.handle_dtmf(digit)
                telephony.update()
                emergency_engine.update()

                telemetry = hub.telemetry()
                current_alerts: set[str] = set()
                if any(telemetry.flame):
                    current_alerts.add("fire_possible")
                if telemetry.gas:
                    current_alerts.add("gas")
                if telemetry.estop:
                    current_alerts.add("estop")
                if telemetry.battery_valid and telemetry.battery_v < 10.5:
                    current_alerts.add("low_battery")
                if telemetry.faults:
                    current_alerts.add("hardware_fault")

                alert_details = {
                    "fire_possible": (
                        "VYRON-X WARNING: flame sensor(s) are active. This is a sensor warning, "
                        "not a verified fire-class diagnosis. Pump remains OFF."
                    ),
                    "gas": "VYRON-X WARNING: gas/smoke sensor active. Keep clear and inspect the area.",
                    "estop": "VYRON-X SAFETY ALERT: emergency-stop latch is active.",
                    "low_battery": "VYRON-X WARNING: battery voltage is critically low.",
                    "hardware_fault": "VYRON-X FAULT ALERT: the device reports one or more fault bits.",
                }
                emergency_types = {
                    "fire_possible": EmergencyType.FIRE_POSSIBLE,
                    "gas": EmergencyType.GAS,
                    "estop": EmergencyType.ESTOP,
                    "low_battery": EmergencyType.LOW_BATTERY,
                    "hardware_fault": EmergencyType.HARDWARE_FAULT,
                }
                for flag in current_alerts - previous_alerts:
                    message = alert_details[flag]
                    if telegram_notifier is not None:
                        telegram_notifier.notify(message)
                    if whatsapp is not None:
                        whatsapp.notify(message)
                    if emergency_calls_enabled and emergency_numbers:
                        event = EmergencyEvent(
                            event_id="%s-%d" % (flag, int(time.time() * 1000)),
                            event_type=emergency_types[flag],
                            severity=CallSeverity.CRITICAL if flag in ("fire_possible", "gas", "estop") else CallSeverity.WARNING,
                            telemetry=telemetry,
                            timestamp_ms=int(time.time() * 1000),
                            detail=message,
                        )
                        emergency_engine.trigger(event)
                previous_alerts = current_alerts
            except Exception as error:
                print("background integration error: %s" % type(error).__name__, file=sys.stderr)

    threading.Thread(target=poll, name="hub-poll", daemon=True).start()

    print("VYRON-X AI dashboard on %s://%s:%d  (device link: %s)"
          % ("https" if tls_context is not None else "http",
             args.host, args.port, hub.device.name))
    if hub.device.simulated:
        print("WARNING: device link is SIMULATION. No hardware is connected.")
    print("Dashboard roles configured: %s" % ", ".join(sorted(role_tokens)))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        if telegram_notifier is not None:
            telegram_notifier.close()
        if whatsapp is not None:
            whatsapp.close()
        if camera is not None:
            camera.close()
        if media_sync_worker is not None:
            media_sync_worker.close()
        archive_service.close()
        hub.device.close()
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
