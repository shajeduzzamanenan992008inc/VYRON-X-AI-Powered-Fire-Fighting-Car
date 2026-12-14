import unittest
import time

from vyron.telephony import (
    CallDirection,
    CallState,
    TelephonyConfig,
    TelephonyManager,
)
from vyron.caller_auth import AuthorizedCaller, CallerAuthenticator, CallerRole


class FakeBackend:
    def __init__(self):
        self.ringing = False
        self.in_call = False
        self.last_dial = None
        self.answered = False
        self.hung_up = False
        self.caller = ""

    def dial(self, number):
        self.last_dial = number
        self.in_call = True
        return True

    def answer(self):
        self.answered = True
        self.in_call = True
        return True

    def hangup(self):
        self.hung_up = True
        self.in_call = False
        return True

    def is_ringing(self):
        return self.ringing

    def is_in_call(self):
        return self.in_call

    def caller_id(self):
        return self.caller


class TelephonyTest(unittest.TestCase):
    def setUp(self):
        self.clock = [1000]
        self.backend = FakeBackend()
        self.auth = CallerAuthenticator()
        self.auth.register(AuthorizedCaller(number="+8801712345678", label="op", role=CallerRole.OPERATOR, language="bn"))
        self.mgr = TelephonyManager(
            config=TelephonyConfig(auto_answer=False, manual_answer=True, ring_timeout_ms=5000),
            auth=self.auth,
            backend=self.backend,
            now_ms_fn=lambda: self.clock[0],
        )

    def test_unauthorized_incoming_rejected(self):
        self.backend.caller = "+8801999999999"
        call = self.mgr.on_ring("+8801999999999")
        self.assertIsNotNone(call)
        self.assertEqual(call.outcome.value, "unauthorized")

    def test_authorized_incoming_rings(self):
        call = self.mgr.on_ring("+8801712345678")
        self.assertEqual(call.state, CallState.RINGING)
        self.assertEqual(self.mgr.active_call(), call)

    def test_answer_incoming(self):
        call = self.mgr.on_ring("+8801712345678")
        ok = self.mgr.answer_incoming(call)
        self.assertTrue(ok)
        self.assertEqual(call.state, CallState.DETECTING_LANGUAGE)
        self.assertTrue(call.auth_verified)

    def test_pin_verification(self):
        auth = CallerAuthenticator()
        auth.register(AuthorizedCaller(number="+1", label="a", role=CallerRole.OPERATOR, pin="1234"))
        mgr = TelephonyManager(auth=auth, now_ms_fn=lambda: 1000)
        mgr.on_ring("+1")
        mgr.answer_incoming()
        ok, detail = mgr.verify_caller_pin("9999")
        self.assertFalse(ok)
        ok, detail = mgr.verify_caller_pin("1234")
        self.assertTrue(ok)
        self.assertEqual(mgr.active_call().state, CallState.DETECTING_LANGUAGE)

    def test_ring_timeout(self):
        call = self.mgr.on_ring("+8801712345678")
        self.clock[0] = 1000 + 6000
        self.mgr.update()
        self.assertEqual(call.outcome.value, "no_answer")

    def test_outgoing_call(self):
        call = self.mgr.request_outgoing("+8801700000000", "fire", event_id="e1")
        self.assertIsNotNone(call)
        self.assertEqual(self.backend.last_dial, "+8801700000000")

    def test_duplicate_event_suppressed(self):
        self.mgr.request_outgoing("+8801700000000", "fire", event_id="e1")
        second = self.mgr.request_outgoing("+8801700000000", "fire", event_id="e1")
        self.assertIsNone(second)

    def test_cooldown(self):
        self.mgr.request_outgoing("+8801700000000", "fire", event_id="e1")
        self.clock[0] = 1000 + 1000
        second = self.mgr.request_outgoing("+8801700000000", "fire", event_id="e2")
        self.assertIsNone(second)

    def test_status(self):
        self.mgr.on_ring("+8801712345678")
        st = self.mgr.status()
        self.assertEqual(st["state"], "RINGING")
        self.assertEqual(st["number"], "+8801712345678")


if __name__ == "__main__":
    unittest.main()
