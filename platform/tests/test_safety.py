import unittest

from vyron.device import (
    FAULT_ESTOP,
    FAULT_MOTOR,
    FAULT_TANK_LOW,
    Telemetry,
)
from vyron.protocol import Command, CommandType, Reject
from vyron.safety import SafetyGate


def command(ctype, **args):
    return Command(type=ctype, args=args, command_id="t", source="test")


class SafetyGateTest(unittest.TestCase):
    def setUp(self):
        self.gate = SafetyGate()
        self.safe = Telemetry(
            state="IDLE",
            connected=True,
            fire_class="A",
            battery_valid=True,
            battery_v=12.2,
            tank_valid=True,
            tank_low=False,
            temperature_c=31.0,
        )

    # -- emergency priority ------------------------------------------------

    def test_estop_is_always_accepted(self):
        latched = Telemetry(state="EMERGENCY_STOP", estop=True, faults=FAULT_ESTOP)
        assert self.gate.authorize(command(CommandType.ESTOP), latched).accepted

    def test_stop_and_pump_off_are_always_accepted(self):
        latched = Telemetry(state="EMERGENCY_STOP", estop=True, faults=FAULT_ESTOP)
        assert self.gate.authorize(command(CommandType.MOTION_STOP), latched).accepted
        assert self.gate.authorize(command(CommandType.PUMP_OFF), latched).accepted

    def test_motion_is_refused_while_estop_latched(self):
        latched = Telemetry(state="EMERGENCY_STOP", estop=True, faults=FAULT_ESTOP)
        decision = self.gate.authorize(command(CommandType.MOTION_FORWARD, speed=40), latched)
        assert not decision.accepted
        assert decision.reason == Reject.ESTOP_ACTIVE.value

    def test_disconnect_blocks_actuation_but_keeps_emergency_stops_available(self):
        offline = Telemetry(state="IDLE", connected=False, fire_class="A")
        for ctype, args in (
            (CommandType.MOTION_FORWARD, {"speed": 40}),
            (CommandType.PUMP_ON, {}),
            (CommandType.NOZZLE_SET, {"angle": 80}),
            (CommandType.RESET, {}),
        ):
            decision = self.gate.authorize(command(ctype, **args), offline)
            assert not decision.accepted
            assert decision.reason == Reject.DEVICE_ERROR.value
        assert self.gate.authorize(command(CommandType.MOTION_STOP), offline).accepted
        assert self.gate.authorize(command(CommandType.ESTOP), offline).accepted
        assert self.gate.authorize(command(CommandType.PUMP_OFF), offline).accepted

    def test_critical_fault_blocks_motion(self):
        faulty = Telemetry(state="NAVIGATION", faults=FAULT_MOTOR)
        decision = self.gate.authorize(command(CommandType.MOTION_FORWARD, speed=40), faulty)
        assert not decision.accepted
        assert decision.reason == Reject.SAFETY_INTERLOCK.value
        assert "MOTOR" in decision.detail

    def test_non_critical_fault_does_not_block_motion(self):
        tank = Telemetry(state="NAVIGATION", connected=True, faults=FAULT_TANK_LOW)
        assert self.gate.authorize(command(CommandType.MOTION_FORWARD, speed=40), tank).accepted

    def test_critical_state_blocks_commands(self):
        for state in ("FAULT", "EMERGENCY_STOP", "BOOT", "HARDWARE_SELF_TEST"):
            telemetry = Telemetry(state=state)
            assert not self.gate.authorize(
                command(CommandType.MOTION_FORWARD, speed=40), telemetry
            ).accepted, state

    def test_reset_needs_the_switch_released(self):
        pressed = Telemetry(
            state="EMERGENCY_STOP", estop=True, estop_input=True, faults=FAULT_ESTOP
        )
        decision = self.gate.authorize(command(CommandType.RESET), pressed)
        assert not decision.accepted
        assert decision.reason == Reject.ESTOP_ACTIVE.value

        released = Telemetry(
            state="EMERGENCY_STOP", estop=True, estop_input=False,
            faults=FAULT_ESTOP, connected=True,
        )
        assert self.gate.authorize(command(CommandType.RESET), released).accepted

    def test_latched_stop_blocks_motion_even_when_switch_released(self):
        released = Telemetry(
            state="EMERGENCY_STOP", estop=True, estop_input=False, faults=FAULT_ESTOP
        )
        assert not self.gate.authorize(
            command(CommandType.MOTION_FORWARD, speed=30), released
        ).accepted

    # -- pump interlocks ---------------------------------------------------

    def test_pump_allowed_only_for_class_a(self):
        assert self.gate.authorize(command(CommandType.PUMP_ON), self.safe).accepted
        for fire_class in ("UNKNOWN", "B", "C", "D", "K"):
            telemetry = Telemetry(
                state="IDLE", connected=True, fire_class=fire_class, tank_valid=True
            )
            decision = self.gate.authorize(command(CommandType.PUMP_ON), telemetry)
            assert not decision.accepted, fire_class
            assert decision.reason == Reject.PUMP_BLOCKED.value

    def test_unknown_fire_class_is_never_assumed_safe(self):
        telemetry = Telemetry(state="IDLE", connected=True, fire_class="UNKNOWN")
        decision = self.gate.authorize(command(CommandType.PUMP_ON), telemetry)
        assert "not confirmed" in decision.detail

    def test_pump_blocked_by_low_tank(self):
        self.safe.tank_low = True
        decision = self.gate.authorize(command(CommandType.PUMP_ON), self.safe)
        assert not decision.accepted
        assert "tank" in decision.detail

    def test_pump_blocked_by_battery(self):
        self.safe.battery_v = 10.1
        assert not self.gate.authorize(command(CommandType.PUMP_ON), self.safe).accepted

    def test_pump_blocked_by_temperature(self):
        self.safe.temperature_c = 85.0
        decision = self.gate.authorize(command(CommandType.PUMP_ON), self.safe)
        assert not decision.accepted
        assert "temperature" in decision.detail

    def test_pump_blocked_when_already_running(self):
        self.safe.pump = True
        assert not self.gate.authorize(command(CommandType.PUMP_ON), self.safe).accepted

    def test_tank_sensor_absent_is_not_a_low_tank(self):
        self.safe.tank_valid = False
        self.safe.tank_low = False
        assert self.gate.authorize(command(CommandType.PUMP_ON), self.safe).accepted

    # -- remaining commands ------------------------------------------------

    def test_nozzle_and_mode_need_a_clear_system(self):
        assert self.gate.authorize(command(CommandType.NOZZLE_SET, angle=70), self.safe).accepted
        assert self.gate.authorize(command(CommandType.MODE_SET, mode="manual"), self.safe).accepted
        assert self.gate.authorize(command(CommandType.MODE_SET, mode="assisted"), self.safe).accepted
        self.safe.estop = True
        assert not self.gate.authorize(
            command(CommandType.NOZZLE_SET, angle=70), self.safe
        ).accepted

    def test_autonomous_mode_is_refused_until_validated(self):
        decision = self.gate.authorize(
            command(CommandType.MODE_SET, mode="autonomous"), self.safe
        )
        assert not decision.accepted
        assert decision.reason == Reject.NOT_IMPLEMENTED.value


if __name__ == "__main__":
    unittest.main()
