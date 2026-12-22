"""Authenticated dashboard management for the server-side project .env.

Secrets are written atomically with owner-only permissions. The API exposes
configured flags and safe non-secret settings only; secret values are never
read back to the browser.
"""
from __future__ import annotations

import hashlib
import os
import re
import shlex
import subprocess  # nosec B404
import tempfile
import threading
from pathlib import Path
from urllib.parse import urlsplit


class SettingsError(ValueError):
    pass


SECRET_KEYS = {
    "OPENAI_API_KEY", "GOOGLE_AI_API_KEY", "VYRON_TELEGRAM_TOKEN",
    "WHATSAPP_ACCESS_TOKEN", "WHATSAPP_VERIFY_TOKEN", "WHATSAPP_APP_SECRET",
    "VYRON_CALLER_PIN", "VYRON_CAMERA_URL", "SUPABASE_SECRET_KEY",
    "VYRON_DEVICE_WIFI_PASSWORD",
}
ALLOWED_KEYS = {
    "VYRON_AI_PROVIDER", "VYRON_AI_MODEL", "VYRON_AI_TIMEOUT_SECONDS",
    "VYRON_STT_MODEL", "OPENAI_API_KEY", "GOOGLE_AI_API_KEY",
    "VYRON_TELEGRAM_TOKEN", "VYRON_TELEGRAM_CHAT_IDS",
    "WHATSAPP_ACCESS_TOKEN", "WHATSAPP_PHONE_NUMBER_ID",
    "WHATSAPP_VERIFY_TOKEN", "WHATSAPP_APP_SECRET",
    "WHATSAPP_ALLOWED_NUMBERS", "WHATSAPP_API_VERSION",
    "VYRON_CAMERA_URL", "VYRON_FFMPEG_PATH", "VYRON_MEDIA_DIR",
    "VYRON_VIDEO_SEGMENT_SECONDS",
    "VYRON_DEVICE_WIFI_SSID", "VYRON_DEVICE_WIFI_PASSWORD",
    "SUPABASE_URL", "SUPABASE_SECRET_KEY", "VYRON_SUPABASE_TABLE",
    "VYRON_SUPABASE_MEDIA_BUCKET",
    "VYRON_CALLER_ALLOWLIST", "VYRON_CALLER_ROLE",
    "VYRON_CALLER_LANGUAGE", "VYRON_CALLER_PIN",
    "VYRON_ENABLE_EMERGENCY_CALLS", "VYRON_EMERGENCY_CONTACTS",
    "VYRON_EMERGENCY_LANGUAGE",
}
E164_RE = re.compile(r"^\+[1-9][0-9]{7,14}$")
MODEL_RE = re.compile(r"^[A-Za-z0-9._/-]{1,120}$")


def _quote_env(value: str) -> str:
    return shlex.quote(value)


