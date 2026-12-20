"""Serial device link to the real VYRON-X firmware.

Every action uses an acknowledged, request-correlated bridge command
(VYRON_X_Fire_Fighting_Car.ino): !<id> DRIVE/SPEED_SET/NOZZLE_SET/STOP/
ESTOP/RESET/PUMP_ON/PUMP_OFF/MODE/DIAGNOSTICS and the SIM800L/Wi-Fi bridge.
A raw serial write is never treated as proof that the firmware acted; the
firmware must answer VX_ACK <id> OK|ERR <detail>.
"""

from __future__ import annotations

import base64
import re
import threading
import time

from .device import (
    FAULT_ESTOP,
    DeviceLink,
    Telemetry,
    parse_telemetry_line,
)
from .protocol import MOTION_TYPES, Command, CommandType, Reject

MOTOR_NAMES = {
    "FORWARD": "FORWARD",
    "BACKWARD": "BACKWARD",
    "TURN_LEFT": "TURN_LEFT",
    "TURN_RIGHT": "TURN_RIGHT",
    "STOP": "STOP",
}

DRIVE_DIRECTIONS = {
    CommandType.MOTION_FORWARD: "FORWARD",
    CommandType.MOTION_BACKWARD: "BACKWARD",
    CommandType.MOTION_LEFT: "LEFT",
    CommandType.MOTION_RIGHT: "RIGHT",
}

# Firmware refusal details mapped to stable protocol reject reasons.
DETAIL_REASONS = {
    "SAFETY_LOCKED": Reject.SAFETY_INTERLOCK,
    "AUTONOMOUS_NOT_IMPLEMENTED": Reject.NOT_IMPLEMENTED,
    "NOZZLE_NOT_ATTACHED": Reject.NOT_IMPLEMENTED,
    "SPEED_INVALID": Reject.OUT_OF_RANGE,
    "SPEED_OUT_OF_RANGE": Reject.OUT_OF_RANGE,
    "ANGLE_OUT_OF_RANGE": Reject.OUT_OF_RANGE,
    "DRIVE_DIRECTION_INVALID": Reject.MALFORMED,
    "DRIVE_ARGUMENT_MISSING": Reject.MALFORMED,
    "PUMP_BLOCKED": Reject.PUMP_BLOCKED,
}


