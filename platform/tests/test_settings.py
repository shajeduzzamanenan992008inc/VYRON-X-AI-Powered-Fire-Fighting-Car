import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from vyron.config import load_dotenv
from vyron.settings import SettingsError, SettingsStore


class SettingsStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / ".env"
        self.store = SettingsStore(self.path)

    def tearDown(self):
        self.temp.cleanup()

    def test_save_is_private_and_secret_values_are_masked(self):
        with patch.dict(os.environ, {}, clear=True):
            result = self.store.save({
                "OPENAI_API_KEY": "sk-test-secret",
                "VYRON_AI_PROVIDER": "openai",
                "VYRON_CAMERA_URL": "rtsp://camera.local/stream",
            })
            self.assertTrue(result["restart_required"])
            self.assertTrue(result["configured"]["OPENAI_API_KEY"])
            self.assertNotIn("sk-test-secret", str(result))
            self.assertEqual(os.environ["OPENAI_API_KEY"], "sk-test-secret")
        if os.name == "nt":
            username = os.environ.get("USERNAME")
            if not username:
                try:
                    username = os.getlogin()
                except OSError:
                    username = Path.home().name
            domain = os.environ.get("USERDOMAIN", "")
            account = domain + "\\" + username if domain else username
            result = subprocess.run(
                ["icacls", str(self.path)],
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertIn(account, result.stdout)
            self.assertIn("(F)", result.stdout)
            self.assertNotIn("(I)", result.stdout)
        else:
            self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)

    def test_unknown_keys_and_newline_injection_are_rejected(self):
        with self.assertRaises(SettingsError):
            self.store.save({"PATH": "attacker"})
        with self.assertRaises(SettingsError):
            self.store.save({"OPENAI_API_KEY": "safe\nEVIL=1"})

    def test_phone_numbers_and_provider_values_are_validated(self):
        with self.assertRaises(SettingsError):
            self.store.save({"VYRON_CALLER_ALLOWLIST": "+88017bad"})
        with self.assertRaises(SettingsError):
            self.store.save({"VYRON_AI_PROVIDER": "fake"})
        result = self.store.save({
            "VYRON_CALLER_ALLOWLIST": "+8801712345678,+8801812345678"
        })
        self.assertTrue(result["configured"]["VYRON_CALLER_ALLOWLIST"])

    def test_media_bucket_name_is_validated(self):
        with self.assertRaises(SettingsError):
            self.store.save({"VYRON_SUPABASE_MEDIA_BUCKET": "../public"})
        result = self.store.save({"VYRON_SUPABASE_MEDIA_BUCKET": "vyron-media"})
        self.assertEqual(result["values"]["VYRON_SUPABASE_MEDIA_BUCKET"], "vyron-media")

    def test_device_wifi_credentials_are_validated_and_password_masked(self):
        with self.assertRaises(SettingsError):
            self.store.save({"VYRON_DEVICE_WIFI_SSID": ""})
        with self.assertRaises(SettingsError):
            self.store.save({"VYRON_DEVICE_WIFI_PASSWORD": "short"})
        result = self.store.save({
            "VYRON_DEVICE_WIFI_SSID": "VYRON_LAB",
            "VYRON_DEVICE_WIFI_PASSWORD": "secure-pass-123",
        })
        self.assertTrue(result["configured"]["VYRON_DEVICE_WIFI_PASSWORD"])
        self.assertNotIn("secure-pass-123", str(result))
        self.assertEqual(result["values"]["VYRON_DEVICE_WIFI_SSID"], "VYRON_LAB")

    def test_supabase_anon_key_is_rejected(self):
        with self.assertRaises(SettingsError):
            self.store.save({"SUPABASE_SECRET_KEY": "sb_publishable_not-secret"})

    def test_quoted_values_round_trip_through_dotenv_loader(self):
        value = "Home Network #2's"
        self.store.save({"VYRON_MEDIA_DIR": value})
        with patch.dict(os.environ, {}, clear=True):
            self.assertTrue(load_dotenv(self.path))
            self.assertEqual(os.environ["VYRON_MEDIA_DIR"], value)


if __name__ == "__main__":
    unittest.main()
