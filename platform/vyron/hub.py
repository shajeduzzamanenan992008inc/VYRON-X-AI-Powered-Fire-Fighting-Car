"""Command router: safety gate -> device link -> acknowledgement -> telemetry.

All transports (HTTP dashboard, Telegram, CLI) call Hub.submit_payload(), so
they all get the same validation, the same interlocks and the same ack shape.
"""

from __future__ import annotations

import threading
import time
import uuid
from collections import OrderedDict

from .device import DeviceLink, Telemetry, now_ms
from .protocol import Ack, Command, CommandType, ProtocolError, Reject, parse_command
from .safety import SafetyGate


class Hub:
    def __init__(self, device: DeviceLink, gate: SafetyGate | None = None, capacity: int = 200):
        self.device = device
        self.gate = gate or SafetyGate()
        self._lock = threading.RLock()
        self._changed = threading.Condition(self._lock)
        self._revision = 0
        self._events: list[dict] = []
        self._capacity = capacity
        self._seq = 0
        self._last_motion_source = ""
        # Duplicate protection for successfully executed commands. A client
        # retry with the same command_id, source, type and arguments returns
        # the original acknowledgement instead of acting twice.
        self._recent_limit = 512
        self._recent_ttl_s = 300.0
        self._recent: "OrderedDict[tuple, tuple[float, Ack]]" = OrderedDict()

    # -- telemetry ----------------------------------------------------------

    def tick(self) -> None:
        at_ms = now_ms()
        self.device.tick(at_ms)
        with self._changed:
            self._revision += 1
            self._changed.notify_all()

    def telemetry(self) -> Telemetry:
        return self.device.telemetry()

    def snapshot(self) -> dict:
        telemetry = self.device.telemetry()
        with self._lock:
            revision = self._revision
            last_seq = self._seq
        return {
            "revision": revision,
            "server_ms": now_ms(),
            "telemetry": telemetry.to_dict(),
            "safety": {
                "gate": "active",
                "estop": telemetry.estop,
                "faults": telemetry.faults,
                "critical": telemetry.to_dict()["critical"],
                "water_fire_class": "A",
            },
            "device_link": self.device.name,
            "last_event_seq": last_seq,
        }

    def wait(self, revision: int, timeout: float) -> tuple[int, dict]:
        """Block until the revision changes, or time out. Used by SSE."""
        deadline = time.monotonic() + timeout
        with self._changed:
            while self._revision <= revision:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    break
                self._changed.wait(remaining)
            return self._revision, self.snapshot()

    # -- events -------------------------------------------------------------

    @property
    def seq(self) -> int:
        with self._lock:
            return self._seq

    def events(self, after: int = 0) -> list[dict]:
        with self._lock:
            return [event for event in self._events if event["seq"] > after]

    def _record(self, kind: str, detail: str, accepted: bool = True) -> None:
        with self._lock:
            self._seq += 1
            self._events.append(
                {
                    "seq": self._seq,
                    "at_ms": now_ms(),
                    "kind": kind,
                    "detail": detail,
                    "accepted": accepted,
                }
            )
            if len(self._events) > self._capacity:
                del self._events[: len(self._events) - self._capacity]

    # -- commands -----------------------------------------------------------

    def submit_payload(self, payload, source: str = "unknown") -> Ack:
        try:
            command = parse_command(payload, source)
        except ProtocolError as error:
            telemetry = self.device.telemetry()
            command_id = ""
            if isinstance(payload, dict):
                command_id = str(payload.get("command_id") or "")
            command_id = command_id or "invalid-" + uuid.uuid4().hex[:8]
            ack = self._deny(
                command_id, source, error.reason, error.detail, telemetry,
                "PARSE_ERROR" if error.reason == Reject.UNKNOWN_COMMAND else error.reason.value,
            )
            self._record("command.rejected", "%s: %s" % (error.reason.value, error.detail), False)
            return ack
        return self.submit(command)

    def _command_key(self, command: Command) -> tuple | None:
        if not command.command_id:
            return None
        return (
            command.source,
            command.command_id,
            command.type.value,
            tuple(sorted((str(k), repr(v)) for k, v in command.args.items())),
        )

    def _recent_ack(self, key: tuple | None) -> Ack | None:
        if key is None:
            return None
        now = time.monotonic()
        with self._lock:
            while self._recent:
                oldest_key, (saved_at, _ack) = next(iter(self._recent.items()))
                if now - saved_at <= self._recent_ttl_s:
                    break
                self._recent.popitem(last=False)
            entry = self._recent.get(key)
            if entry is None:
                return None
            self._recent.move_to_end(key)
            return entry[1]

    def _remember_ack(self, key: tuple | None, ack: Ack) -> None:
        if key is None:
            return
        with self._lock:
            self._recent[key] = (time.monotonic(), ack)
            self._recent.move_to_end(key)
            while len(self._recent) > self._recent_limit:
                self._recent.popitem(last=False)

    def submit(self, command: Command) -> Ack:
        key = self._command_key(command)
        cached = self._recent_ack(key)
        if cached is not None:
            self._record(
                "command.duplicate",
                "%s %s duplicate ignored" % (command.type.value, _args_text(command)),
                True,
            )
            return cached
        telemetry = self.device.telemetry()
        decision = self.gate.authorize(command, telemetry)
        if not decision.accepted:
            ack = self._deny(
                command.command_id, command.source, Reject(decision.reason),
                decision.detail, telemetry, "REJECTED",
            )
            self._record(
                "command.rejected",
                "%s %s -> %s (%s)"
                % (command.type.value, _args_text(command), decision.reason, decision.detail),
                False,
            )
            return ack

        result = self.device.apply(command)
        ok = bool(result.get("ok"))
        reason = result.get("reason", "")
        ack = Ack(
            command_id=command.command_id,
            accepted=ok,
            reason=reason,
            detail=str(result.get("detail", "")),
            source=command.source,
            state=self.device.telemetry().state,
            safety=_safety_dict(self.device.telemetry()),
            device={"result": {k: v for k, v in result.items() if k != "ok"}},
            at_ms=now_ms(),
        )
        with self._lock:
            if ok and command.is_motion:
                self._last_motion_source = command.source
            self._revision += 1
            self._changed.notify_all()
        if ok:
            self._remember_ack(key, ack)
        self._record(
            "command.accepted" if ok else "command.failed",
            "%s %s -> %s"
            % (command.type.value, _args_text(command), result.get("detail", reason)),
            ok,
        )
        return ack

    def deadman_stop(self, source: str) -> Ack | None:
        """Stop motion when the client that asked for it disappears."""
        with self._lock:
            owns_motion = self._last_motion_source == source
        if not owns_motion:
            return None
        self._last_motion_source = ""
        return self.submit(
            Command(type=CommandType.MOTION_STOP, args={}, command_id="deadman", source=source)
        )

    def _deny(
        self,
        command_id: str,
        source: str,
        reason: Reject,
        detail: str,
        telemetry: Telemetry,
        state: str,
    ) -> Ack:
        return Ack(
            command_id=command_id or "none",
            accepted=False,
            reason=reason.value if isinstance(reason, Reject) else str(reason),
            detail=detail,
            source=source,
            state=state,
            safety=_safety_dict(telemetry),
            device={},
            at_ms=now_ms(),
        )


def _safety_dict(telemetry: Telemetry) -> dict:
    data = telemetry.to_dict()
    return {
        "estop": data["estop"],
        "faults": data["faults"],
        "fault_names": data["fault_names"],
        "critical": data["critical"],
    }


def _args_text(command: Command) -> str:
    if not command.args:
        return ""
    return "(" + ", ".join("%s=%s" % item for item in sorted(command.args.items())) + ")"
