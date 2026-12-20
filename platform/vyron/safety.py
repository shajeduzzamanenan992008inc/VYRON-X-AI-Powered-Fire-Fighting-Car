"""Independent safety gate.

Every remote command passes through here before the device link sees it.
The gate is deterministic and rule-based; it never guesses and never treats
an unknown fire class as safe for water.

Priority: physical E-stop > faults > safety gate > operator command.
"""

from __future__ import annotations

from dataclasses import dataclass

from .device import CRITICAL_FAULT_MASK, Telemetry
from .protocol import ALWAYS_SAFE_TYPES, Command, CommandType, Reject

# Water is only allowed against a confirmed class A fire.
WATER_SAFE_FIRE_CLASS = "A"
MIN_BATTERY_V = 10.5   # cfg::BATTERY_CRITICAL_V
MAX_CONTROLLER_C = 70.0  # conservative limit for the prototype

BLOCKED_STATES = frozenset({"FAULT", "EMERGENCY_STOP", "BOOT", "HARDWARE_SELF_TEST"})


@dataclass(frozen=True)
class Decision:
    accepted: bool
    reason: str = ""
    detail: str = ""

    @classmethod
    def allow(cls) -> "Decision":
        return cls(True)

    @classmethod
    def deny(cls, reject: Reject, detail: str) -> "Decision":
        return cls(False, reject.value, detail)


class SafetyGate:
    def authorize(self, command: Command, telemetry: Telemetry) -> Decision:
        ctype = command.type

        # 1. Stopping is always allowed, even with every fault latched.
        if ctype in ALWAYS_SAFE_TYPES:
            return Decision.allow()

        # 2. Reset needs the physical switch released. A latched stop with a
        #    released switch may be reset; the device checks again before it
        #    actually clears anything.
        if ctype == CommandType.RESET:
            if telemetry.estop_input:
                return Decision.deny(
                    Reject.ESTOP_ACTIVE, "release the physical emergency switch first"
                )
            if not telemetry.connected:
                return Decision.deny(
                    Reject.DEVICE_ERROR, "fresh device telemetry is required to reset"
                )
            return Decision.allow()

        # 3. Hardware E-stop and latched faults block everything else.
        if telemetry.estop:
            return Decision.deny(Reject.ESTOP_ACTIVE, "emergency stop is latched")
        if telemetry.faults & CRITICAL_FAULT_MASK:
            return Decision.deny(
                Reject.SAFETY_INTERLOCK,
                "critical fault latched: %s" % ", ".join(_names(telemetry.faults)),
            )
        if telemetry.state in BLOCKED_STATES:
            return Decision.deny(
                Reject.SAFETY_INTERLOCK, "state %s does not accept commands" % telemetry.state
            )

        if not telemetry.connected:
            return Decision.deny(
                Reject.DEVICE_ERROR,
                "device telemetry is stale or disconnected; only safe stop commands are allowed",
            )

        if ctype in (CommandType.MOTION_STOP, CommandType.PUMP_OFF):
            return Decision.allow()

        if ctype == CommandType.PUMP_ON:
            return self._authorize_pump(telemetry)

        if ctype == CommandType.MODE_SET:
            if str(command.args.get("mode", "")).lower() == "autonomous":
                return Decision.deny(
                    Reject.NOT_IMPLEMENTED,
                    "autonomous mode is not validated; use manual or assisted",
                )

        # Motion, nozzle, manual/assisted mode and diagnostics need only the
        # checks above.
        return Decision.allow()

    def _authorize_pump(self, telemetry: Telemetry) -> Decision:
        if telemetry.fire_class == "UNKNOWN":
            return Decision.deny(
                Reject.PUMP_BLOCKED,
                "fire class is not confirmed; water may be unsafe",
            )
        if telemetry.fire_class != WATER_SAFE_FIRE_CLASS:
            return Decision.deny(
                Reject.PUMP_BLOCKED,
                "class %s fire: water is not an approved agent" % telemetry.fire_class,
            )
        if telemetry.tank_valid and telemetry.tank_low:
            return Decision.deny(Reject.PUMP_BLOCKED, "water tank is low")
        if telemetry.battery_valid and telemetry.battery_v < MIN_BATTERY_V:
            return Decision.deny(
                Reject.PUMP_BLOCKED,
                "battery %.2f V is below the pump limit %.1f V"
                % (telemetry.battery_v, MIN_BATTERY_V),
            )
        if telemetry.temperature_c > MAX_CONTROLLER_C:
            return Decision.deny(
                Reject.PUMP_BLOCKED,
                "controller temperature %.1f C is too high" % telemetry.temperature_c,
            )
        if telemetry.pump:
            return Decision.deny(Reject.PUMP_BLOCKED, "pump is already running")
        return Decision.allow()


def _names(bits: int) -> list[str]:
    from .device import fault_names

    return fault_names(bits) or ["UNKNOWN"]
