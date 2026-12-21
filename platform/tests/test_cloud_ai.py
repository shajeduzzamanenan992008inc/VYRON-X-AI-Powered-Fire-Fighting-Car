import unittest
from unittest.mock import patch
from urllib.parse import urlparse

from vyron.cloud_ai import (
    AIConfigError, AIProviderError, CloudTextAI, _post_json, create_provider,
)
from vyron.voice import ConversationContext


class CloudAITest(unittest.TestCase):
    def setUp(self):
        self.context = ConversationContext(
            vehicle_id="VYRON-X", battery_v=12.2, battery_valid=True,
            fire_class="UNKNOWN", flame=[False, False, False], simulated=True,
        )

    def test_openai_request_uses_live_context(self):
        captured = {}
        def transport(url, payload, headers, timeout):
            captured.update(url=url, payload=payload, headers=headers, timeout=timeout)
            return {"output": [{"type": "message", "content": [
                {"type": "output_text", "text": "Battery is 12.2 volts."}
            ]}]}
        provider = CloudTextAI("openai", "secret", "test-model", transport=transport)
        self.assertEqual(provider.converse("What is my battery?", self.context, "en"),
                         "Battery is 12.2 volts.")
        self.assertIn("12.20 V", captured["payload"]["instructions"])
        self.assertEqual(captured["url"], "https://api.openai.com/v1/responses")
        self.assertEqual(captured["payload"]["input"], "What is my battery?")
        self.assertEqual(captured["headers"]["Authorization"], "Bearer secret")

    def test_gemini_request_uses_api_key_header(self):
        captured = {}
        def transport(url, payload, headers, timeout):
            captured.update(url=url, headers=headers)
            return {"candidates": [{"content": {"parts": [{"text": "সব ঠিক আছে।"}]}}]}
        provider = CloudTextAI("gemini", "secret", "test-model", transport=transport)
        self.assertEqual(provider.converse("অবস্থা কী?", self.context, "bn"), "সব ঠিক আছে।")
        self.assertIn(":generateContent", captured["url"])
        self.assertEqual(captured["headers"]["x-goog-api-key"], "secret")

    def test_auto_returns_none_without_credentials(self):
        self.assertIsNone(create_provider({}))
        self.assertIsNone(create_provider({
            "OPENAI_API_KEY": "CHANGE_ME", "GOOGLE_AI_API_KEY": "CHANGE_ME"
        }))

    def test_auto_fails_over_from_gemini_to_openai(self):
        requests = []

        def transport(url, payload, headers, timeout):
            requests.append(url)
            if urlparse(url).hostname == "generativelanguage.googleapis.com":
                raise AIProviderError("Gemini unavailable")
            return {"output_text": "OpenAI fallback response."}

        provider = create_provider({
            "VYRON_AI_PROVIDER": "auto",
            "GOOGLE_AI_API_KEY": "gemini-test-key",
            "OPENAI_API_KEY": "openai-test-key",
        }, transport=transport)

        self.assertEqual(provider.provider_name, "gemini")
        self.assertEqual(provider.fallback_provider_names, ("openai",))
        self.assertEqual(
            provider.converse("hello", self.context, "en"),
            "OpenAI fallback response.",
        )
        self.assertIn("generativelanguage.googleapis.com", requests[0])
        self.assertEqual(requests[1], "https://api.openai.com/v1/responses")
        self.assertEqual(provider.last_provider_name, "openai")

    def test_auto_fails_over_when_gemini_response_is_malformed(self):
        def transport(url, payload, headers, timeout):
            if urlparse(url).hostname == "generativelanguage.googleapis.com":
                return {"candidates": [{"content": {"parts": None}}]}
            return {"output_text": "OpenAI fallback response."}

        provider = create_provider({
            "GOOGLE_AI_API_KEY": "gemini-test-key",
            "OPENAI_API_KEY": "openai-test-key",
        }, transport=transport)

        self.assertEqual(
            provider.converse("hello", self.context, "en"),
            "OpenAI fallback response.",
        )
        self.assertEqual(provider.last_provider_name, "openai")

    def test_auto_fails_over_for_visual_advisory(self):
        jpeg = b"\xff\xd8sample-jpeg\xff\xd9"

        def transport(url, payload, headers, timeout):
            if urlparse(url).hostname == "generativelanguage.googleapis.com":
                raise AIProviderError("Gemini unavailable")
            return {"output_text": "Possible haze; human inspection required."}

        provider = create_provider({
            "GOOGLE_AI_API_KEY": "gemini-test-key",
            "OPENAI_API_KEY": "openai-test-key",
        }, transport=transport)

        result = provider.analyze_image(jpeg, telemetry={}, language="en")
        self.assertIn("human inspection", result)
        self.assertEqual(provider.last_provider_name, "openai")

    def test_auto_surfaces_failure_when_all_providers_fail(self):
        def transport(url, payload, headers, timeout):
            raise AIProviderError("provider unavailable")

        provider = create_provider({
            "GOOGLE_AI_API_KEY": "gemini-test-key",
            "OPENAI_API_KEY": "openai-test-key",
        }, transport=transport)

        with self.assertRaisesRegex(AIProviderError, "all configured AI providers failed"):
            provider.converse("hello", self.context, "en")

    def test_auto_does_not_retry_invalid_input(self):
        calls = []
        provider = create_provider({
            "GOOGLE_AI_API_KEY": "gemini-test-key",
            "OPENAI_API_KEY": "openai-test-key",
        }, transport=lambda *args: calls.append(args))

        with self.assertRaisesRegex(AIProviderError, "question is empty"):
            provider.converse("", self.context, "en")
        self.assertEqual(calls, [])

    def test_explicit_provider_does_not_enable_auto_fallback(self):
        provider = create_provider({
            "VYRON_AI_PROVIDER": "openai",
            "GOOGLE_AI_API_KEY": "gemini-test-key",
            "OPENAI_API_KEY": "openai-test-key",
        }, transport=lambda *args: {"output_text": "ok"})
        self.assertIsInstance(provider, CloudTextAI)

    def test_explicit_provider_requires_key(self):
        with self.assertRaises(AIConfigError):
            create_provider({"VYRON_AI_PROVIDER": "openai"})

    def test_invalid_timeout_is_rejected(self):
        with self.assertRaises(AIConfigError):
            create_provider({
                "VYRON_AI_PROVIDER": "openai", "OPENAI_API_KEY": "x",
                "VYRON_AI_TIMEOUT_SECONDS": "bad",
            })

    def test_openai_image_analysis_sends_jpeg_to_responses_api(self):
        import base64
        captured = {}
        jpeg = b"\xff\xd8sample-jpeg\xff\xd9"
        def transport(url, payload, headers, timeout):
            captured.update(url=url, payload=payload, headers=headers)
            return {"output": [{"type": "message", "content": [
                {"type": "output_text", "text": "Possible haze; human inspection required."}
            ]}]}
        provider = CloudTextAI("openai", "secret", "test-vision-model", transport=transport)
        result = provider.analyze_image(jpeg, telemetry={"flame":[True,False,False]}, language="bn")
        self.assertIn("human inspection", result)
        self.assertEqual(captured["url"], "https://api.openai.com/v1/responses")
        content = captured["payload"]["input"][0]["content"]
        self.assertEqual(content[1]["type"], "input_image")
        self.assertEqual(base64.b64decode(content[1]["image_url"].split(",",1)[1]), jpeg)
        self.assertEqual(captured["headers"]["Authorization"], "Bearer secret")

    def test_gemini_image_analysis_uses_inline_data(self):
        captured = {}
        jpeg = b"\xff\xd8sample-jpeg\xff\xd9"
        def transport(url, payload, headers, timeout):
            captured.update(url=url, payload=payload, headers=headers)
            return {"candidates":[{"content":{"parts":[{"text":"সম্ভাব্য ধোঁয়া; যাচাই প্রয়োজন।"}]}}]}
        provider = CloudTextAI("gemini", "secret", "test-vision-model", transport=transport)
        result = provider.analyze_image(jpeg, telemetry={}, language="bn")
        self.assertIn("যাচাই", result)
        image_part = captured["payload"]["contents"][0]["parts"][1]
        self.assertEqual(image_part["inline_data"]["mime_type"], "image/jpeg")
        self.assertEqual(captured["headers"]["x-goog-api-key"], "secret")

    def test_image_input_must_be_complete_bounded_jpeg(self):
        provider = CloudTextAI(
            "openai", "secret", "test-model",
            transport=lambda *args: {"output_text":"ok"},
        )
        with self.assertRaises(AIProviderError):
            provider.analyze_image(b"not-jpeg")
        with self.assertRaises(AIProviderError):
            provider.analyze_image(b"\xff\xd8" + b"x"*(8*1024*1024) + b"\xff\xd9")

    def test_question_length_is_bounded(self):
        provider = CloudTextAI(
            "openai", "secret", "test-model",
            transport=lambda *args: {"choices": [{"message": {"content": "ok"}}]},
        )
        with self.assertRaises(AIProviderError):
            provider.converse("x" * 4001, self.context, "en")

    def test_cloud_ai_response_body_is_bounded(self):
        class OversizedResponse:
            headers = {}

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self, size):
                self.requested_size = size
                return b"x" * size

        response = OversizedResponse()
        with patch("vyron.cloud_ai.urllib.request.urlopen", return_value=response):
            with self.assertRaisesRegex(AIProviderError, "exceeds size limit"):
                _post_json("https://provider.invalid", {}, {}, 1)
        self.assertEqual(response.requested_size, 2 * 1024 * 1024 + 1)

    def test_cloud_ai_declared_oversized_response_is_rejected_without_reading(self):
        class OversizedResponse:
            headers = {"Content-Length": str(2 * 1024 * 1024 + 1)}

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self, size):
                raise AssertionError("oversized response should not be read")

        with patch("vyron.cloud_ai.urllib.request.urlopen", return_value=OversizedResponse()):
            with self.assertRaisesRegex(AIProviderError, "exceeds size limit"):
                _post_json("https://provider.invalid", {}, {}, 1)


if __name__ == "__main__":
    unittest.main()
