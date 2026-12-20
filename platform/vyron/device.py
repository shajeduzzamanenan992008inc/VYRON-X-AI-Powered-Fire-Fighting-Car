"""Device links and the clearly-labelled simulation.

A DeviceLink is the only thing the platform may use to touch the vehicle.
SimulatedDevice is not firmware: its telemetry says so in every snapshot.
"""

from __future__ import annotations

import re
import threading
import time
from dataclasses import dataclass, field, asdict

from .protocol import Command, CommandType, Reject, ProtocolError


# Fault bits, mirroring src/core/Types.h
FAULT_ESTOP = 1 << 0
FAULT_GSM = 1 << 3
FAULT_PUMP_OVERRUN = 1 << 4
FAULT_TANK_LOW = 1 << 5
FAULT_BATTERY_LOW = 1 << 6
FAULT_MOTOR = 1 << 8
FAULT_WATCHDOG = 1 << 9
FAULT_INVALID_STATE = 1 << 10
FAULT_SENSOR_SUSPECT = 1 << 12

CRITICAL_FAULT_MASK = (
    FAULT_ESTOP | FAULT_PUMP_OVERRUN | FAULT_WATCHDOG | FAULT_MOTOR | FAULT_INVALID_STATE
)

FAULT_NAMES = {
    FAULT_ESTOP: "ESTOP",
    FAULT_GSM: "GSM",
    FAULT_PUMP_OVERRUN: "PUMP_OVERRUN",
    FAULT_TANK_LOW: "TANK_LOW",
    FAULT_BATTERY_LOW: "BATTERY_LOW",
    FAULT_MOTOR: "MOTOR",
    FAULT_WATCHDOG: "WATCHDOG",
    FAULT_INVALID_STATE: "INVALID_STATE",
    FAULT_SENSOR_SUSPECT: "SENSOR_SUSPECT",
}


def fault_names(bits: int) -> list[str]:
    return [name for bit, name in FAULT_NAMES.items() if bits & bit]


def now_ms() -> int:
    return int(time.monotonic() * 1000)


@dataclass
class Telemetry:
    state: str = "BOOT"
    firmware: str = "unset"
    simulated: bool = False
    connected: bool = False
    uptime_ms: int = 0
    estop: bool = False           # latched emergency stop
    estop_input: bool = False     # physical switch still pressed
    faults: int = 0
    motor: str = "STOP"
    speed_pct: int = 0
    pump: bool = False
    pump_run_ms: int = 0
    servo_angle: int = 90
    mode: str = "manual"
    fire_class: str = "UNKNOWN"
    flame: list[bool] = field(default_factory=lambda: [False, False, False])
    gas: bool = False
    battery_v: float = 0.0
    battery_valid: bool = False
    tank_valid: bool = False
    tank_low: bool = False
    distance_cm: int = 0
    distance_valid: bool = False
    temperature_c: float = 0.0

    def to_dict(self) -> dict:
        data = asdict(self)
        data["fault_names"] = fault_names(self.faults)
        data["critical"] = bool(self.faults & CRITICAL_FAULT_MASK)
        return data


class DeviceLink:
    """Transport to a vehicle. Subclasses: simulation, serial console."""

    name = "abstract"
    simulated = False

    def connect(self) -> None:  # pragma: no cover - interface
        pass

    def tick(self, at_ms: int) -> None:  # pragma: no cover - interface
        pass

    def apply(self, command: Command) -> dict:  # pragma: no cover - interface
        raise NotImplementedError

    def telemetry(self) -> Telemetry:  # pragma: no cover - interface
        raise NotImplementedError

    def close(self) -> None:  # pragma: no cover - interface
        pass


# --------------------------------------------------------------------------- #
# Simulation
# --------------------------------------------------------------------------- #

