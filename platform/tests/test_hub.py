import json
import unittest

from vyron.device import (
    FAULT_ESTOP,
    FAULT_PUMP_OVERRUN,
    SimulatedDevice,
    now_ms,
    parse_telemetry_line,
)
from vyron.hub import Hub
from vyron.protocol import Command, CommandType, Reject
from vyron.server import ConfigError, load_token


class HubTest(unittest.TestCase):
    def setUp(self):
        self.device = SimulatedDevice()
        self.device.connect()
        self.hub = Hub(self.device)

    def send(self, ctype, **args):
        return self.hub.submit(Command(type=ctype, args=args, command_id="c", source="test"))

    # -- normal path -------------------------------------------------------

    def test_fresh_simulation_has_a_healthy_battery(self):
        telemetry = SimulatedDevice().telemetry()
        assert telemetry.faults == 0
        assert 12.0 < telemetry.battery_v < 12.5

    def test_motion_is_accepted_and_applied(self):
        ack = self.send(CommandType.MOTION_FORWARD, speed=45)
        assert ack.accepted, ack.detail
        telemetry = self.device.telemetry()
        assert telemetry.motor == "FORWARD"
        assert telemetry.speed_pct == 45
        assert ack.state == "NAVIGATION"

    def test_ack_contains_safety_and_device_blocks(self):
        ack = self.send(CommandType.MOTION_STOP).to_dict()
        assert set(ack) >= {"command_id", "accepted", "reason", "state", "safety", "device"}
        assert "fault_names" in ack["safety"]
        json.dumps(ack)

    def test_unknown_command_returns_rejection_not_exception(self):
        ack = self.hub.submit_payload({"type": "reactor.start"}, source="web")
        assert not ack.accepted
        assert ack.reason == Reject.UNKNOWN_COMMAND.value
        assert ack.command_id.startswith("invalid-")

    def test_bad_speed_payload_is_rejected(self):
        ack = self.hub.submit_payload({"type": "motion.forward", "args": {"speed": 500}})
        assert not ack.accepted
        assert ack.reason == Reject.OUT_OF_RANGE.value

    # -- pump --------------------------------------------------------------

    def test_pump_blocked_until_fire_class_is_known(self):
        ack = self.send(CommandType.PUMP_ON)
        assert not ack.accepted
        assert ack.reason == Reject.PUMP_BLOCKED.value

        self.device.simulate("fire_class", "A")
        ack = self.send(CommandType.PUMP_ON)
        assert ack.accepted, ack.detail
        assert self.device.telemetry().pump

    def test_pump_runs_for_a_limited_time(self):
        self.device.simulate("fire_class", "A")
        self.send(CommandType.PUMP_ON)
        self.device.tick(now_ms() + 8100)
        telemetry = self.device.telemetry()
        assert not telemetry.pump
        assert telemetry.faults & FAULT_PUMP_OVERRUN

    def test_autonomous_mode_is_refused_but_manual_and_assisted_work(self):
        refused = self.send(CommandType.MODE_SET, mode="autonomous")
        assert not refused.accepted
        assert refused.reason == Reject.NOT_IMPLEMENTED.value
        assert self.device.telemetry().mode == "manual"

        accepted = self.send(CommandType.MODE_SET, mode="assisted")
        assert accepted.accepted, accepted.detail
        assert self.device.telemetry().mode == "assisted"

        back = self.send(CommandType.MODE_SET, mode="manual")
        assert back.accepted, back.detail
        assert self.device.telemetry().mode == "manual"

    def test_pump_is_refused_for_class_b(self):
        self.device.simulate("fire_class", "B")
        ack = self.send(CommandType.PUMP_ON)
        assert not ack.accepted
        assert "water" in ack.detail

    # -- emergency ---------------------------------------------------------

    def test_estop_latches_blocks_motion_and_only_reset_clears_it(self):
        self.send(CommandType.MOTION_FORWARD, speed=40)
        assert self.send(CommandType.ESTOP).accepted
        assert self.device.telemetry().estop
        assert self.device.telemetry().motor == "STOP"

        ack = self.send(CommandType.MOTION_BACKWARD, speed=40)
        assert not ack.accepted
        assert ack.reason == Reject.ESTOP_ACTIVE.value

        assert self.send(CommandType.MOTION_STOP).accepted
        assert self.send(CommandType.PUMP_OFF).accepted

        refused = self.send(CommandType.RESET)
        assert not refused.accepted
        assert "physical" in refused.detail

        self.device.set_physical_estop(False)
        accepted = self.send(CommandType.RESET)
        assert accepted.accepted, accepted.detail
        assert not self.device.telemetry().estop

    # -- dead-man ----------------------------------------------------------

    def test_deadman_stops_the_motion_of_that_session_only(self):
        first = Hub(self.device)
        first.submit(
            Command(type=CommandType.MOTION_FORWARD, args={"speed": 40}, source="web-a")
        )
        assert first.deadman_stop("web-b") is None
        assert self.device.telemetry().motor == "FORWARD"

        ack = first.deadman_stop("web-a")
        assert ack is not None and ack.accepted
        assert self.device.telemetry().motor == "STOP"

    def test_motion_expires_by_itself(self):
        self.send(CommandType.MOTION_FORWARD, speed=40)
        self.device.tick(now_ms() + 1400)
        assert self.device.telemetry().motor == "STOP"

    # -- log and stream ----------------------------------------------------

    def test_event_log_records_accept_and_reject(self):
        self.send(CommandType.MOTION_STOP)
        self.hub.submit_payload({"type": "nope"})
        events = self.hub.events()
        assert len(events) >= 2
        assert events[0]["seq"] < events[1]["seq"]
        assert any(not event["accepted"] for event in events)

    def test_snapshot_has_telemetry_and_link(self):
        snapshot = self.hub.snapshot()
        assert snapshot["device_link"] == "simulated"
        assert snapshot["telemetry"]["simulated"] is True
        assert "SIMULATION" in snapshot["telemetry"]["firmware"]

    def test_wait_returns_immediately_on_new_revision(self):
        revision = self.hub.snapshot()["revision"]
        self.hub.tick()
        new_revision, snapshot = self.hub.wait(revision, 0.01)
        assert new_revision > revision
        assert snapshot["revision"] == new_revision