def _secure_temporary_file(path: str, fd: int) -> None:
    if os.name != "nt":
        os.fchmod(fd, 0o600)
        return

    username = os.environ.get("USERNAME")
    if not username:
        try:
            username = os.getlogin()
        except OSError:
            username = Path.home().name
    domain = os.environ.get("USERDOMAIN", "")
    account = domain + "\\" + username if domain else username
    try:
        # nosemgrep: python.lang.security.audit.dangerous-subprocess-use-tainted-env-args.dangerous-subprocess-use-tainted-env-args
        # Fixed argument list with shell=False; account is the local OS user, not network input.
        result = subprocess.run(  # nosec B603 B607
            ["icacls", path, "/inheritance:r", "/grant:r", account + ":(F)"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
    except OSError:
        raise SettingsError("Windows ACL utility unavailable; refusing to write secrets") from None
    if result.returncode != 0:
        raise SettingsError("could not restrict settings file permissions")


def _validate(key: str, value) -> str:
    if key not in ALLOWED_KEYS:
        raise SettingsError("setting is not editable")
    if isinstance(value, bool):
        text = "true" if value else "false"
    elif isinstance(value, (str, int, float)):
        text = str(value)
    else:
        raise SettingsError("setting values must be strings, numbers or booleans")
    if len(text) > 4096 or any(ord(ch) < 32 or ord(ch) == 127 for ch in text):
        raise SettingsError("setting is too long or contains control characters")
    if key == "VYRON_AI_PROVIDER" and text not in ("auto", "openai", "gemini"):
        raise SettingsError("AI provider must be auto, openai or gemini")
    if key in ("VYRON_AI_MODEL", "VYRON_STT_MODEL") and text and not MODEL_RE.fullmatch(text):
        raise SettingsError("model identifier contains unsupported characters")
    if key == "VYRON_AI_TIMEOUT_SECONDS":
        try:
            seconds = float(text)
        except ValueError:
            raise SettingsError("AI timeout must be numeric") from None
        if not 3 <= seconds <= 120:
            raise SettingsError("AI timeout must be between 3 and 120 seconds")
    if key == "VYRON_CALLER_ROLE" and text not in ("viewer", "operator", "admin"):
        raise SettingsError("caller role must be viewer, operator or admin")
    if key in ("VYRON_CALLER_LANGUAGE", "VYRON_EMERGENCY_LANGUAGE") and text:
        if not re.fullmatch(r"[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8})?", text):
            raise SettingsError("language must be a short language code")
    if key == "WHATSAPP_API_VERSION" and not re.fullmatch(r"v[0-9]+\.[0-9]+", text):
        raise SettingsError("WhatsApp API version must look like v27.0")
    if key == "VYRON_VIDEO_SEGMENT_SECONDS":
        try:
            segment = int(text)
        except ValueError:
            raise SettingsError("video segment must be an integer") from None
        if not 10 <= segment <= 3600:
            raise SettingsError("video segment must be between 10 and 3600 seconds")
    if key == "VYRON_ENABLE_EMERGENCY_CALLS" and text.lower() in ("true", "1", "yes"):
        raise SettingsError("automatic emergency calls stay disabled until a verified modem audio gateway exists")
    if key == "VYRON_ENABLE_EMERGENCY_CALLS" and text.lower() not in ("false", "0", "no"):
        raise SettingsError("emergency calling must remain disabled in this prototype")
    if key == "VYRON_TELEGRAM_CHAT_IDS" and text:
        ids = [part.strip() for part in text.split(",")]
        if any(not re.fullmatch(r"-?[0-9]{1,20}", part) for part in ids):
            raise SettingsError("Telegram chat IDs must be comma-separated integers")
    if key in ("VYRON_CALLER_ALLOWLIST", "VYRON_EMERGENCY_CONTACTS", "WHATSAPP_ALLOWED_NUMBERS"):
        numbers = [part.strip() for part in text.split(",") if part.strip()]
        if any(not E164_RE.fullmatch(number) for number in numbers):
            raise SettingsError("phone numbers must be E.164 values starting with +")
    if key == "VYRON_DEVICE_WIFI_SSID" and not (1 <= len(text) <= 32):
        raise SettingsError("Wi-Fi SSID must be 1..32 characters")
    if key == "VYRON_DEVICE_WIFI_PASSWORD" and not (8 <= len(text) <= 63):
        raise SettingsError("Wi-Fi password must be 8..63 characters")
    if key == "VYRON_CAMERA_URL" and text:
        parsed = urlsplit(text)
        if parsed.scheme not in ("rtsp", "rtsps", "http", "https") or not parsed.hostname:
            raise SettingsError("camera URL must be RTSP(S) or HTTP(S)")
    if key == "SUPABASE_URL" and text and not text.startswith("https://"):
        raise SettingsError("Supabase URL must use HTTPS")
    if key == "SUPABASE_SECRET_KEY" and text:
        if text.startswith(("sb_publishable_", "sb_anon_")):
            raise SettingsError("Supabase anon/publishable keys cannot write the private archive")
        if not text.startswith(("sb_secret_", "eyJ")):
            raise SettingsError("use a Supabase Secret key or legacy service_role JWT")
    if key == "VYRON_SUPABASE_TABLE" and text and not re.fullmatch(r"[a-z][a-z0-9_]{0,62}", text):
        raise SettingsError("Supabase table name is invalid")
    if key == "VYRON_SUPABASE_MEDIA_BUCKET" and text and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,62}", text):
        raise SettingsError("Supabase media bucket name is invalid")
    return text


class SettingsStore:
    def __init__(self, path: str | Path | None = None):
        default_path = Path(__file__).resolve().parents[2] / ".env"
        self.path = Path(path or default_path).expanduser().resolve()
        self._lock = threading.RLock()
        self._restart_required = False
        self._replaced_at: dict[str, int] = {}

    def _read_lines(self) -> list[str]:
        if not self.path.is_file():
            return []
        return self.path.read_text(encoding="utf-8").splitlines()

    def _read_values(self) -> dict[str, str]:
        values = {}
        for raw in self._read_lines():
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith("export "):
                line = line[7:].lstrip()
            key, separator, value = line.partition("=")
            key = key.strip()
            if not separator or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key):
                continue
            value = value.strip()
            if value.startswith(("'", '"')):
                try:
                    parts = shlex.split(value, comments=False, posix=True)
                except ValueError:
                    continue
                if len(parts) != 1:
                    continue
                value = parts[0]
            values[key] = value
        return values

    def status(self) -> dict:
        with self._lock:
            values = self._read_values()
            configured = {
                key: bool(values.get(key) and not values[key].startswith("CHANGE_ME"))
                for key in sorted(ALLOWED_KEYS)
            }
            safe_values = {
                key: values.get(key, "")
                for key in (
                    "VYRON_AI_PROVIDER", "VYRON_AI_MODEL", "VYRON_STT_MODEL",
                    "VYRON_DEVICE_WIFI_SSID", "VYRON_CALLER_ROLE", "VYRON_CALLER_LANGUAGE",
                    "VYRON_EMERGENCY_LANGUAGE", "VYRON_ENABLE_EMERGENCY_CALLS",
                    "VYRON_EMERGENCY_CONTACTS", "VYRON_CALLER_ALLOWLIST",
                    "VYRON_TELEGRAM_CHAT_IDS", "WHATSAPP_API_VERSION",
                    "WHATSAPP_PHONE_NUMBER_ID", "WHATSAPP_ALLOWED_NUMBERS",
                    "SUPABASE_URL", "VYRON_SUPABASE_TABLE",
                    "VYRON_SUPABASE_MEDIA_BUCKET", "VYRON_FFMPEG_PATH",
                    "VYRON_MEDIA_DIR", "VYRON_VIDEO_SEGMENT_SECONDS",
                )
            }
            return {
                "configured": configured,
                "values": safe_values,
                "restart_required": self._restart_required,
                "secrets_are_hidden": True,
                "rotation_supported": True,
                "secret_versions": self._secret_versions(values),
                "replaced_at_ms": dict(self._replaced_at),
            }

    @staticmethod
    def _fingerprint(key: str, value: str) -> str:
        """Short keyed-ish fingerprint for rotation display; never the value."""
        if not value:
            return ""
        return hashlib.sha256((key + "\x00" + value).encode("utf-8")).hexdigest()[:12]

    def _secret_versions(self, values: dict[str, str] | None = None) -> dict[str, str]:
        values = self._read_values() if values is None else values
        return {
            key: self._fingerprint(key, values.get(key, ""))
            for key in sorted(SECRET_KEYS)
            if values.get(key) and not values[key].startswith("CHANGE_ME")
        }

    def secret_epoch(self) -> str:
        """Digest of current secret values; changes when any secret changes."""
        with self._lock:
            values = self._read_values()
            joined = "\n".join(
                key + "=" + values.get(key, "") for key in sorted(SECRET_KEYS)
            )
            return hashlib.sha256(joined.encode("utf-8")).hexdigest()

    def save(self, updates: dict) -> dict:
        if not isinstance(updates, dict) or not updates:
            raise SettingsError("provide at least one setting")
        cleaned = {
            key: _validate(key, value)
            for key, value in updates.items()
        }
        with self._lock:
            old_lines = self._read_lines()
            pending = dict(cleaned)
            output = []
            for raw in old_lines:
                candidate = raw.strip()
                if candidate.startswith("export "):
                    candidate = candidate[7:].lstrip()
                key, separator, _ = candidate.partition("=")
                key = key.strip()
                if separator and key in pending:
                    output.append(key + "=" + _quote_env(pending.pop(key)))
                else:
                    output.append(raw)
            for key, value in pending.items():
                output.append(key + "=" + _quote_env(value))

            self.path.parent.mkdir(parents=True, exist_ok=True)
            fd, temporary = tempfile.mkstemp(prefix=".vyron-env-", dir=str(self.path.parent))
            try:
                _secure_temporary_file(temporary, fd)
                with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
                    stream.write("\n".join(output).rstrip() + "\n")
                    stream.flush()
                    os.fsync(stream.fileno())
                os.replace(temporary, self.path)
                for key, value in cleaned.items():
                    os.environ[key] = value
                    if key in SECRET_KEYS:
                        self._replaced_at[key] = int(__import__("time").time() * 1000)
                self._restart_required = True
            except Exception:
                try:
                    os.close(fd)
                except OSError:
                    pass
                try:
                    os.unlink(temporary)
                except OSError:
                    pass
                raise
            return self.status()
