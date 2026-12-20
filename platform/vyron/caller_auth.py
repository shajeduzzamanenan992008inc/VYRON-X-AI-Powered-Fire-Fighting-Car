"""Caller authentication for phone-based access to VYRON-X.

Caller ID is never treated as strong authentication on its own. Sensitive
operations require an authenticated session, optionally protected by a PIN.
"""

from __future__ import annotations

import hashlib
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Callable


class CallerRole(str, Enum):
    VIEWER = "viewer"
    OPERATOR = "operator"
    ADMIN = "admin"


# Permissions granted per role.
ROLE_PERMISSIONS: dict[CallerRole, frozenset[str]] = {
    CallerRole.VIEWER: frozenset({"status", "diagnostics"}),
    CallerRole.OPERATOR: frozenset({"status", "diagnostics", "motion", "pump", "nozzle", "mode"}),
    CallerRole.ADMIN: frozenset({"status", "diagnostics", "motion", "pump", "nozzle", "mode",
                                "emergency_call", "config"}),
}


@dataclass
class AuthorizedCaller:
    number: str
    label: str = ""
    role: CallerRole = CallerRole.VIEWER
    language: str = "en"
    pin: str = ""          # empty means no PIN required for this caller
    enabled: bool = True

    def permissions(self) -> frozenset[str]:
        return ROLE_PERMISSIONS.get(self.role, frozenset())

    def has(self, permission: str) -> bool:
        return permission in self.permissions()


@dataclass
class AuthSession:
    caller_number: str
    caller_label: str = ""
    role: CallerRole = CallerRole.VIEWER
    language: str = "en"
    authenticated_at_ms: int = 0
    expires_at_ms: int = 0
    pin_verified: bool = False
    failed_attempts: int = 0
    locked_until_ms: int = 0

    def is_active(self, now_ms: int) -> bool:
        return self.expires_at_ms == 0 or now_ms < self.expires_at_ms

    def has(self, permission: str) -> bool:
        return permission in ROLE_PERMISSIONS.get(self.role, frozenset())


def _hash_pin(pin: str) -> str:
    return hashlib.sha256(pin.encode()).hexdigest()


class CallerAuthenticator:
    def __init__(self, session_ttl_ms: int = 300000, max_attempts: int = 3,
                 lockout_ms: int = 60000):
        self._callers: dict[str, AuthorizedCaller] = {}
        self._sessions: dict[str, AuthSession] = {}
        self.session_ttl_ms = session_ttl_ms
        self.max_attempts = max_attempts
        self.lockout_ms = lockout_ms
        self._events: list[dict] = []

    # -- caller registry ----------------------------------------------------

    def register(self, caller: AuthorizedCaller) -> None:
        self._callers[caller.number] = caller

    def revoke(self, number: str) -> bool:
        return self._callers.pop(number, None) is not None

    def caller(self, number: str) -> AuthorizedCaller | None:
        return self._callers.get(number)

    def is_authorized_number(self, number: str) -> bool:
        caller = self._callers.get(number)
        return caller is not None and caller.enabled

    def all_callers(self) -> list[AuthorizedCaller]:
        return list(self._callers.values())

    # -- session lifecycle --------------------------------------------------

    def start_session(self, number: str, now_ms: int) -> AuthSession | None:
        caller = self._callers.get(number)
        if caller is None or not caller.enabled:
            self._record("auth.rejected", number, "unknown or disabled caller", False)
            return None
        session = AuthSession(
            caller_number=number,
            caller_label=caller.label,
            role=caller.role,
            language=caller.language,
            authenticated_at_ms=now_ms,
            expires_at_ms=now_ms + self.session_ttl_ms,
            pin_verified=(caller.pin == ""),
        )
        self._sessions[number] = session
        self._record("auth.session_started", number, caller.role.value, True)
        return session

    def end_session(self, number: str) -> None:
        self._sessions.pop(number, None)

    def session(self, number: str) -> AuthSession | None:
        return self._sessions.get(number)

    # -- PIN verification --------------------------------------------------

    def verify_pin(self, number: str, pin: str, now_ms: int) -> tuple[bool, str]:
        session = self._sessions.get(number)
        if session is None:
            return False, "no active session"
        if session.locked_until_ms and now_ms < session.locked_until_ms:
            remaining = session.locked_until_ms - now_ms
            return False, "locked for %d ms" % remaining
        caller = self._callers.get(number)
        if caller is None:
            return False, "unknown caller"
        if caller.pin == "":
            session.pin_verified = True
            return True, "no PIN required"
        if _hash_pin(pin) == _hash_pin(caller.pin):
            session.pin_verified = True
            session.failed_attempts = 0
            self._record("auth.pin_ok", number, "", True)
            return True, "PIN accepted"
        session.failed_attempts += 1
        if session.failed_attempts >= self.max_attempts:
            session.locked_until_ms = now_ms + self.lockout_ms
            self._record("auth.lockout", number, "too many failed PIN attempts", False)
            return False, "locked after %d failed attempts" % session.failed_attempts
        self._record("auth.pin_failed", number, "attempt %d" % session.failed_attempts, False)
        return False, "incorrect PIN (%d/%d)" % (session.failed_attempts, self.max_attempts)

    def is_authenticated(self, number: str, now_ms: int, permission: str = "") -> bool:
        session = self._sessions.get(number)
        if session is None or not session.is_active(now_ms):
            return False
        if not session.pin_verified:
            caller = self._callers.get(number)
            if caller and caller.pin != "":
                return False
        if permission and not session.has(permission):
            return False
        return True

    # -- events ------------------------------------------------------------

    def events(self) -> list[dict]:
        return list(self._events)

    def _record(self, kind: str, number: str, detail: str, accepted: bool) -> None:
        self._events.append({
            "at_ms": int(time.monotonic() * 1000),
            "kind": kind,
            "number": number,
            "detail": detail,
            "accepted": accepted,
        })