class TelemetryParserTest(unittest.TestCase):
    def test_parses_a_firmware_line(self):
        line = (
            "T=1234 state=NAVIGATION flame=010 conf=66 gas=0 motor=FORWARD pump=0 "
            "servo=90 faults=0x0 batt=12.34 dist=87"
        )
        parsed = parse_telemetry_line(line)
        assert parsed is not None
        assert parsed["state"] == "NAVIGATION"
        assert parsed["flame"] == [False, True, False]
        assert parsed["motor"] == "FORWARD"
        assert parsed["battery_v"] == 12.34
        assert parsed["distance_cm"] == 87

    def test_parses_speed_mode_and_distance_validity(self):
        line = (
            "T=1234 state=NAVIGATION flame=000 conf=0 gas=0 motor=FORWARD speed=55 "
            "mode=ASSISTED pump=0 servo=75 faults=0x0 batt=12.10 dist=42 distv=1"
        )
        parsed = parse_telemetry_line(line)
        assert parsed is not None
        assert parsed["speed_pct"] == 55
        assert parsed["mode"] == "assisted"
        assert parsed["distance_valid"] is True
        invalid = parse_telemetry_line(line.replace("distv=1", "distv=0"))
        assert invalid["distance_valid"] is False

    def test_parses_fault_bits(self):
        line = (
            "T=1 state=EMERGENCY_STOP flame=000 conf=0 gas=0 motor=STOP pump=0 "
            "servo=90 faults=0x1 batt=0.00 dist=0"
        )
        parsed = parse_telemetry_line(line)
        assert parsed["faults"] & FAULT_ESTOP

    def test_rejects_noise(self):
        assert parse_telemetry_line("STATE -> IDLE") is None
        assert parse_telemetry_line("") is None


class TokenTest(unittest.TestCase):
    def test_missing_token_is_refused(self):
        try:
            load_token({})
        except ConfigError:
            return
        raise AssertionError("empty token was accepted")

    def test_placeholder_token_is_refused(self):
        try:
            load_token({"VYRON_DASHBOARD_TOKEN": "CHANGE_ME_DASHBOARD_TOKEN"})
        except ConfigError:
            return
        raise AssertionError("placeholder token was accepted")

    def test_real_token_is_used(self):
        assert load_token({"VYRON_DASHBOARD_TOKEN": "s3cret-value"}) == "s3cret-value"


if __name__ == "__main__":
    unittest.main()
