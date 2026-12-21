"""Phase 15 SIM800L AT parsing and state-machine tests (no hardware)."""

import unittest

from vyron.sim800l import (
    ATCommandMachine, SMSMessage, ModemState, RegistrationStatus,
    parse_network_registration, parse_caller_id, parse_dtmf,
    parse_sms_unsolicited, validate_phone_number, validate_sms_body,
)


class Sim800LParserTest(unittest.TestCase):
    def test_network_registration(self):
        self.assertEqual(
            parse_network_registration("AT+CREG?\r\n+CREG: 0,1\r\nOK"),
            RegistrationStatus.REGISTERED_HOME,
        )
        self.assertEqual(
            parse_network_registration("+CREG: 0,5"),
            RegistrationStatus.REGISTERED_ROAMING,
        )
        self.assertEqual(
            parse_network_registration("+CREG: 0,3"),
            RegistrationStatus.DENIED,
        )

    def test_caller_id_and_dtmf(self):
        self.assertEqual(parse_caller_id('+CLIP: "+8801712345678",145'), "+8801712345678")
        self.assertEqual(parse_dtmf("+DTMF: 1"), "1")
        self.assertIsNone(parse_dtmf("OK"))

    def test_sms_parsing(self):
        lines = [
            '+CMT: "+8801712345678","","21/12/21,10:00:00+24"',
            "FIRE ALERT",
        ]
        sms = parse_sms_unsolicited(lines)
        self.assertEqual(sms.sender, "+8801712345678")
        self.assertEqual(sms.body, "FIRE ALERT")

    def test_validation(self):
        self.assertTrue(validate_phone_number("+8801712345678"))
        self.assertFalse(validate_phone_number("8801712345678"))
        self.assertTrue(validate_sms_body("hello"))
        self.assertFalse(validate_sms_body(""))

    def test_machine_connect_and_register(self):
        clock = [0.0]
        machine = ATCommandMachine(clock=lambda: clock[0])
        machine.connect()
        self.assertEqual(machine.state, ModemState.STARTING)
        machine.feed("OK")
        machine.feed("OK")
        machine.feed("OK")
        machine.feed("OK")
        self.assertEqual(machine.state, ModemState.READY)
        machine.feed("+CREG: 0,1")
        self.assertEqual(machine.state, ModemState.REGISTERED)
        self.assertEqual(machine.registration, RegistrationStatus.REGISTERED_HOME)
        self.assertTrue(machine.is_ready())

    def test_command_timeout_marks_error(self):
        clock = [0.0]
        machine = ATCommandMachine(clock=lambda: clock[0])
        machine.connect()
        machine.tick()
        clock[0] = 10.0
        events = machine.tick()
        self.assertTrue(any("timeout" in event for event in events))
        self.assertEqual(machine.state, ModemState.ERROR)

    def test_pending_count_and_caller_event(self):
        machine = ATCommandMachine()
        machine.connect()
        self.assertGreater(machine.pending_count, 0)
        events = machine.feed("+CLIP: \"+8801712345678\",145")
        self.assertIn("caller_id:+8801712345678", events)


if __name__ == "__main__":
    unittest.main()
