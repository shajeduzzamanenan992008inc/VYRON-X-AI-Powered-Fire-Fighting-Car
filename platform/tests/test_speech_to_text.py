import unittest

from vyron.cloud_ai import AIConfigError, AIProviderError, transcribe_audio


class SpeechToTextTests(unittest.TestCase):
    def test_audio_transcription_uses_automatic_language_detection(self):
        captured = {}

        def transport(url, body, headers, timeout):
            captured.update(url=url, body=body, headers=headers, timeout=timeout)
            return {"text": "ফায়ার সেন্সর সতর্কতা"}

        transcript = transcribe_audio(
            "test-secret", b"fake-webm-data", "audio/webm", transport=transport
        )
        self.assertEqual(transcript, "ফায়ার সেন্সর সতর্কতা")
        self.assertIn("/audio/transcriptions", captured["url"])
        self.assertIn(b'name="model"', captured["body"])
        self.assertIn(b"gpt-4o-mini-transcribe", captured["body"])
        self.assertNotIn(b'name="language"', captured["body"])
        self.assertEqual(captured["headers"]["Authorization"], "Bearer test-secret")
        boundary = captured["headers"]["Content-Type"].split("boundary=", 1)[1]
        body = captured["body"]
        # Boundaries and header separators must be real CRLF bytes, never
        # literal backslash-r/backslash-n text.
        self.assertNotIn(b"\\r\\n", body)
        self.assertTrue(body.startswith(("--" + boundary + "\r\n").encode("ascii")))
        self.assertTrue(body.endswith(("\r\n--" + boundary + "--\r\n").encode("ascii")))
        self.assertIn(
            ("--" + boundary + "\r\nContent-Disposition: form-data; name=\"file\"; "
             "filename=\"vyron-audio.webm\"\r\nContent-Type: audio/webm\r\n\r\n").encode("ascii")
            + b"fake-webm-data"
            + ("\r\n--" + boundary + "--\r\n").encode("ascii"),
            body,
        )
        fields = body.split(("--" + boundary).encode("ascii"))
        self.assertEqual(len(fields), 5)  # preamble empty, 3 parts, epilogue
        self.assertTrue(fields[-1].startswith(b"--\r\n"))

    def test_audio_size_and_mime_are_validated(self):
        with self.assertRaises(AIProviderError):
            transcribe_audio("key", b"", "audio/webm")
        with self.assertRaises(AIProviderError):
            transcribe_audio("key", b"audio", "application/octet-stream")

    def test_placeholder_api_key_is_rejected(self):
        with self.assertRaises(AIConfigError):
            transcribe_audio("CHANGE_ME", b"audio", "audio/webm")


if __name__ == "__main__":
    unittest.main()
