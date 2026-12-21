"""Software-side SIM800L modem helpers for VYRON-X.

These helpers parse AT command responses and model modem state without
touching hardware. They are deliberately separate from the telephony manager
so they can be tested with captured modem output. Audio gateway hardware and
live SIM800L delivery remain blocked until physical acceptance.
"""

from __future__ import annotations

import re
import time
from collections import deque
from dataclasses import dataclass, field
from enum import Enum
from typing import Callable, Optional


class ModemState(str, Enum):
    DISCONNECTED = "disconnected"
    STARTING = "starting"
    READY = "ready"
    REGISTERED = "registered"
    BUSY = "busy"
    ERROR = "error"


class RegistrationStatus(str, Enum):
    UNKNOWN = "unknown"
    NOT_REGISTERED = "not_registered"
    SEARCHING = "searching"
    REGISTERED_HOME = "registered_home"
    DENIED = "denied"
    REGISTERED_ROAMING = "registered_roaming"


_CREG = {
    0: RegistrationStatus.NOT_REGISTERED,
    1: RegistrationStatus.REGISTERED_HOME,
    2: RegistrationStatus.SEARCHING,
    3: RegistrationStatus.DENIED,
    4: RegistrationStatus.UNKNOWN,
    5: RegistrationStatus.REGISTERED_ROAMING,
}


def parse_at_lines(text: str) -> list[str]:
    return [line.strip() for line in str(text or "").splitlines() if line.strip()]


def parse_network_registration(response: str) -> RegistrationStatus:
    """Parse a +CREG or +CGREG response."""
    for line in parse_at_lines(response):
        match = re.search(r"\+C(?:G)?REG:\s*(\d+)(?:,\s*(\d+))?", line)
        if match:
            code = match.group(2) or match.group(1)
            try:
                value = int(code)
            except ValueError:
                return RegistrationStatus.UNKNOWN
            return _CREG.get(value, RegistrationStatus.UNKNOWN)
    match = re.search(r"\+CREG:\s*(\d+)", response)
    if match:
        try:
            return _CREG.get(int(match.group(1)), RegistrationStatus.UNKNOWN)
        except ValueError:
            return RegistrationStatus.UNKNOWN
    return RegistrationStatus.UNKNOWN


def parse_caller_id(line: str) -> str | None:
    match = re.search(r'\+CLIP:\s*"([^"]+)"', str(line or ""))
    return match.group(1) if match else None


def parse_dtmf(line: str) -> str | None:
    match = re.search(r"\+DTMF:\s*([0-9A-D#*])", str(line or ""))
    return match.group(1) if match else None


@dataclass
class SMSMessage:
    sender: str
    body: str
    timestamp: str = ""


def parse_sms_unsolicited(lines: list[str]) -> SMSMessage | None:
    """Parse an unsolicited +CMT message from modem output."""
    for index, line in enumerate(lines):
        match = re.search(r'\+CMT:\s*"([^"]+)"(?:,[^,]*)*,\s*"([^"]*)"', line)
        if match and index + 1 < len(lines):
            return SMSMessage(
                sender=match.group(1),
                timestamp=match.group(2),
                body=lines[index + 1],
            )
    return None


def validate_phone_number(number: str) -> bool:
    return bool(re.fullmatch(r"\+[1-9][0-9]{7,14}", str(number or "").strip()))


def validate_sms_body(body: str, max_length: int = 160) -> bool:
    text = str(body or "")
    return bool(text) and len(text) <= max_length and "\x00" not in text


@dataclass
class ATCommand:
    command: str
    timeout_s: float = 5.0
    issued_at: float = 0.0
    response: list[str] = field(default_factory=list)
    completed: bool = False
    failed: bool = False
    detail: str = ""


class ATCommandMachine:
    """Minimal stateful AT command queue with timeouts and registration tracking."""

    def __init__(self, clock: Callable[[], float] | None = None):
        self._clock = clock or time.monotonic
        self.state = ModemState.DISCONNECTED
        self.registration = RegistrationStatus.UNKNOWN
        self._queue: deque[ATCommand] = deque()
        self.current: ATCommand | None = None
        self._last_error = ""

    def connect(self) -> None:
        self.state = ModemState.STARTING
        self.enqueue("AT", timeout_s=2.0)
        self.enqueue("ATE0", timeout_s=2.0)
        self.enqueue("AT+CREG=1", timeout_s=2.0)
        self.enqueue("AT+CLIP=1", timeout_s=2.0)

    def enqueue(self, command: str, timeout_s: float = 5.0) -> None:
        self._queue.append(ATCommand(str(command).strip(), float(timeout_s)))

    def tick(self, now: float | None = None) -> list[str]:
        now = self._clock() if now is None else float(now)
        events: list[str] = []
        if self.current is None and self._queue:
            self.current = self._queue.popleft()
            self.current.issued_at = now
            events.append("command_sent:" + self.current.command)
        if self.current is not None:
            if now - self.current.issued_at > self.current.timeout_s:
                self.current.failed = True
                self.current.detail = "timeout"
                self._last_error = self.current.command + ":timeout"
                events.append("command_timeout:" + self.current.command)
                self.current = None
                if self.state not in (ModemState.REGISTERED, ModemState.READY):
                    self.state = ModemState.ERROR
        return events

    def feed(self, text: str) -> list[str]:
        if self.current is None and self._queue:
            self.current = self._queue.popleft()
            self.current.issued_at = self._clock()
        lines = parse_at_lines(text)
        events: list[str] = []
        for line in lines:
            reg = parse_network_registration(line)
            if reg != RegistrationStatus.UNKNOWN:
                self.registration = reg
                if reg in (RegistrationStatus.REGISTERED_HOME,
                           RegistrationStatus.REGISTERED_ROAMING):
                    self.state = ModemState.REGISTERED
                    events.append("network_registered:" + reg.value)
                elif reg == RegistrationStatus.DENIED:
                    self.state = ModemState.ERROR
                    events.append("network_denied")
            caller = parse_caller_id(line)
            if caller is not None:
                events.append("caller_id:" + caller)
            dtmf = parse_dtmf(line)
            if dtmf is not None:
                events.append("dtmf:" + dtmf)
            sms = parse_sms_unsolicited([line])
            if sms is not None:
                events.append("sms:" + sms.sender)
            if self.current is not None:
                self.current.response.append(line)
                if line == "OK":
                    self.current.completed = True
                    events.append("command_ok:" + self.current.command)
                    self.current = None
                    if (self.state == ModemState.STARTING
                            and self.registration == RegistrationStatus.UNKNOWN):
                        self.state = ModemState.READY
                elif line == "ERROR" or line.startswith("+CME ERROR") or line.startswith("+CMS ERROR"):
                    self.current.failed = True
                    self.current.detail = line
                    self._last_error = line
                    events.append("command_failed:" + self.current.command)
                    self.current = None
                    self.state = ModemState.ERROR
        return events

    @property
    def last_error(self) -> str:
        return self._last_error

    @property
    def pending_count(self) -> int:
        return len(self._queue) + (1 if self.current is not None else 0)

    def is_ready(self) -> bool:
        return self.state in (ModemState.READY, ModemState.REGISTERED)
