"""Phase 15 vision timeout, provider and model-integrity tests."""

import tempfile
import unittest
from pathlib import Path

from vyron import vision
from vyron.vision import (
    DetectorResult, FrameMeta, ModelUnavailable, VisionPipeline,
    inspect_model_dir, load_detector, load_model_card, preprocess_gray,
)


class Clock:
    def __init__(self):
        self.value = 0.0

    def __call__(self):
        return self.value


class SlowDetector:
    model_id = "slow-detector"
    model_version = "1.0"

    def __init__(self, clock, advance=2.0):
        self.clock = clock
        self.advance = advance

    def detect(self, frame):
        self.clock.value += self.advance
        return DetectorResult("flame", 0.9, self.model_id, self.model_version)

    def health(self):
        return {"ok": True}


class RaisingDetector(SlowDetector):
    def detect(self, frame):
        raise TimeoutError("backend deadline exceeded")


class FakeProvider:
    def __init__(self, detector=None):
        self.detector = detector
        self.calls = []

    def load(self, model_dir, card):
        self.calls.append((model_dir, card["model_id"]))
        return self.detector


def frame():
    return bytes([100] * 32 * 32), FrameMeta(32, 32, "gray8", "f-1", 1)


class VisionTimeoutTest(unittest.TestCase):
    def test_inference_timeout_produces_safe_event(self):
        clock = Clock()
        pipeline = VisionPipeline(
            detector=SlowDetector(clock), inference_timeout_ms=500,
            clock=clock,
        )
        data, meta = frame()
        event = pipeline.process(data, meta)
        self.assertFalse(event.accepted)
        self.assertEqual(event.state, "timeout")
        self.assertEqual(event.actuator_action, "none")
        self.assertEqual(pipeline.errors, 1)
        self.assertEqual(pipeline.status()["thresholds"]["inference_timeout_ms"], 500)

    def test_detector_timeout_exception_is_fail_safe(self):
        pipeline = VisionPipeline(
            detector=RaisingDetector(Clock()), inference_timeout_ms=1000,
            clock=Clock(),
        )
        event = pipeline.process(*frame())
        self.assertFalse(event.accepted)
        self.assertEqual(event.state, "timeout")
        self.assertEqual(event.confidence, 0.0)

    def test_timeout_configuration_is_bounded(self):
        with self.assertRaises(ValueError):
            VisionPipeline(detector=None, inference_timeout_ms=-1)
        with self.assertRaises(ValueError):
            VisionPipeline(detector=None, inference_timeout_ms=30001)

    def test_no_detector_stays_blocked_without_timeout(self):
        pipeline = VisionPipeline(detector=None)
        event = pipeline.process(*frame())
        self.assertFalse(event.accepted)
        self.assertEqual(event.state, "model_unavailable")


class ModelProviderTest(unittest.TestCase):
    def test_provider_is_only_used_after_valid_card(self):
        provider = FakeProvider(detector=SlowDetector(Clock(), advance=0))
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            weights = base / "weights.bin"
            weights.write_bytes(b"not-real-weights")
            import hashlib
            digest = hashlib.sha256(weights.read_bytes()).hexdigest()
            (base / "model_card.json").write_text(
                '{"model_id":"m1","version":"1.0","license":"Apache-2.0",'
                '"weights":"weights.bin","sha256":"%s","input_format":"gray8",'
                '"labels":["flame","smoke","none"],"thresholds":{"min_confidence":0.6}}'
                % digest,
                encoding="utf-8",
            )
            card = load_model_card(base)
            detector = load_detector(provider, base, card)
            self.assertIs(detector, provider.detector)
            self.assertEqual(provider.calls[0][1], "m1")
            status = inspect_model_dir(base)
            self.assertEqual(status["status"], "READY_FOR_BACKEND")
            self.assertFalse(status["validated"])

    def test_provider_without_metadata_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            with self.assertRaises(ModelUnavailable):
                load_detector(FakeProvider(SimpleDetectorMissingId()), base, {
                    "model_id": "m1", "version": "1",
                })

    def test_invalid_provider_detector_is_rejected(self):
        class Bad:
            model_id = "bad"
            model_version = "1"

            def health(self):
                return {}

        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            with self.assertRaises(ModelUnavailable):
                load_detector(FakeProvider(Bad()), base, {"model_id": "m1"})


class SimpleDetectorMissingId:
    model_id = ""
    model_version = "1"

    def detect(self, frame):
        return None

    def health(self):
        return {}


if __name__ == "__main__":
    unittest.main()
