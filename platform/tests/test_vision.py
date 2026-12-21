import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from vyron.vision import (
    DetectorResult,
    FrameMeta,
    TemporalValidator,
    VisionPipeline,
    compute_metrics,
    evaluate_manifest,
    inspect_model_dir,
    preprocess_rgb24,
    validate_frame,
)


def raw_frame(width=32, height=32, value=120):
    return bytes([value]) * (width * height)


def rgb_frame(width=32, height=32, r=200, g=100, b=20):
    return bytes([r, g, b]) * (width * height)


class FakeDetector:
    def __init__(self, label="flame", confidence=0.9, fail=False):
        self.label = label
        self.confidence = confidence
        self.fail = fail
        self.calls = 0

    @property
    def model_id(self):
        return "fake-detector"

    @property
    def model_version(self):
        return "0.0-test"

    def detect(self, frame):
        self.calls += 1
        if self.fail:
            raise RuntimeError("inference failed")
        return DetectorResult(self.label, self.confidence, self.model_id, self.model_version)

    def health(self):
        return {"ok": not self.fail}


class VisionValidationTest(unittest.TestCase):
    def test_valid_gray_and_rgb_frames_pass(self):
        self.assertTrue(validate_frame(raw_frame(), FrameMeta(32, 32, "gray8")).accepted)
        self.assertTrue(validate_frame(rgb_frame(), FrameMeta(32, 32, "rgb24")).accepted)
        jpeg = b"\xff\xd8\xff\xe0" + b"0" * 64
        self.assertTrue(validate_frame(jpeg, FrameMeta(64, 64, "jpeg")).accepted)

    def test_invalid_frames_are_rejected(self):
        bad = [
            (b"", FrameMeta(32, 32, "gray8")),
            (b"123", FrameMeta(32, 32, "gray8")),
            (raw_frame(), FrameMeta(32, 32, "bmp")),
            (raw_frame(), FrameMeta(8, 8, "gray8")),
            (b"not-a-jpeg" * 10, FrameMeta(32, 32, "jpeg")),
            (b"not-a-png" * 10, FrameMeta(32, 32, "png")),
            (b"x" * (2 * 1024 * 1024 + 1), FrameMeta(32, 32, "gray8")),
        ]
        for frame, meta in bad:
            self.assertFalse(validate_frame(frame, meta).accepted, meta)
        self.assertFalse(validate_frame("text", FrameMeta(32, 32, "gray8")).accepted)

    def test_rgb_preprocessing_downscales_and_normalizes(self):
        prepared = preprocess_rgb24(rgb_frame(320, 320), 320, 320, target_max=32)
        self.assertLessEqual(prepared.width, 32)
        self.assertLessEqual(prepared.height, 32)
        self.assertTrue(all(0.0 <= value <= 1.0 for value in prepared.pixels))
        self.assertGreater(prepared.mean, 0.0)

    def test_temporal_validator_requires_confirmation_and_release(self):
        validator = TemporalValidator(window=5, confirm_frames=3, release_frames=1)
        self.assertFalse(validator.update("flame", True)[0])
        self.assertFalse(validator.update("flame", True)[0])
        confirmed, changed = validator.update("flame", True)
        self.assertTrue(confirmed)
        self.assertTrue(changed)
        self.assertEqual(validator.label, "flame")
        # Negative frames release the confirmed state.
        for _ in range(5):
            confirmed, _changed = validator.update("none", False)
        self.assertFalse(confirmed)
        self.assertIsNone(validator.label)


