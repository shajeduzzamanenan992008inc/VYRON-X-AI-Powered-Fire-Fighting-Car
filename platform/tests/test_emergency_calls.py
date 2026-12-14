import unittest

from vyron.device import Telemetry
from vyron.emergency_calls import (
    EmergencyCallEngine,
    EmergencyContact,
    EmergencyEvent,
    EmergencyPolicy,
    EmergencyType,
)
from vyron.telephony import TelephonyManager, TelephonyConfig


class EmergencyTest(unittest.TestCase):
    def setUp(self):
        self.clock = [5000]
        self.mgr = TelephonyManager(
            config=TelephonyConfig(call_cooldown_ms=1000),
            now_ms_fn=lambda: self.clock[0],
        )
        self.policy = EmergencyPolicy(
            contacts=[
                EmergencyContact(number="+1", label="primary", language="en", priority=0),
                EmergencyContact(number="+2", label="secondary", language="bn", priority=1),
            ],
            cooldown_ms=1000,
        )
        self.engine = EmergencyCallEngine(self.mgr, self.policy)

    def test_fire_confirmed_calls_contacts(self):
        from vyron.telephony import CallSeverity
        t = Telemetry(fire_class="A", battery_v=12.0, battery_valid=True, temperature_c=30.0)
        event = EmergencyEvent("e1", EmergencyType.FIRE_CONFIRMED, CallSeverity.CRITICAL, t, 5000)
        called = self.engine.trigger(event)
        self.assertEqual(sorted(called), ["+1", "+2"])

    def test_duplicate_event_suppressed(self):
        from vyron.telephony import CallSeverity
        t = Telemetry(fire_class="A", battery_v=12.0, battery_valid=True, temperature_c=30.0)
        event = EmergencyEvent("e1", EmergencyType.FIRE_CONFIRMED, CallSeverity.CRITICAL, t, 5000)
        self.engine.trigger(event)
        called = self.engine.trigger(event)
        self.assertEqual(called, [])

    def test_invalid_event_rejected(self):
        from vyron.telephony import CallSeverity
        t = Telemetry(fire_class="UNKNOWN", battery_v=12.0, battery_valid=True, temperature_c=30.0)
        event = EmergencyEvent("e2", EmergencyType.FIRE_CONFIRMED, CallSeverity.CRITICAL, t, 5000)
        called = self.engine.trigger(event)
        self.assertEqual(called, [])

    def test_low_battery_validation(self):
        from vyron.telephony import CallSeverity
        t = Telemetry(battery_v=12.0, battery_valid=True)
        event = EmergencyEvent("e3", EmergencyType.LOW_BATTERY, CallSeverity.WARNING, t, 5000)
        called = self.engine.trigger(event)
        self.assertEqual(called, [])
        t2 = Telemetry(battery_v=9.0, battery_valid=True)
        event2 = EmergencyEvent("e4", EmergencyType.LOW_BATTERY, CallSeverity.WARNING, t2, 5000)
        called2 = self.engine.trigger(event2)
        self.assertTrue(len(called2) > 0)

    def test_message_templates(self):
        msg = self.engine.message_for(EmergencyType.ESTOP)
        self.assertIn("emergency stop", msg.lower())


if __name__ == "__main__":
    unittest.main()
