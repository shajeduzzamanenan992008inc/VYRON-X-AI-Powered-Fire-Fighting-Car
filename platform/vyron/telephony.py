"""Telephone call management for VYRON-X.

This module models incoming and outgoing calls, including call states,
authorisation, timeouts and outcomes. It does not touch the modem directly;
a TelephonyBackend (GSM, SIP, ...) performs the actual dialling. The manager
drives the backend through a small interface so tests can use a fake.
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Callable, Optional, Protocol

from .caller_auth import CallerAuthenticator
from .device import Telemetry
from .languages import DTMF_LANGUAGE_MENU, LanguageRegistry


class CallDirection(str, Enum):
    INCOMING = "incoming"
    OUTGOING = "outgoing"


class CallState(str, Enum):
    IDLE = "IDLE"
    RINGING = "RINGING"
    AUTHENTICATING = "AUTHENTICATING"
    ANSWERING = "ANSWERING"
    CONNECTING_AUDIO = "CONNECTING_AUDIO"
    DETECTING_LANGUAGE = "DETECTING_LANGUAGE"
    LISTENING = "LISTENING"
    THINKING = "THINKING"
    SPEAKING = "SPEAKING"
    WAITING_FOR_USER = "WAITING_FOR_USER"
    ACTIVE = "ACTIVE"
    DEGRADED = "DEGRADED"
    HANGING_UP = "HANGING_UP"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


class CallOutcome(str, Enum):
    COMPLETED = "completed"
    NO_ANSWER = "no_answer"
    BUSY = "busy"
    REJECTED = "rejected"
    FAILED = "failed"
    TIMEOUT = "timeout"
    UNAUTHORIZED = "unauthorized"


class CallSeverity(str, Enum):
    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"


@dataclass
class CallSession:
    call_id: str
    direction: CallDirection
    number: str
    started_ms: int
    state: CallState = CallState.IDLE
    caller_label: str = ""
    language: str = ""
    auth_verified: bool = False
    outcome: CallOutcome | None = None
    reason: str = ""
    ended_ms: int = 0
    duration_ms: int = 0
    attempts: int = 1
    event_id: str = ""


@dataclass
class TelephonyConfig:
    auto_answer: bool = False
    manual_answer: bool = True
    max_call_duration_ms: int = 300000
    ring_timeout_ms: int = 30000
    silence_timeout_ms: int = 15000
    call_cooldown_ms: int = 60000
    max_attempts: int = 3
    retry_interval_ms: int = 30000
    emergency_priority: bool = True
    working_hours_only: bool = False
    working_hours_start: int = 8   # hour
    working_hours_end: int = 22    # hour
    default_language: str = "en"


class TelephonyBackend(Protocol):
    def dial(self, number: str) -> bool: ...
    def answer(self) -> bool: ...
    def hangup(self) -> bool: ...
    def is_ringing(self) -> bool: ...
    def is_in_call(self) -> bool: ...
    def caller_id(self) -> str: ...


class TelephonyManager:
    def __init__(self, config: TelephonyConfig | None = None,
                 auth: CallerAuthenticator | None = None,
                 languages: LanguageRegistry | None = None,
                 backend: TelephonyBackend | None = None,
                 telemetry_provider: Callable[[], Telemetry] | None = None,
                 now_ms_fn: Callable[[], int] | None = None):
        self.config = config or TelephonyConfig()
        self.auth = auth or CallerAuthenticator()
        self.languages = languages or LanguageRegistry()
        self.backend = backend
        self.telemetry_provider = telemetry_provider or (lambda: Telemetry())
        self._now = now_ms_fn or (lambda: int(time.monotonic() * 1000))
        self._calls: list[CallSession] = []
        self._active: CallSession | None = None
        self._events: list[dict] = []
        self._cooldowns: dict[str, int] = {}   # number -> last call ms
        self._handled_rings: set[str] = set()
        self._outgoing_queue: list[dict] = []

    # -- time --------------------------------------------------------------

    def now(self) -> int:
        return self._now()

    # -- incoming calls ----------------------------------------------------

    def on_ring(self, caller_number: str = "") -> CallSession | None:
        """Called when the modem reports an incoming ring."""
        number = caller_number or (self.backend.caller_id() if self.backend else "")
        # Dedup: ignore repeated ring events for the same active call.
        if self._active and self._active.direction == CallDirection.INCOMING \
                and self._active.state in (CallState.RINGING, CallState.AUTHENTICATING,
                                           CallState.ANSWERING, CallState.ACTIVE):
            return self._active
        # Authorisation check.
        authorized = self.auth.is_authorized_number(number)
        call = CallSession(
            call_id="in-" + str(len(self._calls) + 1),
            direction=CallDirection.INCOMING,
            number=number,
            started_ms=self.now(),
            state=CallState.RINGING,
            caller_label=(self.auth.caller(number).label if self.auth.caller(number) else ""),
        )
        self._calls.append(call)
        if not authorized:
            call.state = CallState.FAILED
            call.outcome = CallOutcome.UNAUTHORIZED
            call.reason = "caller not authorised"
            call.ended_ms = self.now()
            self._record("call.incoming_rejected", number, "unauthorised", False)
            # Reject the call at the backend if possible.
            if self.backend:
                try:
                    self.backend.hangup()
                except Exception:  # nosec B110
                    pass
            return call
        self._active = call
        self._record("call.incoming_ring", number, "authorised", True)
        # Auto-answer if configured.
        if self.config.auto_answer and not self.config.manual_answer:
            self.answer_incoming(call)
        return call

    def answer_incoming(self, call: CallSession | None = None) -> bool:
        call = call or self._active
        if call is None or call.direction != CallDirection.INCOMING:
            return False
        if call.state not in (CallState.RINGING, CallState.AUTHENTICATING):
            return False
        if self.backend is None:
            call.state = CallState.FAILED
            call.outcome = CallOutcome.FAILED
            call.reason = "telephony backend is not configured"
            self._finish(call)
            return False
        call.state = CallState.ANSWERING
        try:
            ok = bool(self.backend.answer())
        except Exception:
            ok = False
        if not ok:
            call.state = CallState.FAILED
            call.outcome = CallOutcome.FAILED
            call.reason = "modem did not answer"
            self._finish(call)
            return False
        call.state = CallState.CONNECTING_AUDIO
        session = self.auth.start_session(call.number, self.now())
        if session is not None:
            call.auth_verified = session.pin_verified
            call.caller_label = session.caller_label or call.caller_label
            call.language = session.language or self.config.default_language
        if call.auth_verified:
            call.state = CallState.DETECTING_LANGUAGE
        else:
            call.state = CallState.AUTHENTICATING
        self._record("call.answered", call.number, call.state.value, True)
        return True

    def reject_incoming(self, call: CallSession | None = None) -> bool:
        call = call or self._active
        if call is None or self.backend is None:
            return False
        call.state = CallState.HANGING_UP
        try:
            ok = bool(self.backend.hangup())
        except Exception:
            ok = False
        if not ok:
            call.state = CallState.DEGRADED
            call.reason = "backend failed to reject incoming call"
            self._record("call.reject_failed", call.number, call.reason, False)
            return False
        call.outcome = CallOutcome.REJECTED
        call.reason = "rejected by operator"
        self._finish(call)
        return True

    def verify_caller_pin(self, pin: str) -> tuple[bool, str]:
        if self._active is None:
            return False, "no active call"
        ok, detail = self.auth.verify_pin(self._active.number, pin, self.now())
        if ok:
            self._active.auth_verified = True
            self._active.state = CallState.DETECTING_LANGUAGE
            caller = self.auth.caller(self._active.number)
            if caller:
                self._active.language = caller.language
        return ok, detail

    def set_call_language(self, code: str) -> None:
        if self._active is not None:
            self._active.language = code

    def handle_dtmf(self, digit: str) -> tuple[bool, str]:
        """Map a keypad digit to the language menu. Never maps to a motion command."""
        key = str(digit or "").strip()
        if self._active is None:
            return False, "no active call"
        if len(key) != 1 or key not in "0123456789*#":
            return False, "invalid DTMF digit"
        if key in ("*", "#"):
            self._record("call.dtmf_ignored", self._active.number, key, True)
            return False, "DTMF %s has no language mapping" % key
        if self._active.direction == CallDirection.INCOMING and not self._active.auth_verified:
            self._record("call.dtmf_rejected", self._active.number, "PIN not verified", False)
            return False, "caller PIN is not verified"
        code = DTMF_LANGUAGE_MENU.get(key)
        if not code or self.languages.get(code) is None:
            return False, "unsupported DTMF language selection"
        self._active.language = code
        self._record("call.dtmf_language", self._active.number, code, True)
        return True, code

    # -- outgoing calls ----------------------------------------------------

    def request_outgoing(self, number: str, reason: str, severity: CallSeverity = CallSeverity.WARNING,
                        event_id: str = "", language: str = "") -> CallSession | None:
        # Fail closed: without a physical/provider backend there is no call.
        if self.backend is None:
            self._record("call.backend_unavailable", number, "no telephony backend is configured", False)
            return None
        if not re.fullmatch(r"\+[1-9][0-9]{7,14}", number or ""):
            self._record("call.invalid_number", number, "number must be E.164", False)
            return None
        if event_id:
            for existing in self._calls:
                if existing.event_id == event_id and existing.direction == CallDirection.OUTGOING:
                    self._record("call.duplicate_suppressed", number, event_id, True)
                    return None
        if self._active is not None:
            self._record("call.busy", number, "another call is active", False)
            return None
        now = self.now()
        if number in self._cooldowns and now - self._cooldowns[number] < self.config.call_cooldown_ms:
            self._record("call.cooldown", number, "cooldown active", False)
            return None
        if self.config.working_hours_only and severity != CallSeverity.CRITICAL:
            import datetime
            hour = datetime.datetime.now().hour
            if not (self.config.working_hours_start <= hour < self.config.working_hours_end):
                self._record("call.outside_hours", number, "outside working hours", False)
                return None
        call = CallSession(
            call_id="out-" + str(len(self._calls) + 1),
            direction=CallDirection.OUTGOING,
            number=number,
            started_ms=now,
            state=CallState.RINGING,
            language=language or self.config.default_language,
            event_id=event_id,
            reason=reason,
        )
        self._calls.append(call)
        try:
            ok = bool(self.backend.dial(number))
        except Exception:
            ok = False
        if not ok:
            call.state = CallState.FAILED
            call.outcome = CallOutcome.FAILED
            call.reason = "dial failed"
            self._finish(call)
            return None
        self._active = call
        self._cooldowns[number] = now
        self._record("call.outgoing_started", number, reason, True)
        return call

    def mark_answered(self, call: CallSession | None = None) -> None:
        call = call or self._active
        if call is None:
            return
        call.state = CallState.CONNECTING_AUDIO

    def mark_busy(self, call: CallSession | None = None) -> None:
        call = call or self._active
        if call is None:
            return
        call.state = CallState.FAILED
        call.outcome = CallOutcome.BUSY
        call.reason = "busy"
        self._finish(call)

    def mark_no_answer(self, call: CallSession | None = None) -> None:
        call = call or self._active
        if call is None:
            return
        call.state = CallState.FAILED
        call.outcome = CallOutcome.NO_ANSWER
        call.reason = "no answer"
        self._finish(call)

    # -- hangup / finish ---------------------------------------------------

    def hangup(self, call: CallSession | None = None) -> bool:
        call = call or self._active
        if call is None or self.backend is None:
            self._record("call.hangup_unavailable", call.number if call else "",
                         "no active call or no telephony backend", False)
            return False
        call.state = CallState.HANGING_UP
        try:
            ok = bool(self.backend.hangup())
        except Exception:
            ok = False
        if not ok:
            call.state = CallState.DEGRADED
            call.reason = "backend failed to hang up"
            self._record("call.hangup_failed", call.number, call.reason, False)
            return False
        if call.outcome is None:
            call.outcome = CallOutcome.COMPLETED
        self._finish(call)
        return True

    def _finish(self, call: CallSession) -> None:
        call.ended_ms = self.now()
        call.duration_ms = max(0, call.ended_ms - call.started_ms)
        if call.outcome == CallOutcome.COMPLETED:
            call.state = CallState.COMPLETED
        else:
            call.state = CallState.FAILED
        if self._active is call:
            self._active = None
        self._record("call.finished", call.number, "%s %s" % (call.outcome, call.reason), call.outcome == CallOutcome.COMPLETED)

    # -- update / timeouts -------------------------------------------------

    def update(self) -> None:
        now = self.now()
        call = self._active
        if call is None:
            return
        # Ring timeout applies to both inbound and outbound calls.
        if call.state == CallState.RINGING:
            if now - call.started_ms >= self.config.ring_timeout_ms:
                self.mark_no_answer(call)
                return
            if call.direction == CallDirection.INCOMING and self.backend:
                try:
                    if not self.backend.is_ringing() and not self.backend.is_in_call():
                        self.mark_no_answer(call)
                        return
                except Exception:
                    call.state = CallState.DEGRADED
                    call.reason = "telephony backend status unavailable"
                    return

        # Translate unsolicited SIM800L errors and remote hangup notifications.
        if self.backend:
            try:
                pop_error = getattr(self.backend, "pop_call_error", None)
                error = pop_error() if callable(pop_error) else None
                if error:
                    call.state = CallState.FAILED
                    call.outcome = CallOutcome.FAILED
                    call.reason = str(error)
                    self._finish(call)
                    return
                pop_end = getattr(self.backend, "pop_call_end", None)
                if callable(pop_end) and pop_end():
                    call.outcome = CallOutcome.COMPLETED
                    call.reason = "remote party ended the call"
                    self._finish(call)
                    return
            except Exception:
                call.state = CallState.DEGRADED
                call.reason = "telephony event channel unavailable"
                return

        # Max call duration.
        if call.state in (CallState.ACTIVE, CallState.LISTENING, CallState.SPEAKING,
                          CallState.WAITING_FOR_USER, CallState.DETECTING_LANGUAGE,
                          CallState.CONNECTING_AUDIO):
            if now - call.started_ms >= self.config.max_call_duration_ms:
                call.reason = "max duration reached"
                self.hangup(call)
                return
        # Backend state sync.
        if self.backend:
            try:
                if call.direction == CallDirection.INCOMING and call.state == CallState.RINGING:
                    if not self.backend.is_ringing():
                        # ring stopped without answer -> missed
                        pass
                if self.backend.is_in_call():
                    if call.direction == CallDirection.OUTGOING and call.state in (
                        CallState.RINGING, CallState.CONNECTING_AUDIO
                    ):
                        call.state = CallState.ACTIVE
                    elif call.direction == CallDirection.INCOMING and call.auth_verified and call.state in (
                        CallState.CONNECTING_AUDIO, CallState.DETECTING_LANGUAGE
                    ):
                        call.state = CallState.ACTIVE
            except Exception:
                call.state = CallState.DEGRADED

    # -- queries -----------------------------------------------------------

    def active_call(self) -> CallSession | None:
        return self._active

    def calls(self) -> list[CallSession]:
        return list(self._calls)

    def events(self) -> list[dict]:
        return list(self._events)

    def status(self) -> dict:
        active = self._active
        return {
            "state": active.state.value if active else CallState.IDLE.value,
            "direction": active.direction.value if active else None,
            "number": active.number if active else "",
            "language": active.language if active else "",
            "auth_verified": active.auth_verified if active else False,
            "duration_ms": (self.now() - active.started_ms) if active else 0,
            "total_calls": len(self._calls),
            "backend_available": self.backend is not None,
        }

    def _record(self, kind: str, number: str, detail: str, accepted: bool) -> None:
        self._events.append({
            "at_ms": self.now(),
            "kind": kind,
            "number": number,
            "detail": detail,
            "accepted": accepted,
        })
