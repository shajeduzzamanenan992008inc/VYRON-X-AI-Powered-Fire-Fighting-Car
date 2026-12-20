"""Tests for the SIM800L serial bridge without physical hardware."""

import base64
import queue
import threading
import unittest

from vyron.console_link import ConsoleDevice
from vyron.protocol import Command, CommandType, Reject


class FakeSerial:
    def __init__(self, drop_first_ack=False):
        self.lines = queue.Queue()
        self.closed = False
        self.writes = []
        self.drop_first_ack = drop_first_ack
        self.command_ids_seen = set()

    def write(self, payload):
        self.writes.append(payload)
        command = payload.decode("ascii").strip()
        if command.startswith("!"):
            parts = command[1:].split()
            command_id, verb = parts[0], parts[1]
            if self.drop_first_ack and command_id not in self.command_ids_seen:
                self.command_ids_seen.add(command_id)
                return len(payload)
            if verb == "MODE" and len(parts) > 2 and parts[2] == "AUTONOMOUS":
                self.lines.put(
                    f"VX_ACK {command_id} ERR AUTONOMOUS_NOT_IMPLEMENTED\n".encode()
                )
                return len(payload)
            if verb == "DRIVE" and len(parts) > 2 and parts[2] == "LEFT":
                self.lines.put(
                    f"VX_ACK {command_id} ERR SAFETY_LOCKED\n".encode()
                )
                return len(payload)
            if verb == "MODE":
                detail = "MODE_SET"
            elif verb == "WIFI_SET":
                detail = "WIFI_STORED_REBOOT_REQUIRED"
            elif verb == "DRIVE":
                detail = "STOPPED" if len(parts) > 2 and parts[2] == "STOP" else "DRIVE_ACCEPTED"
            elif verb == "PUMP_ON":
                detail = "PUMP_TEST_STARTED"
            elif verb == "NOZZLE_SET":
                detail = "NOZZLE_SET"
            else:
                detail = verb + "_ACCEPTED"
            self.lines.put(f"VX_ACK {command_id} OK {detail}\n".encode())
            if verb in ("ANSWER", "CALL"):
                self.lines.put(b"VX_CALL_ACTIVE\n")
            elif verb == "HANGUP":
                self.lines.put(b"VX_CALL_END\n")
        return len(payload)

    def readline(self):
        try:
            return self.lines.get(timeout=0.05)
        except queue.Empty:
            return b""

    def flush(self):
        return None

    def close(self):
        self.closed = True


