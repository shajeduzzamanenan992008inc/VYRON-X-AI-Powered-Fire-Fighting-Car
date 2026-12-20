import os
import tempfile
import unittest
from pathlib import Path

from vyron.config import load_dotenv


class DotEnvTest(unittest.TestCase):
    def test_loads_values_without_overriding_process_environment(self):
        keys = ("VYRON_TEST_ENV_A", "VYRON_TEST_ENV_B")
        previous = {key: os.environ.get(key) for key in keys}
        try:
            with tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / ".env"
                path.write_text(
                    "# comment\nVYRON_TEST_ENV_A=one\nexport VYRON_TEST_ENV_B='two words'\n",
                    encoding="utf-8",
                )
                os.environ["VYRON_TEST_ENV_A"] = "already-set"
                os.environ.pop("VYRON_TEST_ENV_B", None)
                self.assertTrue(load_dotenv(path))
                self.assertEqual(os.environ["VYRON_TEST_ENV_A"], "already-set")
                self.assertEqual(os.environ["VYRON_TEST_ENV_B"], "two words")
        finally:
            for key, value in previous.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value

    def test_missing_file_is_optional(self):
        with tempfile.TemporaryDirectory() as directory:
            self.assertFalse(load_dotenv(Path(directory) / "missing.env"))


if __name__ == "__main__":
    unittest.main()
