import unittest

from vyron.caller_auth import AuthorizedCaller, CallerAuthenticator, CallerRole


class AuthTest(unittest.TestCase):
    def setUp(self):
        self.auth = CallerAuthenticator(max_attempts=2, lockout_ms=1000)
        self.auth.register(AuthorizedCaller(number="+1", label="admin", role=CallerRole.ADMIN, pin="1234", language="bn"))
        self.auth.register(AuthorizedCaller(number="+2", label="viewer", role=CallerRole.VIEWER))

    def test_authorized_number(self):
        self.assertTrue(self.auth.is_authorized_number("+1"))
        self.assertFalse(self.auth.is_authorized_number("+9"))

    def test_start_session(self):
        session = self.auth.start_session("+1", 1000)
        self.assertIsNotNone(session)
        self.assertEqual(session.role, CallerRole.ADMIN)
        self.assertFalse(session.pin_verified)

    def test_pin_success(self):
        self.auth.start_session("+1", 1000)
        ok, detail = self.auth.verify_pin("+1", "1234", 1000)
        self.assertTrue(ok)
        self.assertTrue(self.auth.is_authenticated("+1", 1000, "motion"))

    def test_pin_failure_lockout(self):
        self.auth.start_session("+1", 1000)
        self.auth.verify_pin("+1", "0000", 1000)
        ok, detail = self.auth.verify_pin("+1", "0000", 1000)
        self.assertFalse(ok)
        self.assertIn("locked", detail)
        # locked
        ok, detail = self.auth.verify_pin("+1", "1234", 1000)
        self.assertFalse(ok)

    def test_no_pin_caller(self):
        self.auth.start_session("+2", 1000)
        session = self.auth.session("+2")
        self.assertTrue(session.pin_verified)

    def test_revoke(self):
        self.assertTrue(self.auth.revoke("+2"))
        self.assertFalse(self.auth.is_authorized_number("+2"))

    def test_permission_check(self):
        session = self.auth.start_session("+2", 1000)
        self.assertFalse(session.has("motion"))
        admin = self.auth.start_session("+1", 1000)
        self.auth.verify_pin("+1", "1234", 1000)
        self.assertTrue(self.auth.is_authenticated("+1", 1000, "motion"))



if __name__ == "__main__":
    unittest.main()