SIM_FIRMWARE = "SIMULATION - not VYRON-X firmware"
MAX_PUMP_RUN_MS = 8000     # cfg::PUMP_MAX_RUN_MS
PUMP_COOLDOWN_MS = 2000    # cfg::PUMP_COOLDOWN_MS
MANUAL_HOLD_MS = 1200      # cfg::MANUAL_HOLD_MS
PUMP_TEST_MS = 1500        # cfg::PUMP_TEST_MS

_SIM_FIELDS = {
    "estop": bool,
    "fire_class": str,
    "tank_low": bool,
    "tank_valid": bool,
    "battery_v": (int, float),
    "temperature_c": (int, float),
    "distance_cm": int,
    "distance_valid": bool,
    "gas": bool,
    "flame": list,
}


class SimulatedDevice(DeviceLink):
    """Deterministic software stand-in. Never claims to be the firmware."""

    name = "simulated"
    simulated = True

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._boot_ms = now_ms()
        self._device_ms = self._boot_ms
        self._state = "IDLE"
        self._estop_latched = False
        self._physical_estop = False
        self._faults = 0
        self._motor = "STOP"
        self._speed = 0
        self._motion_expires = 0
        self._pump = False
        self._pump_started = 0
        self._pump_run_ms = 0
        self._cooldown_until = 0
        self._servo = 90
        self._mode = "manual"
        self._fire_class = "UNKNOWN"
        self._flame = [False, False, False]
        self._gas = False
        self._battery_v = 12.4
        self._battery_valid = True
        self._tank_valid = True
        self._tank_low = False
        self._distance_cm = 120
        self._distance_valid = True
        self._temperature_c = 31.0
        self._connected = True

    # -- simulation controls ------------------------------------------------

    def simulate(self, field: str, value) -> None:
        """Change a simulated input. Only for sim links; used by the test UI."""
        if field not in _SIM_FIELDS:
            raise ProtocolError(Reject.UNKNOWN_COMMAND, "unknown sim field: %r" % field)
        expected = _SIM_FIELDS[field]
        if not isinstance(value, expected):
            raise ProtocolError(Reject.MALFORMED, "sim field %s has the wrong type" % field)
        with self._lock:
            if field == "estop":
                self._physical_estop = value
                self._tick(now_ms())
            elif field == "fire_class":
                if value not in ("UNKNOWN", "A", "B", "C", "D", "K"):
                    raise ProtocolError(Reject.OUT_OF_RANGE, "unknown fire class %r" % value)
                self._fire_class = value
            elif field == "battery_v":
                self._battery_v = float(value)
                self._battery_valid = True
            elif field == "flame":
                if len(value) != 3 or not all(isinstance(v, bool) for v in value):
                    raise ProtocolError(Reject.MALFORMED, "flame must be 3 booleans")
                self._flame = list(value)
            else:
                setattr(self, "_" + field, value)

    def set_physical_estop(self, pressed: bool) -> None:
        self.simulate("estop", bool(pressed))

    # -- lifecycle ----------------------------------------------------------

    def connect(self) -> None:
        self._connected = True

    def close(self) -> None:
        self._connected = False

    def tick(self, at_ms: int) -> None:
        with self._lock:
            self._tick(at_ms)

    def _tick(self, at_ms: int) -> None:
        elapsed = max(0, at_ms - self._device_ms)
        self._device_ms = at_ms

        if self._physical_estop and not self._estop_latched:
            self._latch_estop()

        # Motion expires unless the operator keeps sending it.
        if self._motor != "STOP" and at_ms >= self._motion_expires:
            self._motor = "STOP"
            self._speed = 0

        if self._pump:
            self._pump_run_ms = at_ms - self._pump_started
            if self._pump_run_ms >= MAX_PUMP_RUN_MS:
                self._stop_pump(at_ms)
                self._faults |= FAULT_PUMP_OVERRUN
        elif self._state == "SUPPRESSION_ACTIVE":
            self._state = "IDLE"

        # Battery and temperature move slowly, only in simulation.
        self._battery_v = max(9.0, self._battery_v - elapsed * 0.0000002)
        target = 31.0 + (12.0 if self._pump else 0.0)
        self._temperature_c += (target - self._temperature_c) * min(1.0, elapsed / 4000.0)

        if self._battery_valid and self._battery_v < 10.5:
            self._faults |= FAULT_BATTERY_LOW
        else:
            self._faults &= ~FAULT_BATTERY_LOW
        if self._tank_valid and self._tank_low:
            self._faults |= FAULT_TANK_LOW
        else:
            self._faults &= ~FAULT_TANK_LOW
        if self._flame[0] and self._flame[1] and self._flame[2]:
            self._faults |= FAULT_SENSOR_SUSPECT
        else:
            self._faults &= ~FAULT_SENSOR_SUSPECT

    def _latch_estop(self) -> None:
        self._estop_latched = True
        self._faults |= FAULT_ESTOP
        self._state = "EMERGENCY_STOP"
        self._motor = "STOP"
        self._speed = 0
        self._pump = False
        self._pump_run_ms = 0

    def _stop_pump(self, at_ms: int) -> None:
        if self._pump:
            self._cooldown_until = at_ms + PUMP_COOLDOWN_MS
        self._pump = False
        self._pump_run_ms = 0

    # -- commands -----------------------------------------------------------

    def apply(self, command: Command) -> dict:
        with self._lock:
            at_ms = now_ms()
            self._tick(at_ms)
            ctype = command.type

            if ctype == CommandType.ESTOP:
                # Treat the remote stop as a latched switch: it must be released
                # before a reset, exactly like the physical button.
                self._physical_estop = True
                self._latch_estop()
                return {"ok": True, "detail": "emergency stop latched"}

            if ctype == CommandType.RESET:
                if self._physical_estop:
                    return {
                        "ok": False,
                        "reason": Reject.ESTOP_ACTIVE.value,
                        "detail": "release the physical emergency switch first",
                    }
                self._estop_latched = False
                self._faults = 0
                self._state = "IDLE"
                self._motor = "STOP"
                self._speed = 0
                self._stop_pump(at_ms)
                return {"ok": True, "detail": "faults cleared, self-test requested"}

            if ctype in (CommandType.MOTION_STOP,):
                self._motor = "STOP"
                self._speed = 0
                self._state = "IDLE"
                return {"ok": True, "detail": "stopped"}

            if ctype == CommandType.PUMP_OFF:
                self._stop_pump(at_ms)
                self._state = "IDLE"
                return {"ok": True, "detail": "pump off"}

            if self._estop_latched or (self._faults & CRITICAL_FAULT_MASK):
                return {
                    "ok": False,
                    "reason": Reject.ESTOP_ACTIVE.value
                    if self._estop_latched
                    else Reject.SAFETY_INTERLOCK.value,
                    "detail": "device interlocks are locked",
                }

            if ctype in (
                CommandType.MOTION_FORWARD,
                CommandType.MOTION_BACKWARD,
                CommandType.MOTION_LEFT,
                CommandType.MOTION_RIGHT,
            ):
                self._motor = {
                    CommandType.MOTION_FORWARD: "FORWARD",
                    CommandType.MOTION_BACKWARD: "BACKWARD",
                    CommandType.MOTION_LEFT: "TURN_LEFT",
                    CommandType.MOTION_RIGHT: "TURN_RIGHT",
                }[ctype]
                self._speed = command.args["speed"]
                self._motion_expires = at_ms + MANUAL_HOLD_MS
                self._state = "NAVIGATION"
                return {
                    "ok": True,
                    "detail": "%s at %d%% for %d ms"
                    % (self._motor, self._speed, MANUAL_HOLD_MS),
                }

            if ctype == CommandType.PUMP_ON:
                if at_ms < self._cooldown_until:
                    return {
                        "ok": False,
                        "reason": Reject.PUMP_BLOCKED.value,
                        "detail": "pump cooldown active (%d ms left)"
                        % (self._cooldown_until - at_ms),
                    }
                self._pump = True
                self._pump_started = at_ms
                self._pump_run_ms = 0
                self._motor = "STOP"
                self._speed = 0
                self._state = "SUPPRESSION_ACTIVE"
                return {"ok": True, "detail": "pump on, limited to %d ms" % MAX_PUMP_RUN_MS}

            if ctype == CommandType.NOZZLE_SET:
                self._servo = command.args["angle"]
                return {"ok": True, "detail": "nozzle at %d deg" % self._servo}

            if ctype == CommandType.MODE_SET:
                self._mode = command.args["mode"]
                return {"ok": True, "detail": "mode %s" % self._mode}

            if ctype == CommandType.DIAGNOSTICS:
                return {
                    "ok": True,
                    "detail": "simulated self-test: 0 failures",
                    "diagnostics": {
                        "simulated": True,
                        "pin_map": "not applicable (simulation)",
                        "failures": 0,
                    },
                }

            return {
                "ok": False,
                "reason": Reject.NOT_IMPLEMENTED.value,
                "detail": "simulation does not implement %s" % ctype.value,
            }

    def telemetry(self) -> Telemetry:
        with self._lock:
            return Telemetry(
                state=self._state,
                firmware=SIM_FIRMWARE,
                simulated=True,
                connected=self._connected,
                uptime_ms=max(0, self._device_ms - self._boot_ms),
                estop=self._estop_latched,
                estop_input=self._physical_estop,
                faults=self._faults,
                motor=self._motor,
                speed_pct=self._speed,
                pump=self._pump,
                pump_run_ms=self._pump_run_ms,
                servo_angle=self._servo,
                mode=self._mode,
                fire_class=self._fire_class,
                flame=list(self._flame),
                gas=self._gas,
                battery_v=round(self._battery_v, 2),
                battery_valid=self._battery_valid,
                tank_valid=self._tank_valid,
                tank_low=self._tank_low,
                distance_cm=self._distance_cm,
                distance_valid=self._distance_valid,
                temperature_c=round(self._temperature_c, 1),
            )