class VisionPipelineTest(unittest.TestCase):
    def setUp(self):
        self.meta = FrameMeta(32, 32, "gray8", frame_id="f1")

    def test_pipeline_without_detector_fails_closed_but_advisory_only(self):
        pipeline = VisionPipeline(detector=None)
        event = pipeline.process(raw_frame(), self.meta)
        self.assertFalse(event.accepted)
        self.assertEqual(event.state, "model_unavailable")
        self.assertEqual(event.authority, "advisory_only")
        self.assertEqual(event.actuator_action, "none")
        self.assertEqual(pipeline.frames_processed, 0)
        self.assertEqual(pipeline.frames_rejected, 1)

    def test_temporal_confirmation_emits_advisory_event_only(self):
        pipeline = VisionPipeline(
            detector=FakeDetector("flame", 0.92),
            min_confidence=0.6,
            temporal=TemporalValidator(window=5, confirm_frames=3, release_frames=1),
        )
        events = [pipeline.process(raw_frame(), self.meta) for _ in range(5)]
        self.assertEqual([e.state for e in events[:2]], ["monitoring", "monitoring"])
        self.assertEqual(events[2].state, "confirmed")
        self.assertTrue(events[2].confirmed)
        for event in events:
            self.assertEqual(event.authority, "advisory_only")
            self.assertEqual(event.actuator_action, "none")
            self.assertTrue(event.accepted)
        self.assertEqual(pipeline.confirmed_events, 1)
        self.assertEqual(pipeline.detections, 5)
        self.assertEqual(pipeline.frames_processed, 5)

    def test_below_threshold_confidence_is_not_a_hit(self):
        pipeline = VisionPipeline(detector=FakeDetector("flame", 0.3), min_confidence=0.6)
        event = pipeline.process(raw_frame(), self.meta)
        self.assertEqual(event.label, "none")
        self.assertEqual(event.state, "clear")
        self.assertFalse(event.confirmed)
        self.assertEqual(pipeline.detections, 0)

    def test_detector_failure_degrades_health_without_actuation(self):
        pipeline = VisionPipeline(detector=FakeDetector(fail=True))
        event = pipeline.process(raw_frame(), self.meta)
        self.assertFalse(event.accepted)
        self.assertEqual(event.state, "error")
        self.assertEqual(event.actuator_action, "none")
        self.assertEqual(pipeline.errors, 1)
        self.assertEqual(pipeline.status()["health"], "degraded")

    def test_invalid_detector_output_is_rejected(self):
        pipeline = VisionPipeline(detector=FakeDetector("flame", 4.2))
        event = pipeline.process(raw_frame(), self.meta)
        self.assertFalse(event.accepted)
        self.assertEqual(event.state, "error")
        self.assertEqual(pipeline.errors, 1)

    def test_invalid_frame_does_not_call_detector(self):
        detector = FakeDetector()
        pipeline = VisionPipeline(detector=detector)
        meta = FrameMeta(32, 32, "gray8", frame_id="bad")
        event = pipeline.process(b"short", meta)
        self.assertFalse(event.accepted)
        self.assertEqual(event.state, "invalid_frame")
        self.assertEqual(detector.calls, 0)

    def test_history_is_bounded_and_status_reports_metrics(self):
        ticks = iter(range(0, 10000))
        pipeline = VisionPipeline(
            detector=FakeDetector(),
            history_limit=3,
            clock=lambda: next(ticks) * 0.001,
            wall_clock=lambda: 1700000000.0,
        )
        for index in range(6):
            pipeline.process(raw_frame(), FrameMeta(32, 32, "gray8", frame_id=str(index)))
        self.assertEqual(pipeline.status()["history_size"], 3)
        self.assertEqual(len(pipeline.history(50)), 3)
        status = pipeline.status()
        self.assertFalse(status["production_ready"])
        self.assertEqual(status["metrics"]["frames_processed"], 6)
        self.assertGreaterEqual(status["metrics"]["max_processing_ms"], 0.0)
        self.assertEqual(status["last_event"]["frame_id"], "5")
        self.assertEqual(status["authority"], "advisory_only")

    def test_encoded_frames_require_explicit_decoder(self):
        pipeline = VisionPipeline(detector=FakeDetector())
        jpeg = b"\xff\xd8\xff\xe0" + b"0" * 64
        event = pipeline.process(jpeg, FrameMeta(64, 64, "jpeg", frame_id="jpeg-1"))
        self.assertFalse(event.accepted)
        self.assertEqual(event.state, "error")
        self.assertIn("decoder", event.reason)


