"""Telegram remote control.

Long polling with urllib. No third-party dependency. Every message goes
through the same Hub as the web dashboard, so the same allowlist and the same
safety interlocks apply.

Authorisation: only chat ids listed in VYRON_TELEGRAM_CHAT_IDS may command the
vehicle. A chat id that is not listed gets a refusal for everything, including
/estop, because an unauthorised E-stop request is a denial-of-service risk.
The physical emergency stop remains the primary stop.
"""

from __future__ import annotations

import json
import os
import queue
import secrets
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from .config import load_dotenv
from .hub import Hub
from .protocol import Command, CommandType

PLACEHOLDER_PREFIX = "CHANGE_ME"
COMMAND_MAP = {
    "/forward": "motion.forward",
    "/backward": "motion.backward",
    "/left": "motion.left",
    "/right": "motion.right",
    "/stop": "motion.stop",
    "/estop": "safety.estop",
    "/reset": "safety.reset",
    "/pump": "pump.on",
    "/pumpoff": "pump.off",
    "/diag": "system.diagnostics",
}
HELP_TEXT = (
    "VYRON-X remote commands:\n"
    "/status - telemetry\n"
    "/forward [speed] - hold forward\n"
    "/backward [speed]\n"
    "/left, /right, /stop\n"
    "/estop, /reset\n"
    "/pump, /pumpoff\n"
    "/diag - self test\n"
    "Motion stops by itself after the firmware hold timeout."
)


class BotConfigError(RuntimeError):
    pass


def load_config(env=None) -> tuple[str, set[int]]:
    env = os.environ if env is None else env
    token = (env.get("VYRON_TELEGRAM_TOKEN") or "").strip()
    if not token or token.startswith(PLACEHOLDER_PREFIX):
        raise BotConfigError("VYRON_TELEGRAM_TOKEN is missing or a placeholder")
    raw_ids = env.get("VYRON_TELEGRAM_CHAT_IDS") or ""
    chat_ids: set[int] = set()
    for part in raw_ids.replace(";", ",").split(","):
        part = part.strip()
        if not part:
            continue
        try:
            chat_ids.add(int(part))
        except ValueError:
            raise BotConfigError("VYRON_TELEGRAM_CHAT_IDS has a non-numeric entry")
    if not chat_ids:
        raise BotConfigError("VYRON_TELEGRAM_CHAT_IDS is empty")
    return token, chat_ids


def is_authorised(chat_id: int, allowed: set[int]) -> bool:
    return chat_id in allowed


def parse_update(update: dict) -> tuple[int, str] | None:
    # Edited messages are ignored: an edit must never replay an actuator command.
    message = update.get("message")
    if not isinstance(message, dict):
        return None
    chat = message.get("chat") or {}
    chat_id = chat.get("id")
    text = message.get("text")
    if not isinstance(chat_id, int) or not isinstance(text, str):
        return None
    return chat_id, text.strip()


def parse_text(text: str) -> tuple[str, dict] | None:
    """Return (command type, args) for a bot text, or None if not a command."""
    parts = text.split()
    if not parts:
        return None
    name = parts[0].split("@")[0].lower()
    if name not in COMMAND_MAP:
        return None
    args: dict = {}
    if name in ("/forward", "/backward", "/left", "/right") and len(parts) > 1:
        try:
            args["speed"] = int(parts[1])
        except ValueError:
            args["speed"] = parts[1]  # protocol rejects a non-integer
    return COMMAND_MAP[name], args


def format_snapshot(snapshot: dict) -> str:
    t = snapshot["telemetry"]
    return (
        "VYRON-X status\n"
        "state: %s\n"
        "link: %s%s\n"
        "estop: %s  faults: %s\n"
        "motor: %s %d%%  pump: %s\n"
        "battery: %.2f V  tank_low: %s\n"
        "uptime: %d ms"
        % (
            t["state"],
            snapshot.get("device_link"),
            " (SIMULATED)" if t.get("simulated") else "",
            "LATCHED" if t["estop"] else "clear",
            ", ".join(t["fault_names"]) or "none",
            t["motor"],
            t["speed_pct"],
            "ON" if t["pump"] else "off",
            t["battery_v"],
            t["tank_low"],
            t["uptime_ms"],
        )
    )


def format_ack(ack: dict) -> str:
    head = "ACCEPTED" if ack["accepted"] else "REJECTED"
    reason = ack.get("reason") or "-"
    detail = ack.get("detail") or ""
    return "%s %s\nreason: %s\nstate: %s\n%s" % (
        head,
        ack.get("command_id", ""),
        reason,
        ack.get("state", ""),
        detail,
    )


