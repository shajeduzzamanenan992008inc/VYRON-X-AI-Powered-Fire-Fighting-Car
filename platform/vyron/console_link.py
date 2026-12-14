"""Serial device link to the real VYRON-X firmware.

This uses only the serial console the firmware already has
(VYRON_X_Fire_Fighting_Car.ino): w/a/s/d/x/e/r/p/i plus the T=... telemetry
line from src/telemetry/Telemetry.cpp.

It is honest about what the firmware does not support yet: no mode command,
no nozzle command and no pump-off key, so those come back NOT_IMPLEMENTED.
"""

from __future__ import annotations

import threading
import time

from .device import (
    FAULT_ESTOP,
    DeviceLink,
    Telemetry,
    parse_telemetry_line,
)
from .protocol import Command, CommandType, Reject

KEY_FOR_COMMAND = {
    CommandType.MOTION_FORWARD: "w",
    CommandType.MOTION_BACKWARD: "s",
    CommandType.MOTION_LEFT: "a",
    CommandType.MOTION_RIGHT: "d",
    CommandType.MOTION_STOP: "x",
    CommandType.ESTOP: "e",
    CommandType.RESET: "r",
    CommandType.PUMP_ON: "p",
    CommandType.DIAGNOSTICS: "i",
}

UNSUPPORTED = {
    CommandType.PUMP_OFF: "firmware pump test stops itself after PUMP_TEST_MS",
    CommandType.NOZZLE_SET: "firmware has no remote nozzle command yet",
    CommandType.MODE_SET: "firmware has no mode command yet",
}

MOTOR_NAMES = {
    "FORWARD": "FORWARD",
    "BACKWARD": "BACKWARD",
    "TURN_LEFT": "TURN_LEFT",
    "TURN_RIGHT": "TURN_RIGHT",
    "STOP": "STOP",
}


class ConsoleDevice(DeviceLink):
    name = "serial-console"
    simulated = False

    def __init__(self, port: str, baud: int = 115200):
        self.port = port
        self.baud = baud
        self._serial = None
        self._reader = None
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._latest: dict = {}
        self._last_line_at = 0.0

    def connect(self) -> None:
        try:
            import serial  # pyserial
        except ImportError as error:  # pragma: no cover - depends on the host
            raise RuntimeError(
                "pyserial is required for --serial: python3 -m pip install pyserial"
            ) from error
        self._serial = serial.Serial(self.port, self.baud, timeout=0.2)
        self._stop.clear()
        self._reader = threading.Thread(target=self._read_loop, name="serial-read", daemon=True)
        self._reader.start()

    def close(self) -> None:
        self._stop.set()
        if self._reader is not None:
            self._reader.join(timeout=1.0)
        if self._serial is not None:
            self._serial.close()
            self._serial = None

    def _read_loop(self) -> None:
        while not self._stop.is_set():
            try:
                raw = self._serial.readline()
            except Exception:  # pragma: no cover - hardware dependent
                break
            if not raw:
                continue
            line = raw.decode(errors="replace").strip()
            parsed = parse_telemetry_line(line)
            if parsed is not None:
                with self._lock:
                    self._latest = parsed
                    self._last_line_at = time.monotonic()

    def apply(self, command: Command) -> dict:
        if command.type in UNSUPPORTED:
            return {
                "ok": False,
                "reason": Reject.NOT_IMPLEMENTED.value,
                "detail": UNSUPPORTED[command.type],
            }
        key = KEY_FOR_COMMAND.get(command.type)
        if key is None:
            return {
                "ok": False,
                "reason": Reject.NOT_IMPLEMENTED.value,
                "detail": "no serial key for %s" % command.type.value,
            }
        if self._serial is None:
            return {"ok": False, "reason": Reject.DEVICE_ERROR.value, "detail": "port is closed"}
        self._serial.write(key.encode())
        return {
            "ok": True,
            "detail": "sent %r; the firmware holds motion for its own timeout" % key,
        }

    def telemetry(self) -> Telemetry:
        with self._lock:
            data = dict(self._latest)
            fresh = (time.monotonic() - self._last_line_at) < 5.0 if self._last_line_at else False
        if not data:
            return Telemetry(firmware="VYRON-X firmware (no telemetry yet)", connected=False)
        faults = int(data.get("faults", 0))
        return Telemetry(
            state=str(data.get("state", "UNKNOWN")),
            firmware="VYRON-X firmware (serial console)",
            simulated=False,
            connected=fresh,
            uptime_ms=int(data.get("uptime_ms", 0)),
            estop=bool(faults & FAULT_ESTOP) or data.get("state") == "EMERGENCY_STOP",
            # The firmware reports the latch only; the switch state is unknown.
            # Treat it as pressed so a reset is refused until the board says clear.
            estop_input=bool(faults & FAULT_ESTOP),
            faults=faults,
            motor=str(data.get("motor", "STOP")),
            pump=bool(data.get("pump", False)),
            servo_angle=int(data.get("servo", 90)),
            flame=list(data.get("flame", [False, False, False])),
            gas=bool(data.get("gas", False)),
            battery_v=float(data.get("battery_v", 0.0)),
            battery_valid=float(data.get("battery_v", 0.0)) > 1.0,
            distance_cm=int(data.get("distance_cm", 0)),
            distance_valid=True,
        )
