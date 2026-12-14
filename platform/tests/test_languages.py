import unittest

from vyron.languages import (
    LanguageRegistry,
    TextLanguageDetector,
    should_switch,
    DTMF_LANGUAGE_MENU,
)


class LanguageTest(unittest.TestCase):
    def setUp(self):
        self.reg = LanguageRegistry()

    def test_default_languages_present(self):
        self.assertIn("en", self.reg.codes())
        self.assertIn("bn", self.reg.codes())
        self.assertIn("hi", self.reg.codes())

    def test_supports(self):
        self.assertTrue(self.reg.supports_asr("en"))
        self.assertTrue(self.reg.supports_tts("en"))
        self.assertFalse(self.reg.supports_asr("zz"))

    def test_best_voice(self):
        self.assertIsNotNone(self.reg.best_voice("en"))
        self.assertIsNone(self.reg.best_voice("zz"))

    def test_status_table(self):
        table = self.reg.status_table()
        self.assertIn("en", table)
        self.assertEqual(table["en"]["status"], "verified")

    def test_detect_bengali_script(self):
        det = TextLanguageDetector(self.reg)
        res = det.detect("তোমার ব্যাটারি কত")
        self.assertEqual(res.code, "bn")
        self.assertGreater(res.confidence, 0.5)

    def test_detect_hindi_script(self):
        det = TextLanguageDetector(self.reg)
        res = det.detect("बैटरी कितनी है")
        self.assertEqual(res.code, "hi")

    def test_detect_english_default(self):
        det = TextLanguageDetector(self.reg)
        res = det.detect("what is the battery level")
        self.assertEqual(res.code, "en")

    def test_should_switch(self):
        from vyron.languages import LanguageDetectionResult
        cur = "bn"
        det = LanguageDetectionResult("en", 0.9)
        self.assertTrue(should_switch(cur, det))
        low = LanguageDetectionResult("en", 0.3)
        self.assertFalse(should_switch(cur, low))

    def test_dtmf_menu(self):
        self.assertEqual(DTMF_LANGUAGE_MENU["2"], "bn")
        self.assertEqual(DTMF_LANGUAGE_MENU["1"], "en")


if __name__ == "__main__":
    unittest.main()