class ConsoleTelephonyTest(unittest.TestCase):
    def setUp(self):
        self.device = ConsoleDevice("fake")
        self.device._serial = FakeSerial()
        self.device._stop.clear()
        self.device._reader = threading.Thread(target=self.device._read_loop, daemon=True)
        self.device._reader.start()

    def tearDown(self):
        self.device.close()

    def wait_until(self, predicate):
        for _ in range(50):
            if predicate():
                return True
            threading.Event().wait(0.01)
        return False

    def test_dial_requires_e164_and_matching_firmware_ack(self):
        self.assertFalse(self.device.dial("not-a-number"))
        self.assertTrue(self.device.dial("+8801712345678"))
        self.assertTrue(self.wait_until(self.device.is_in_call))

    def test_answer_and_hangup_use_acknowledged_commands(self):
        self.assertTrue(self.device.answer())
        self.assertTrue(self.wait_until(self.device.is_in_call))
        self.assertTrue(self.device.hangup())
        self.assertTrue(self.wait_until(lambda: not self.device.is_in_call()))

    def test_wifi_provisioning_validates_and_sends_acknowledged_command(self):
        self.assertFalse(self.device.provision_wifi("", "password123", "a" * 32))
        self.assertFalse(self.device.provision_wifi("SSID", "short", "a" * 32))
        self.assertTrue(self.device.provision_wifi(
            "VYRON_LAB", "secure-pass-123", "abcdefghijklmnopqrstuvwxyz123456"
        ))
        wire = self.device._serial.writes[-1].decode("ascii").strip()
        self.assertIn(" WIFI_SET ", wire)
        self.assertEqual(self.device.last_command_detail(), "WIFI_STORED_REBOOT_REQUIRED")
        encoded = wire.split(" WIFI_SET ", 1)[1]
        raw = base64.b64decode(encoded).decode("utf-8")
        self.assertEqual(raw.split("\n"), [
            "VYRON_LAB", "secure-pass-123", "abcdefghijklmnopqrstuvwxyz123456"
        ])
        self.assertNotIn("secure-pass-123", wire)

    def test_wifi_provisioning_sends_encoded_payload_with_ack(self):
        self.assertFalse(self.device.provision_wifi("", "password123", "a" * 32))
        self.assertFalse(self.device.provision_wifi("SSID", "short", "a" * 32))
        self.assertTrue(self.device.provision_wifi(
            "VYRON_LAB", "secure-pass-123", "abcdefghijklmnopqrstuvwxyz123456"
        ))
        wire = self.device._serial.writes[-1].decode("ascii").strip()
        self.assertIn(" WIFI_SET ", wire)

    def test_mode_set_uses_firmware_ack_and_autonomous_is_refused(self):
        supported = self.device.apply(
            Command(CommandType.MODE_SET, {"mode": "assisted"})
        )
        self.assertTrue(supported["ok"])
        wire = self.device._serial.writes[-1].decode("ascii").strip()
        self.assertRegex(wire, r"^!\d+ MODE ASSISTED$")

        autonomous = self.device.apply(
            Command(CommandType.MODE_SET, {"mode": "autonomous"})
        )
        self.assertFalse(autonomous["ok"])
        self.assertEqual(autonomous["reason"], Reject.NOT_IMPLEMENTED.value)

        bad = self.device.apply(Command(CommandType.MODE_SET, {"mode": "warp"}))
        self.assertFalse(bad["ok"])
        self.assertEqual(bad["reason"], Reject.OUT_OF_RANGE.value)

    def test_motion_uses_acknowledged_drive_command_with_speed(self):
        result = self.device.apply(
            Command(CommandType.MOTION_FORWARD, {"speed": 45})
        )
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["detail"], "DRIVE_ACCEPTED")
        wire = self.device._serial.writes[-1].decode("ascii").strip()
        self.assertRegex(wire, r"^!\d+ DRIVE FORWARD 45$")

        stop = self.device.apply(Command(CommandType.MOTION_STOP, {}))
        self.assertTrue(stop["ok"], stop)
        self.assertEqual(stop["detail"], "STOPPED")
        self.assertRegex(
            self.device._serial.writes[-1].decode("ascii").strip(),
            r"^!\d+ DRIVE STOP$",
        )

    def test_timeout_retries_only_idempotent_stop_with_same_request_id(self):
        serial_port = FakeSerial(drop_first_ack=True)
        self.device._serial = serial_port
        self.device.ACK_TIMEOUT_SECONDS = 0.1
        result = self.device.apply(Command(CommandType.MOTION_STOP, {}))
        self.assertTrue(result["ok"], result)
        attempts = [item.decode("ascii").strip() for item in serial_port.writes]
        self.assertEqual(len(attempts), 2)
        self.assertEqual(attempts[0], attempts[1])

    def test_timeout_does_not_retry_non_idempotent_motion(self):
        serial_port = FakeSerial(drop_first_ack=True)
        self.device._serial = serial_port
        self.device.ACK_TIMEOUT_SECONDS = 0.01
        result = self.device.apply(
            Command(CommandType.MOTION_FORWARD, {"speed": 40})
        )
        self.assertFalse(result["ok"])
        self.assertEqual(len(serial_port.writes), 1)

    def test_pump_and_nozzle_use_acknowledged_bridge_commands(self):
        nozzle = self.device.apply(Command(CommandType.NOZZLE_SET, {"angle": 75}))
        self.assertTrue(nozzle["ok"], nozzle)
        self.assertEqual(nozzle["detail"], "NOZZLE_SET")
        self.assertRegex(
            self.device._serial.writes[-1].decode("ascii").strip(),
            r"^!\d+ NOZZLE_SET 75$",
        )

        pump_on = self.device.apply(Command(CommandType.PUMP_ON, {}))
        self.assertTrue(pump_on["ok"], pump_on)
        self.assertEqual(pump_on["detail"], "PUMP_TEST_STARTED")

        pump_off = self.device.apply(Command(CommandType.PUMP_OFF, {}))
        self.assertTrue(pump_off["ok"], pump_off)
        self.assertRegex(
            self.device._serial.writes[-1].decode("ascii").strip(),
            r"^!\d+ PUMP_OFF$",
        )

    def test_firmware_refusal_is_mapped_not_reported_as_success(self):
        result = self.device.apply(
            Command(CommandType.MOTION_LEFT, {"speed": 40})
        )
        self.assertFalse(result["ok"])
        self.assertEqual(result["reason"], Reject.SAFETY_INTERLOCK.value)
        self.assertEqual(result["detail"], "SAFETY_LOCKED")

    def test_telemetry_carries_firmware_speed_mode_and_distance_validity(self):
        self.device._serial.lines.put(
            b"T=500 state=NAVIGATION flame=000 conf=0 gas=0 motor=FORWARD speed=55 "
            b"mode=ASSISTED pump=0 servo=90 faults=0x0 batt=12.10 dist=42 distv=1\n"
        )
        self.assertTrue(self.wait_until(
            lambda: self.device.telemetry().speed_pct == 55
        ))
        telemetry = self.device.telemetry()
        self.assertEqual(telemetry.mode, "assisted")
        self.assertTrue(telemetry.distance_valid)
        self.assertEqual(telemetry.distance_cm, 42)

    def test_incoming_ring_is_reported_once(self):
        self.device._serial.lines.put(b"VX_RING +8801712345678\n")
        caller = None
        for _ in range(50):
            caller = self.device.pop_ringing_event()
            if caller is not None:
                break
            threading.Event().wait(0.01)
        self.assertEqual(caller, "+8801712345678")
        self.assertIsNone(self.device.pop_ringing_event())


if __name__ == "__main__":
    unittest.main()