def handle_text(hub: Hub, chat_id: int, text: str, allowed: set[int]) -> str:
    """Pure request handling. Returns the reply text."""
    if not is_authorised(chat_id, allowed):
        return "Refused: chat %d is not an authorised operator." % chat_id
    if text.startswith("/start") or text.startswith("/help"):
        return HELP_TEXT
    if text.startswith("/status"):
        return format_snapshot(hub.snapshot())

    parsed = parse_text(text)
    if parsed is None:
        return "Unknown command. Send /help for the allowlist."
    command_type, args = parsed
    command = Command(
        type=CommandType(command_type),
        args=args,
        source="telegram:%d" % chat_id,
    )
    ack = hub.submit(command)
    return format_ack(ack.to_dict())


# --------------------------------------------------------------------------- #
# Network
# --------------------------------------------------------------------------- #


def _api(token: str, method: str, payload: dict | None = None, timeout: int = 40) -> dict:
    url = "https://api.telegram.org/bot%s/%s" % (token, method)
    if payload is None:
        request = urllib.request.Request(url)
    else:
        request = urllib.request.Request(
            url, data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"}
        )
    with urllib.request.urlopen(request, timeout=timeout) as response:  # nosec B310
        return json.loads(response.read().decode())


def _send_photo_request(token: str, chat_id: int, photo_bytes: bytes,
                        caption: str = "", timeout: int = 30) -> dict:
    """Upload one bounded JPEG/PNG evidence image with Telegram sendPhoto."""
    data = bytes(photo_bytes or b"")
    if not data or len(data) > 10 * 1024 * 1024:
        raise ValueError("photo must be 1 byte to 10 MB")
    if data[:3] == b"\xff\xd8\xff":
        filename, content_type = "evidence.jpg", "image/jpeg"
    elif data[:8] == b"\x89PNG\r\n\x1a\n":
        filename, content_type = "evidence.png", "image/png"
    else:
        raise ValueError("only JPEG or PNG evidence is accepted")
    boundary = "----vyron" + secrets.token_hex(12)
    body = bytearray()

    def add_field(name: str, value: str) -> None:
        body.extend(("--%s\r\nContent-Disposition: form-data; name=\"%s\"\r\n\r\n%s\r\n"
                     % (boundary, name, value)).encode("utf-8"))

    add_field("chat_id", str(int(chat_id)))
    text = str(caption or "").strip()[:1024]
    if text:
        add_field("caption", text)
    body.extend(("--%s\r\nContent-Disposition: form-data; name=\"photo\"; filename=\"%s\"\r\n"
                 "Content-Type: %s\r\n\r\n" % (boundary, filename, content_type)).encode("utf-8"))
    body.extend(data)
    body.extend(b"\r\n")
    body.extend(("--%s--\r\n" % boundary).encode("utf-8"))
    request = urllib.request.Request(
        "https://api.telegram.org/bot%s/sendPhoto" % token,
        data=bytes(body),
        headers={"Content-Type": "multipart/form-data; boundary=" + boundary},
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:  # nosec B310
        value = json.loads(response.read().decode("utf-8"))
    if not isinstance(value, dict):
        raise ValueError("Telegram returned malformed JSON")
    return value


def run_polling(hub: Hub, token: str, allowed: set[int], interval: float = 1.0,
                stop_event: threading.Event | None = None) -> None:
    offset = 0
    print("VYRON-X Telegram bot polling. Authorised chats: %s" % sorted(allowed))
    while stop_event is None or not stop_event.is_set():
        try:
            response = _api(
                token,
                "getUpdates",
                {"offset": offset, "timeout": 25, "allowed_updates": ["message"]},
            )
        except (urllib.error.URLError, TimeoutError) as error:
            print("Telegram polling failed: %s" % type(error).__name__, file=sys.stderr)
            if stop_event is None:
                time.sleep(3.0)
            elif stop_event.wait(3.0):
                break
            continue
        for update in response.get("result", []):
            offset = max(offset, int(update.get("update_id", 0)) + 1)
            parsed = parse_update(update)
            if parsed is None:
                continue
            chat_id, text = parsed
            reply = handle_text(hub, chat_id, text, allowed)
            try:
                _api(token, "sendMessage", {"chat_id": chat_id, "text": reply}, timeout=15)
            except (urllib.error.URLError, TimeoutError) as error:
                print("send failed: %s" % error, file=sys.stderr)
        if stop_event is None:
            time.sleep(interval)
        elif stop_event.wait(interval):
            break


class TelegramNotifier:
    """Bounded background sender for allowlisted Telegram alert recipients."""

    def __init__(self, token: str, allowed: set[int], api=None, max_queue: int = 128,
                 dedupe_window_s: float = 5.0, clock=None, photo_api=None,
                 retry_attempts: int = 2, retry_backoff_s: float = 0.25,
                 sleeper=None):
        self.token = token
        self.allowed = set(allowed)
        self._api = api or _api
        self._photo_api = photo_api or _send_photo_request
        self._queue: queue.Queue = queue.Queue(maxsize=max_queue)
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._clock = clock or time.monotonic
        self._dedupe_window_s = max(0.0, float(dedupe_window_s))
        self.retry_attempts = max(0, min(int(retry_attempts), 5))
        self.retry_backoff_s = max(0.0, float(retry_backoff_s))
        self._sleeper = sleeper or time.sleep
        self._lock = threading.Lock()
        self._recent: dict[str, float] = {}
        self.sent = 0
        self.failed = 0
        self.dropped = 0
        self.deduplicated = 0
        self.photos_sent = 0
        self.photo_failed = 0
        self.photo_dropped = 0
        self.retried = 0

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="telegram-alert-sender", daemon=True)
        self._thread.start()

    def notify(self, message: str) -> bool:
        text = str(message).strip()
        if not text or self._stop.is_set():
            return False
        payload = text[:3500]
        now = self._clock()
        with self._lock:
            if len(self._recent) > 64:
                cutoff = now - max(self._dedupe_window_s, 60.0)
                self._recent = {key: stamp for key, stamp in self._recent.items() if stamp >= cutoff}
            previous = self._recent.get(payload)
            if previous is not None and now - previous < self._dedupe_window_s:
                self.deduplicated += 1
                return False
            try:
                self._queue.put_nowait(payload)
            except queue.Full:
                self.dropped += 1
                return False
            self._recent[payload] = now
            return True

    def notify_photo(self, photo_bytes, caption: str = "") -> bool:
        """Queue one bounded JPEG/PNG evidence image for allowlisted chats."""
        if self._stop.is_set():
            return False
        try:
            data = bytes(photo_bytes)
        except Exception:
            return False
        if not data or len(data) > 10 * 1024 * 1024:
            return False
        if not (data[:3] == b"\xff\xd8\xff" or data[:8] == b"\x89PNG\r\n\x1a\n"):
            return False
        text = str(caption or "").strip()[:1024]
        with self._lock:
            try:
                self._queue.put_nowait(("photo", data, text))
            except queue.Full:
                self.photo_dropped += 1
                return False
            return True

    def _attempt(self, operation) -> None:
        """Run one Telegram call with bounded exponential backoff."""
        for attempt in range(self.retry_attempts + 1):
            try:
                operation()
                return
            except Exception:
                if attempt >= self.retry_attempts:
                    raise
                with self._lock:
                    self.retried += 1
                self._sleeper(self.retry_backoff_s * (2 ** attempt))

    def _run(self) -> None:
        while not self._stop.is_set() or not self._queue.empty():
            try:
                item = self._queue.get(timeout=0.2)
            except queue.Empty:
                continue
            try:
                if isinstance(item, tuple) and item and item[0] == "photo":
                    _, photo, caption = item
                    for chat_id in sorted(self.allowed):
                        try:
                            self._attempt(lambda chat_id=chat_id: self._photo_api(
                                self.token, chat_id, photo, caption
                            ))
                        except Exception:
                            with self._lock:
                                self.photo_failed += 1
                            continue
                        with self._lock:
                            self.photos_sent += 1
                else:
                    message = str(item)
                    for chat_id in sorted(self.allowed):
                        try:
                            self._attempt(lambda chat_id=chat_id: self._api(
                                self.token, "sendMessage",
                                {"chat_id": chat_id, "text": message}, timeout=15,
                            ))
                        except (urllib.error.URLError, TimeoutError, OSError):
                            # The device control loop must not block on Telegram outages.
                            with self._lock:
                                self.failed += 1
                            continue
                        else:
                            with self._lock:
                                self.sent += 1
            except Exception:
                with self._lock:
                    self.failed += 1
            finally:
                self._queue.task_done()

    def status(self) -> dict:
        with self._lock:
            return {
                "configured": bool(self.token),
                "worker_running": bool(self._thread and self._thread.is_alive()),
                "allowed_recipients": len(self.allowed),
                "queue_depth": self._queue.qsize(),
                "sent": self.sent,
                "failed": self.failed,
                "dropped": self.dropped,
                "deduplicated": self.deduplicated,
                "photos_sent": self.photos_sent,
                "photo_failed": self.photo_failed,
                "photo_dropped": self.photo_dropped,
                "retried": self.retried,
            }

    def close(self, timeout: float = 2.0) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=max(0.0, timeout))


def main(argv=None) -> int:
    load_dotenv()
    from .server import build_device
    import argparse

    parser = argparse.ArgumentParser(description="VYRON-X Telegram bot")
    parser.add_argument("--serial", default="")
    args = parser.parse_args(argv)
    try:
        token, allowed = load_config()
    except BotConfigError as error:
        print("Refusing to start: %s" % error, file=sys.stderr)
        return 2
    hub = Hub(build_device(args))
    hub.device.connect()
    try:
        run_polling(hub, token, allowed)
    except KeyboardInterrupt:
        pass
    finally:
        hub.device.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