class ConsoleDevice(DeviceLink):
    name = "serial-console"
    simulated = False
    SAFE_RETRY_COMMANDS = frozenset({"ESTOP", "PUMP_OFF", "STOP"})
    ACK_TIMEOUT_SECONDS = 2.5

    def __init__(self, port: str, baud: int = 115200):
        self.port = port
        self.baud = baud
        self._serial = None
        self._reader = None
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._writer_lock = threading.Lock()
        self._latest: dict = {}
        self._last_line_at = 0.0
        self._next_command_id = 0
        self._pending_commands: dict[int, dict] = {}
        self._last_command_detail = threading.local()
        self._ringing = False
        self._caller_id = ""
        self._ring_event_number = ""
        self._ring_generation = 0
        self._ring_reported = 0
        self._in_call = False
        self._call_error = ""
        self._call_error_generation = 0
        self._call_error_reported = 0
        self._call_end_generation = 0
        self._call_end_reported = 0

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
                continue

            if line.startswith("VX_ACK "):
                parts = line.split(" ", 3)
                if len(parts) >= 3:
                    try:
                        command_id = int(parts[1])
                    except ValueError:
                        continue
                    with self._lock:
                        pending = self._pending_commands.get(command_id)
                        if pending is not None:
                            pending["ok"] = parts[2] == "OK"
                            pending["detail"] = parts[3] if len(parts) > 3 else ""
                            pending["event"].set()
                continue

            if line.startswith("VX_RING "):
                with self._lock:
                    self._ringing = True
                    self._caller_id = line[8:].strip()[:31]
                    self._ring_event_number = self._caller_id
                    self._ring_generation += 1
                continue
            if line == "VX_RING_END":
                with self._lock:
                    self._ringing = False
                    self._caller_id = ""
                continue
            if line == "VX_CALL_ACTIVE":
                with self._lock:
                    self._ringing = False
                    self._in_call = True
                continue
            if line == "VX_CALL_END":
                with self._lock:
                    self._ringing = False
                    self._in_call = False
                    self._caller_id = ""
                    self._call_end_generation += 1
                continue
            if line.startswith("VX_CALL_ERROR "):
                with self._lock:
                    self._call_error = line[14:].strip()[:64]
                    self._call_error_generation += 1
                continue

    # TelephonyBackend methods share the dashboard serial console. Firmware
    # acknowledgements are correlated by request ID; a raw write is not success.
    def _send_modem_command(self, verb: str, argument: str = "") -> bool:
        with self._lock:
            serial_port = self._serial
            if serial_port is None:
                self._last_command_detail.value = ""
                return False
            self._next_command_id += 1
            command_id = self._next_command_id
            pending = {"event": threading.Event(), "ok": False, "detail": ""}
            self._pending_commands[command_id] = pending

        suffix = (" " + argument) if argument else ""
        payload = f"!{command_id} {verb}{suffix}\n".encode("ascii")
        attempts = 2 if (
            verb in self.SAFE_RETRY_COMMANDS
            or (verb == "DRIVE" and argument == "STOP")
        ) else 1
        acknowledged = False
        try:
            for attempt in range(attempts):
                with self._writer_lock:
                    written = serial_port.write(payload)
                    if written != len(payload):
                        raise OSError("short serial write")
                    flush = getattr(serial_port, "flush", None)
                    if callable(flush):
                        flush()
                if pending["event"].wait(self.ACK_TIMEOUT_SECONDS):
                    acknowledged = True
                    break
                if attempt + 1 == attempts:
                    break
        except Exception:
            with self._lock:
                self._pending_commands.pop(command_id, None)
            self._last_command_detail.value = ""
            return False

        with self._lock:
            self._pending_commands.pop(command_id, None)
        self._last_command_detail.value = str(pending["detail"] or "")
        return acknowledged and bool(pending["ok"])

    def last_command_detail(self) -> str:
        return str(getattr(self._last_command_detail, "value", ""))

    def provision_wifi(self, ssid: str, password: str, dashboard_token: str) -> bool:
        """Provision an ESP32/ESP32-S3 over a physically attached USB serial link."""
        if not isinstance(ssid, str) or not 1 <= len(ssid) <= 32:
            return False
        if not isinstance(password, str) or not 8 <= len(password) <= 63:
            return False
        if not isinstance(dashboard_token, str) or not 24 <= len(dashboard_token) <= 64:
            return False
        if any(ord(ch) < 32 or ord(ch) == 127
               for value in (ssid, password, dashboard_token) for ch in value):
            return False
        payload = base64.b64encode(
            (ssid + "\n" + password + "\n" + dashboard_token).encode("utf-8")
        ).decode("ascii")
        return self._send_modem_command("WIFI_SET", payload)

    def dial(self, number: str) -> bool:
        if not re.fullmatch(r"\+[1-9][0-9]{7,14}", number or ""):
            return False
        with self._lock:
            self._call_end_reported = self._call_end_generation
            self._call_error_reported = self._call_error_generation
        return self._send_modem_command("CALL", number)

    def answer(self) -> bool:
        return self._send_modem_command("ANSWER")

    def hangup(self) -> bool:
        return self._send_modem_command("HANGUP")

    def is_ringing(self) -> bool:
        with self._lock:
            return self._ringing

    def is_in_call(self) -> bool:
        with self._lock:
            return self._in_call

    def caller_id(self) -> str:
        with self._lock:
            return self._caller_id

    def pop_ringing_event(self) -> str | None:
        with self._lock:
            if self._ring_generation <= self._ring_reported:
                return None
            self._ring_reported = self._ring_generation
            number = self._ring_event_number
            self._ring_event_number = ""
            return number

    def pop_call_error(self) -> str | None:
        with self._lock:
            if self._call_error_generation <= self._call_error_reported:
                return None
            self._call_error_reported = self._call_error_generation
            return self._call_error

    def pop_call_end(self) -> bool:
        with self._lock:
            if self._call_end_generation <= self._call_end_reported:
                return False
            self._call_end_reported = self._call_end_generation
            return True

    def apply(self, command: Command) -> dict:
        ctype = command.type
        if self._serial is None:
            return {"ok": False, "reason": Reject.DEVICE_ERROR.value, "detail": "port is closed"}

        verb = ""
        argument = ""
        if ctype in MOTION_TYPES:
            speed = int(command.args.get("speed", 60))
            verb = "DRIVE"
            argument = "%s %d" % (DRIVE_DIRECTIONS[ctype], speed)
        elif ctype == CommandType.MOTION_STOP:
            verb = "DRIVE"
            argument = "STOP"
        elif ctype == CommandType.ESTOP:
            verb = "ESTOP"
        elif ctype == CommandType.RESET:
            verb = "RESET"
        elif ctype == CommandType.PUMP_ON:
            verb = "PUMP_ON"
        elif ctype == CommandType.PUMP_OFF:
            verb = "PUMP_OFF"
        elif ctype == CommandType.NOZZLE_SET:
            verb = "NOZZLE_SET"
            argument = str(int(command.args["angle"]))
        elif ctype == CommandType.DIAGNOSTICS:
            verb = "DIAGNOSTICS"
        elif ctype == CommandType.MODE_SET:
            mode = str(command.args.get("mode", "")).strip().lower()
            if mode not in ("manual", "assisted", "autonomous"):
                return {"ok": False, "reason": Reject.OUT_OF_RANGE.value,
                        "detail": "mode must be manual, assisted or autonomous"}
            verb = "MODE"
            argument = mode.upper()
        else:
            return {
                "ok": False,
                "reason": Reject.NOT_IMPLEMENTED.value,
                "detail": "no serial bridge command for %s" % ctype.value,
            }

        ok = self._send_modem_command(verb, argument)
        detail = self.last_command_detail()
        if ok:
            return {"ok": True, "detail": detail or ("firmware accepted %s" % verb)}
        reason = DETAIL_REASONS.get(detail, Reject.DEVICE_ERROR)
        return {
            "ok": False,
            "reason": reason.value,
            "detail": detail or "firmware did not acknowledge the command",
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
            speed_pct=int(data.get("speed_pct", 0)),
            pump=bool(data.get("pump", False)),
            servo_angle=int(data.get("servo", 90)),
            mode=str(data.get("mode", "manual")).lower(),
            flame=list(data.get("flame", [False, False, False])),
            gas=bool(data.get("gas", False)),
            battery_v=float(data.get("battery_v", 0.0)),
            battery_valid=float(data.get("battery_v", 0.0)) > 1.0,
            distance_cm=int(data.get("distance_cm", 0)),
            distance_valid=bool(data.get("distance_valid", False)),
        )
