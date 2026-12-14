"""VYRON-X typed command protocol.

This module is the only definition of what a remote client may ask the
vehicle to do. It is an allowlist: an unknown type, an unknown argument or an
out-of-range value is rejected with a machine-readable reason, never ignored
and never "fixed up".

It performs no hardware access and no safety decision. Safety lives in
vyron.safety.
"""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable


# --------------------------------------------------------------------------- #
# Command allowlist
# --------------------------------------------------------------------------- #


class CommandType(str, Enum):
    MOTION_FORWARD = "motion.forward"
    MOTION_BACKWARD = "motion.backward"
    MOTION_LEFT = "motion.left"
    MOTION_RIGHT = "motion.right"
    MOTION_STOP = "motion.stop"
    ESTOP = "safety.estop"
    RESET = "safety.reset"
    PUMP_ON = "pump.on"
    PUMP_OFF = "pump.off"
    NOZZLE_SET = "nozzle.set"
    MODE_SET = "mode.set"
    DIAGNOSTICS = "system.diagnostics"


MOTION_TYPES = frozenset(
    {
        CommandType.MOTION_FORWARD,
        CommandType.MOTION_BACKWARD,
        CommandType.MOTION_LEFT,
        CommandType.MOTION_RIGHT,
    }
)

# Safe-direction commands are accepted even in an emergency: stopping is
# always permitted.
ALWAYS_SAFE_TYPES = frozenset(
    {CommandType.MOTION_STOP, CommandType.PUMP_OFF, CommandType.ESTOP}
)


class Reject(str, Enum):
    UNKNOWN_COMMAND = "UNKNOWN_COMMAND"
    MALFORMED = "MALFORMED"
    OUT_OF_RANGE = "OUT_OF_RANGE"
    UNAUTHORIZED = "UNAUTHORIZED"
    ESTOP_ACTIVE = "ESTOP_ACTIVE"
    SAFETY_INTERLOCK = "SAFETY_INTERLOCK"
    PUMP_BLOCKED = "PUMP_BLOCKED"
    NOT_IMPLEMENTED = "NOT_IMPLEMENTED"
    DEVICE_ERROR = "DEVICE_ERROR"


class ProtocolError(ValueError):
    def __init__(self, reason: Reject, detail: str) -> None:
        super().__init__(detail)
        self.reason = reason
        self.detail = detail


# --------------------------------------------------------------------------- #
# Limits (mirror src/config/FeatureConfig.h)
# --------------------------------------------------------------------------- #

SPEED_MIN, SPEED_MAX, SPEED_DEFAULT = 0, 100, 60
NOZZLE_MIN_ANGLE, NOZZLE_MAX_ANGLE = 50, 110  # cfg::SERVO_MIN_ANGLE/MAX_ANGLE
MODES = ("manual", "assisted", "autonomous")


@dataclass(frozen=True)
class Command:
    type: CommandType
    args: dict = field(default_factory=dict)
    command_id: str = ""
    issued_ms: int = 0
    source: str = "unknown"

    @property
    def is_motion(self) -> bool:
        return self.type in MOTION_TYPES

    def to_dict(self) -> dict:
        return {
            "type": self.type.value,
            "args": dict(self.args),
            "command_id": self.command_id,
            "issued_ms": self.issued_ms,
            "source": self.source,
        }


# --------------------------------------------------------------------------- #
# Argument validation
# --------------------------------------------------------------------------- #


def _int_arg(args: dict, key: str, lo: int, hi: int, default: int | None = None) -> int:
    value = args.get(key, default)
    if value is None:
        raise ProtocolError(Reject.MALFORMED, "missing arg: %s" % key)
    if isinstance(value, bool) or not isinstance(value, int):
        raise ProtocolError(Reject.MALFORMED, "%s must be an integer" % key)
    if not lo <= value <= hi:
        raise ProtocolError(
            Reject.OUT_OF_RANGE, "%s=%d is outside %d..%d" % (key, value, lo, hi)
        )
    return value