class ModelInspectionTest(unittest.TestCase):
    def _make_model(self, directory: Path, license_name="MIT", corrupt_hash=False):
        weights = directory / "model.bin"
        weights.write_bytes(b"weights-data")
        digest = hashlib.sha256(weights.read_bytes()).hexdigest()
        if corrupt_hash:
            digest = "0" * 64
        card = {
            "model_id": "fire-test",
            "version": "1.0.0",
            "license": license_name,
            "weights": "model.bin",
            "sha256": digest,
            "input_format": "gray8-160x160",
            "labels": ["flame", "smoke", "none"],
            "thresholds": {"min_confidence": 0.6},
        }
        (directory / "model_card.json").write_text(json.dumps(card), encoding="utf-8")

    def test_no_model_directory_is_not_configured(self):
        status = inspect_model_dir(None)
        self.assertEqual(status["status"], "NOT_CONFIGURED")
        self.assertFalse(status["available"])
        self.assertFalse(status["validated"])

    def test_valid_model_card_and_weights_are_not_claimed_as_inference_ready(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            self._make_model(directory)
            status = inspect_model_dir(directory)
            self.assertEqual(status["status"], "READY_FOR_BACKEND")
            self.assertFalse(status["available"])
            self.assertFalse(status["validated"])

    def test_missing_license_is_blocked(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            self._make_model(directory, license_name="unknown")
            status = inspect_model_dir(directory)
            self.assertEqual(status["status"], "BLOCKED")
            self.assertIn("license", status["reason"])

    def test_hash_mismatch_is_blocked(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            self._make_model(directory, corrupt_hash=True)
            status = inspect_model_dir(directory)
            self.assertEqual(status["status"], "BLOCKED")
            self.assertIn("SHA-256", status["reason"])

    def test_weights_path_traversal_is_blocked(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            card = {
                "model_id": "x", "version": "1", "license": "MIT",
                "weights": "../outside.bin", "sha256": "0" * 64,
                "input_format": "gray8", "labels": ["flame", "smoke", "none"],
                "thresholds": {},
            }
            (directory / "model_card.json").write_text(json.dumps(card), encoding="utf-8")
            status = inspect_model_dir(directory)
            self.assertEqual(status["status"], "BLOCKED")


class EvaluationTest(unittest.TestCase):
    def test_metrics_are_computed_correctly(self):
        samples = [
            {"label": "flame", "score": 0.9},   # TP
            {"label": "smoke", "score": 0.8},   # TP
            {"label": "flame", "score": 0.4},   # FN
            {"label": "none", "score": 0.3},    # TN
            {"label": "none", "score": 0.7},    # FP
        ]
        metrics = compute_metrics(samples, threshold=0.5)
        self.assertEqual(metrics["tp"], 2)
        self.assertEqual(metrics["fp"], 1)
        self.assertEqual(metrics["tn"], 1)
        self.assertEqual(metrics["fn"], 1)
        self.assertAlmostEqual(metrics["precision"], 0.6667, places=4)
        self.assertAlmostEqual(metrics["recall"], 0.6667, places=4)
        self.assertAlmostEqual(metrics["f1"], 0.6667, places=4)
        self.assertAlmostEqual(metrics["false_positive_rate"], 0.5)
        self.assertAlmostEqual(metrics["false_negative_rate"], 0.3333, places=4)

    def _manifest(self, test_count=50, license_name="CC-BY-4.0", split_policy="grouped by site"):
        samples = []
        for index in range(test_count):
            samples.append({
                "id": "test-%d" % index,
                "split": "test",
                "label": "flame" if index % 2 == 0 else "none",
                "score": 0.9 if index % 2 == 0 else 0.1,
            })
        for index in range(10):
            samples.append({
                "id": "train-%d" % index,
                "split": "train",
                "label": "smoke",
                "score": 0.8,
            })
        return {
            "dataset": "synthetic-evaluation-fixture",
            "license": license_name,
            "source": "unit-test",
            "split_policy": split_policy,
            "samples": samples,
        }

    def test_valid_manifest_reports_metrics_but_not_production_readiness(self):
        report = evaluate_manifest(self._manifest(), threshold=0.5)
        self.assertTrue(report["ready"])
        self.assertEqual(report["status"], "EVALUATED_ON_MANIFEST")
        self.assertFalse(report["production_ready"])
        self.assertEqual(report["metrics"]["samples"], 50)
        self.assertAlmostEqual(report["metrics"]["precision"], 1.0)
        self.assertAlmostEqual(report["metrics"]["recall"], 1.0)

    def test_manifest_without_license_is_blocked(self):
        report = evaluate_manifest(self._manifest(license_name="unknown"))
        self.assertFalse(report["ready"])
        self.assertEqual(report["status"], "BLOCKED")
        self.assertIsNone(report["metrics"])

    def test_manifest_with_too_few_test_samples_is_blocked(self):
        report = evaluate_manifest(self._manifest(test_count=5))
        self.assertFalse(report["ready"])
        self.assertTrue(any("at least" in item for item in report["findings"]))

    def test_manifest_with_split_leakage_is_blocked(self):
        manifest = self._manifest()
        manifest["samples"][0]["split"] = "train"
        manifest["samples"].append(dict(manifest["samples"][0], split="test"))
        report = evaluate_manifest(manifest)
        self.assertFalse(report["ready"])
        self.assertTrue(any("both" in item for item in report["findings"]))

    def test_cli_tool_returns_blocked_exit_for_invalid_manifest(self):
        script = Path(__file__).resolve().parents[1] / "tools" / "evaluate_vision.py"
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "manifest.json"
            path.write_text(json.dumps(self._manifest(license_name="none")), encoding="utf-8")
            result = subprocess.run(
                [sys.executable, str(script), "--manifest", str(path)],
                capture_output=True, text=True, timeout=30,
            )
            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertIn("BLOCKED", result.stdout)


if __name__ == "__main__":
    unittest.main()
