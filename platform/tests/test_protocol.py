import unittest

from vyron.protocol import (
    Command,
    CommandType,
    ProtocolError,
    Reject,
    parse_command,
)


def rejects(payload, reason):
    try:
        parse_command(payload)
    except ProtocolError as error:
        assert error.reason == reason, (error.reason, reason)
        return error
    raise AssertionError("parse_command accepted %r" % (payload,))


class ParseCommandTest(unittest.TestCase):
    def test_motion_forward_uses_default_speed(self):
        command = parse_command({"type": "motion.forward"})
        assert command.type == CommandType.MOTION_FORWARD
        assert command.args["speed"] == 60
        assert len(command.command_id) == 12

    def test_motion_speed_is_kept(self):
        command = parse_command({"type": "motion.left", "args": {"speed": 35}})
        assert command.args["speed"] == 35

    def test_unknown_type_is_rejected(self):
        rejects({"type": "motor.blast"}, Reject.UNKNOWN_COMMAND)

    def test_missing_type_is_rejected(self):
        rejects({}, Reject.UNKNOWN_COMMAND)

    def test_non_object_payload_is_rejected(self):
        rejects(["motion.forward"], Reject.MALFORMED)

    def test_unknown_argument_is_rejected(self):
        error = rejects(
            {"type": "motion.forward", "args": {"speed": 40, "turbo": 1}},
            Reject.MALFORMED,
        )
        assert "turbo" in str(error)

    def test_speed_overflow_is_out_of_range(self):
        rejects({"type": "motion.forward", "args": {"speed": 101}}, Reject.OUT_OF_RANGE)

    def test_negative_speed_is_out_of_range(self):
        rejects({"type": "motion.forward", "args": {"speed": -1}}, Reject.OUT_OF_RANGE)

    def test_string_speed_is_malformed(self):
        rejects({"type": "motion.forward", "args": {"speed": "fast"}}, Reject.MALFORMED)

    def test_bool_speed_is_malformed(self):
        rejects({"type": "motion.forward", "args": {"speed": True}}, Reject.MALFORMED)

    def test_stop_takes_no_arguments(self):
        assert parse_command({"type": "motion.stop"}).type == CommandType.MOTION_STOP
        rejects({"type": "motion.stop", "args": {"speed": 10}}, Reject.MALFORMED)

    def test_nozzle_limits_match_firmware(self):
        assert parse_command({"type": "nozzle.set", "args": {"angle": 50}}).args["angle"] == 50
        assert parse_command({"type": "nozzle.set", "args": {"angle": 110}}).args["angle"] == 110
        rejects({"type": "nozzle.set", "args": {"angle": 49}}, Reject.OUT_OF_RANGE)
        rejects({"type": "nozzle.set", "args": {"angle": 111}}, Reject.OUT_OF_RANGE)

    def test_nozzle_requires_angle(self):
        rejects({"type": "nozzle.set"}, Reject.MALFORMED)

    def test_mode_allowlist(self):
        assert parse_command({"type": "mode.set", "args": {"mode": "assisted"}}).args["mode"] == "assisted"
        rejects({"type": "mode.set", "args": {"mode": "turbo"}}, Reject.OUT_OF_RANGE)
        rejects({"type": "mode.set", "args": {"mode": 3}}, Reject.MALFORMED)

    def test_command_ids_are_unique(self):
        first = parse_command({"type": "motion.stop"})
        second = parse_command({"type": "motion.stop"})
        assert first.command_id != second.command_id

    def test_payload_command_id_is_kept(self):
        command = parse_command({"type": "motion.stop", "command_id": "abc123"})
        assert command.command_id == "abc123"

    def test_source_is_recorded(self):
        command = parse_command({"type": "motion.stop"}, source="telegram:42")
        assert command.source == "telegram:42"

    def test_motion_helper(self):
        assert parse_command({"type": "motion.right"}).is_motion
        assert not parse_command({"type": "motion.stop"}).is_motion

    def test_ack_shape(self):
        command = parse_command({"type": "motion.stop"})
        assert command.to_dict()["type"] == "motion.stop"
        assert isinstance(Command(type=CommandType.ESTOP).to_dict(), dict)


if __name__ == "__main__":
    unittest.main()
