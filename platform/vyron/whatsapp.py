"""WhatsApp Business Cloud API integration for VYRON-X.

Incoming webhook signatures are verified with the Meta app secret. Only
explicitly allowlisted E.164 sender numbers are processed as commands.
Outbound message delivery is asynchronous so webhook handling and telemetry
polling are never blocked by the provider.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import queue
import re
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Callable

_E164 = re.compile(r"^\+[1-9][0-9]{7,14}$")


class WhatsAppConfigError(RuntimeError):
    pass


class WhatsAppError(RuntimeError):
    pass


def _normalise_number(value: str) -> str:
    raw = str(value or "").strip()
    if raw and not raw.startswith("+"):
        raw = "+" + raw
    return raw if _E164.fullmatch(raw) else ""


@dataclass(frozen=True)
class WhatsAppConfig:
    access_token: str
    phone_number_id: str
    verify_token: str
    app_secret: str
    allowed_numbers: frozenset[str]
    api_version: str = "v27.0"

    @classmethod
    def from_env(cls, env=None):
        env = os.environ if env is None else env
        token = str(env.get("WHATSAPP_ACCESS_TOKEN") or "").strip()
        phone_id = str(env.get("WHATSAPP_PHONE_NUMBER_ID") or "").strip()
        verify = str(env.get("WHATSAPP_VERIFY_TOKEN") or "").strip()
        secret = str(env.get("WHATSAPP_APP_SECRET") or "").strip()
        numbers = frozenset(
            number for number in (
                _normalise_number(item)
                for item in str(env.get("WHATSAPP_ALLOWED_NUMBERS") or "").split(",")
            ) if number
        )
        version = str(env.get("WHATSAPP_API_VERSION") or "v27.0").strip()
        if not any((token, phone_id, verify, secret, numbers)):
            return None
        if not all((token, phone_id, verify, secret, numbers)):
            raise WhatsAppConfigError(
                "WhatsApp requires access token, phone number ID, webhook verify token, "
                "app secret and at least one allowed number"
            )
        if not re.fullmatch(r"v[0-9]+\.[0-9]+", version):
            raise WhatsAppConfigError("WHATSAPP_API_VERSION must look like v27.0")
        return cls(token, phone_id, verify, secret, numbers, version)


def load_config(env=None) -> WhatsAppConfig | None:
    return WhatsAppConfig.from_env(env)


def _http_post(url: str, headers: dict, payload: dict, timeout: float = 15.0) -> dict:
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode("utf-8"),
        headers={**headers, "Content-Type": "application/json"}, method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:  # nosec B310
            value = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        raise WhatsAppError("WhatsApp API returned HTTP %d" % error.code) from None
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as error:
        raise WhatsAppError("WhatsApp request failed: %s" % type(error).__name__) from None
    if not isinstance(value, dict):
        raise WhatsAppError("WhatsApp API returned malformed JSON")
    return value


class WhatsAppIntegration:
    def __init__(self, config: WhatsAppConfig,
                 on_message: Callable[[str, str], str] | None = None,
                 api=None, queue_size: int = 256, retry_attempts: int = 2,
                 retry_backoff_s: float = 0.25, sleeper=None):
        self.config = config
        self._on_message = on_message or (lambda sender, body: "")
        self._api = api or _http_post
        self._queue: queue.Queue[tuple[str, str]] = queue.Queue(maxsize=queue_size)
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._seen: set[str] = set()
        self._seen_order: list[str] = []
        self._lock = threading.Lock()
        self.last_error = ""
        self.received_count = 0
        self.sent_count = 0
        self.failed_count = 0
        self.deduplicated_count = 0
        self.ignored_unauthorised = 0
        self.retried_count = 0
        self.retry_attempts = max(0, min(int(retry_attempts), 5))
        self.retry_backoff_s = max(0.0, float(retry_backoff_s))
        self._sleeper = sleeper or time.sleep

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(
            target=self._run, name="whatsapp-integration", daemon=True
        )
        self._thread.start()

    def verify_challenge(self, params: dict) -> str | None:
        mode = (params.get("hub.mode") or [""])[0]
        token = (params.get("hub.verify_token") or [""])[0]
        challenge = (params.get("hub.challenge") or [""])[0]
        if mode != "subscribe" or not hmac.compare_digest(token, self.config.verify_token):
            return None
        return challenge

    def verify_signature(self, raw_body: bytes, signature: str) -> bool:
        prefix = "sha256="
        if not signature.startswith(prefix):
            return False
        expected = hmac.new(
            self.config.app_secret.encode("utf-8"), raw_body, hashlib.sha256
        ).hexdigest()
        return hmac.compare_digest(expected, signature[len(prefix):])

    def accept_webhook(self, raw_body: bytes, signature: str) -> bool:
        if not self.verify_signature(raw_body, signature):
            return False
        try:
            payload = json.loads(raw_body.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return False
        if not isinstance(payload, dict) or payload.get("object") != "whatsapp_business_account":
            return False

        for entry in payload.get("entry", []):
            if not isinstance(entry, dict):
                continue
            for change in entry.get("changes", []):
                if not isinstance(change, dict):
                    continue
                value = change.get("value")
                if not isinstance(value, dict):
                    continue
                for message in value.get("messages", []):
                    if not isinstance(message, dict) or message.get("type") != "text":
                        continue
                    sender_raw = str(message.get("from") or "")
                    sender = _normalise_number(sender_raw)
                    message_id = str(message.get("id") or "")[:160]
                    text = message.get("text")
                    if not isinstance(text, dict):
                        continue
                    body = str(text.get("body") or "").strip()
                    if not sender or sender not in self.config.allowed_numbers or not message_id:
                        if sender and sender not in self.config.allowed_numbers:
                            with self._lock:
                                self.ignored_unauthorised += 1
                        continue
                    if not body or len(body) > 4000:
                        continue
                    with self._lock:
                        if message_id in self._seen:
                            self.deduplicated_count += 1
                            continue
                        try:
                            self._queue.put_nowait((sender, body))
                        except queue.Full:
                            self.last_error = "WhatsApp inbound queue full"
                            return False
                        self._seen.add(message_id)
                        self._seen_order.append(message_id)
                        self.received_count += 1
                        if len(self._seen_order) > 2048:
                            expired = self._seen_order.pop(0)
                            self._seen.discard(expired)
        return True

    def send_text(self, recipient: str, message: str) -> bool:
        number = _normalise_number(recipient)
        if number not in self.config.allowed_numbers:
            return False
        text = str(message or "").strip()
        if not text or len(text) > 4000:
            return False
        self._send(number, text)
        return True

    def notify(self, message: str) -> bool:
        text = str(message or "").strip()
        if not text or len(text) > 4000 or self._stop.is_set():
            return False
        try:
            self._queue.put_nowait(("", text))
            return True
        except queue.Full:
            return False

    def status(self) -> dict:
        with self._lock:
            return {
                "configured": True,
                "worker_running": bool(self._thread and self._thread.is_alive()),
                "allowed_recipients": len(self.config.allowed_numbers),
                "queue_depth": self._queue.qsize(),
                "last_error": self.last_error,
                "received": self.received_count,
                "sent": self.sent_count,
                "failed": self.failed_count,
                "deduplicated": self.deduplicated_count,
                "ignored_unauthorised": self.ignored_unauthorised,
                "retried": self.retried_count,
            }

    def _send(self, recipient: str, message: str) -> None:
        url = (
            "https://graph.facebook.com/" + self.config.api_version + "/"
            + self.config.phone_number_id + "/messages"
        )
        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": recipient.lstrip("+"),
            "type": "text",
            "text": {"preview_url": False, "body": message},
        }
        for attempt in range(self.retry_attempts + 1):
            try:
                self._api(
                    url, {"Authorization": "Bearer " + self.config.access_token},
                    payload, timeout=15.0,
                )
                return
            except Exception:
                if attempt >= self.retry_attempts:
                    raise
                with self._lock:
                    self.retried_count += 1
                self._sleeper(self.retry_backoff_s * (2 ** attempt))

    def _run(self) -> None:
        while not self._stop.is_set() or not self._queue.empty():
            try:
                recipient, message = self._queue.get(timeout=0.2)
            except queue.Empty:
                continue
            try:
                if recipient:
                    reply = self._on_message(recipient, message)
                    if reply:
                        self._send(recipient, str(reply)[:4000])
                        with self._lock:
                            self.sent_count += 1
                else:
                    for target in sorted(self.config.allowed_numbers):
                        try:
                            self._send(target, message)
                            with self._lock:
                                self.sent_count += 1
                        except WhatsAppError as error:
                            self.last_error = str(error)
                            with self._lock:
                                self.failed_count += 1
            except Exception as error:
                self.last_error = "WhatsApp worker error: %s" % type(error).__name__
                with self._lock:
                    self.failed_count += 1
            finally:
                self._queue.task_done()

    def close(self, timeout: float = 2.0) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=max(0.0, timeout))