def _motion(args: dict) -> dict:
    return {"speed": _int_arg(args, "speed", SPEED_MIN, SPEED_MAX, SPEED_DEFAULT)}


def _nozzle(args: dict) -> dict:
    return {"angle": _int_arg(args, "angle", NOZZLE_MIN_ANGLE, NOZZLE_MAX_ANGLE)}


def _mode(args: dict) -> dict:
    value = args.get("mode")
    if not isinstance(value, str):
        raise ProtocolError(Reject.MALFORMED, "mode must be a string")
    if value not in MODES:
        raise ProtocolError(
            Reject.OUT_OF_RANGE, "mode %r is not one of %s" % (value, ", ".join(MODES))
        )
    return {"mode": value}


def _no_args(args: dict) -> dict:
    return {}


_ALLOWED_ARGS: dict[CommandType, frozenset[str]] = {
    CommandType.MOTION_FORWARD: frozenset({"speed"}),
    CommandType.MOTION_BACKWARD: frozenset({"speed"}),
    CommandType.MOTION_LEFT: frozenset({"speed"}),
    CommandType.MOTION_RIGHT: frozenset({"speed"}),
    CommandType.MOTION_STOP: frozenset(),
    CommandType.ESTOP: frozenset(),
    CommandType.RESET: frozenset(),
    CommandType.PUMP_ON: frozenset(),
    CommandType.PUMP_OFF: frozenset(),
    CommandType.NOZZLE_SET: frozenset({"angle"}),
    CommandType.MODE_SET: frozenset({"mode"}),
    CommandType.DIAGNOSTICS: frozenset(),
}

_VALIDATORS: dict[CommandType, Callable[[dict], dict]] = {
    CommandType.MOTION_FORWARD: _motion,
    CommandType.MOTION_BACKWARD: _motion,
    CommandType.MOTION_LEFT: _motion,
    CommandType.MOTION_RIGHT: _motion,
    CommandType.MOTION_STOP: _no_args,
    CommandType.ESTOP: _no_args,
    CommandType.RESET: _no_args,
    CommandType.PUMP_ON: _no_args,
    CommandType.PUMP_OFF: _no_args,
    CommandType.NOZZLE_SET: _nozzle,
    CommandType.MODE_SET: _mode,
    CommandType.DIAGNOSTICS: _no_args,
}


def now_ms() -> int:
    return int(time.monotonic() * 1000)


def parse_command(payload: Any, source: str = "unknown") -> Command:
    """Validate a client payload. Raises ProtocolError on anything unexpected."""
    if not isinstance(payload, dict):
        raise ProtocolError(Reject.MALFORMED, "payload must be a JSON object")

    raw_type = payload.get("type")
    try:
        command_type = CommandType(raw_type)
    except (ValueError, TypeError):
        raise ProtocolError(Reject.UNKNOWN_COMMAND, "unknown command: %r" % (raw_type,))

    args = payload.get("args", {})
    if args is None:
        args = {}
    if not isinstance(args, dict):
        raise ProtocolError(Reject.MALFORMED, "args must be a JSON object")

    extra = set(args) - _ALLOWED_ARGS[command_type]
    if extra:
        raise ProtocolError(Reject.MALFORMED, "unexpected args: %s" % sorted(extra))

    normalised = _VALIDATORS[command_type](args)
    return Command(
        type=command_type,
        args=normalised,
        command_id=str(payload.get("command_id") or uuid.uuid4().hex[:12]),
        issued_ms=now_ms(),
        source=source,
    )


# --------------------------------------------------------------------------- #
# Acknowledgement
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class Ack:
    """Every command returns this, whatever the transport."""

    command_id: str
    accepted: bool
    reason: str
    detail: str
    source: str
    state: str
    safety: dict
    device: dict
    at_ms: int = 0

    def to_dict(self) -> dict:
        return {
            "command_id": self.command_id,
            "accepted": self.accepted,
            "reason": self.reason,
            "detail": self.detail,
            "source": self.source,
            "state": self.state,
            "safety": dict(self.safety),
            "device": dict(self.device),
            "at_ms": self.at_ms,
        }