# --------------------------------------------------------------------------- #
# Firmware telemetry line parser (src/telemetry/Telemetry.cpp)
# --------------------------------------------------------------------------- #

_TELEMETRY_RE = re.compile(
    r"^T=(?P<uptime>\d+)\s+state=(?P<state>\S+)\s+flame=(?P<flame>[01]{3})\s+"
    r"conf=(?P<conf>\d+)\s+gas=(?P<gas>[01])\s+motor=(?P<motor>\S+)\s+"
    r"(?:speed=(?P<speed>\d+)\s+mode=(?P<mode>\S+)\s+)?"
    r"pump=(?P<pump>[01])\s+servo=(?P<servo>\d+)\s+faults=0x(?P<faults>[0-9a-fA-F]+)\s+"
    r"batt=(?P<batt>-?\d+(?:\.\d+)?)\s+dist=(?P<dist>\d+)"
    r"(?:\s+distv=(?P<distv>[01]))?"
)


def parse_telemetry_line(line: str) -> dict | None:
    """Parse one firmware telemetry line. Returns None for anything else."""
    match = _TELEMETRY_RE.match(line.strip())
    if match is None:
        return None
    g = match.groupdict()
    distance_cm = int(g["dist"])
    if g.get("distv") is not None:
        distance_valid = g["distv"] == "1"
    else:
        distance_valid = distance_cm > 0
    return {
        "uptime_ms": int(g["uptime"]),
        "state": g["state"],
        "flame": [c == "1" for c in g["flame"]],
        "confidence": int(g["conf"]),
        "gas": g["gas"] == "1",
        "motor": g["motor"],
        "speed_pct": int(g["speed"]) if g.get("speed") is not None else 0,
        "mode": (g["mode"] if g.get("mode") else "manual").lower(),
        "pump": g["pump"] == "1",
        "servo": int(g["servo"]),
        "faults": int(g["faults"], 16),
        "battery_v": float(g["batt"]),
        "distance_cm": distance_cm,
        "distance_valid": distance_valid,
    }
