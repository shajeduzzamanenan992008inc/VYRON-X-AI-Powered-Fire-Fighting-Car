"""Advisory fire/smoke vision pipeline.

This module is deliberately separate from generic cloud image description
(``cloud_ai``). It defines the deterministic stages required before a camera
frame can produce an advisory fire/smoke event:

    Frame validation -> preprocessing -> detector -> confidence threshold
    -> temporal validation -> advisory event

Safety boundary: detector output is advisory only. It never submits commands
and never claims a validated production detector. Without a licensed model
card, a matching weight file and an evaluation manifest, the pipeline reports
``BLOCKED`` or ``NOT CONFIGURED`` instead of inventing a detection.
"""

from __future__ import annotations

import hashlib
import json
import math
import time
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Protocol

MAX_FRAME_BYTES = 2 * 1024 * 1024
MIN_FRAME_DIMENSION = 16
MAX_FRAME_DIMENSION = 8192
ALLOWED_FORMATS = ("jpeg", "png", "rgb24", "gray8")
ADVISORY_AUTHORITY = "advisory_only"
ACTUATOR_ACTION = "none"
DETECTION_LABELS = ("flame", "smoke", "none")
MIN_TEST_SAMPLES = 50
MIN_CONFIDENCE = 0.0
MAX_CONFIDENCE = 1.0


class FrameRejected(ValueError):
    """Raised when a frame cannot enter the detector pipeline."""


class ModelUnavailable(RuntimeError):
    """Raised when a detector model cannot be safely used."""


@dataclass(frozen=True)
class FrameMeta:
    width: int
    height: int
    format: str = "jpeg"
    frame_id: str = ""
    captured_at_ms: int = 0


def jpeg_dimensions(frame: bytes) -> tuple[int, int]:
    """Read width and height from a JPEG SOF marker without an image library."""
    data = bytes(frame) if isinstance(frame, (bytes, bytearray)) else b""
    if len(data) < 4 or data[:2] != b"\xff\xd8":
        raise FrameRejected("not a JPEG frame")
    index = 2
    sof_markers = {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7,
                   0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}
    while index + 1 < len(data):
        if data[index] != 0xFF:
            index += 1
            continue
        while index < len(data) and data[index] == 0xFF:
            index += 1
        if index >= len(data):
            break
        marker = data[index]
        index += 1
        if marker in (0xD8, 0xD9) or 0xD0 <= marker <= 0xD7 or marker == 0x01:
            continue
        if index + 2 > len(data):
            break
        segment_length = (data[index] << 8) | data[index + 1]
        if segment_length < 2 or index + segment_length > len(data):
            raise FrameRejected("truncated JPEG segment")
        if marker in sof_markers:
            if segment_length < 7:
                raise FrameRejected("invalid JPEG frame header")
            height = (data[index + 3] << 8) | data[index + 4]
            width = (data[index + 5] << 8) | data[index + 6]
            if width < 1 or height < 1:
                raise FrameRejected("invalid JPEG dimensions")
            return width, height
        index += segment_length
    raise FrameRejected("JPEG frame has no size header")


@dataclass(frozen=True)
class FrameCheck:
    accepted: bool
    reason: str = ""


@dataclass(frozen=True)
class PreprocessedFrame:
    width: int
    height: int
    pixels: tuple[float, ...]
    mean: float
    std: float
    source_format: str
    frame_id: str = ""
    captured_at_ms: int = 0

    def to_summary(self) -> dict:
        return {
            "width": self.width,
            "height": self.height,
            "mean": round(self.mean, 4),
            "std": round(self.std, 4),
            "source_format": self.source_format,
            "frame_id": self.frame_id,
        }


@dataclass(frozen=True)
class DetectorResult:
    label: str
    confidence: float
    model_id: str = ""
    model_version: str = ""

    def validated(self) -> "DetectorResult":
        if self.label not in DETECTION_LABELS:
            raise ValueError("detector label %r is not supported" % (self.label,))
        if not isinstance(self.confidence, (int, float)) or isinstance(self.confidence, bool):
            raise ValueError("detector confidence must be a number")
        value = float(self.confidence)
        if not math.isfinite(value) or not MIN_CONFIDENCE <= value <= MAX_CONFIDENCE:
            raise ValueError("detector confidence must be within 0..1")
        return DetectorResult(self.label, value, self.model_id, self.model_version)


class DetectorProvider(Protocol):
    """Loads a detector for a verified model card and directory."""

    def load(self, model_dir: Path, card: dict) -> FireDetector: ...


class FireDetector(Protocol):
    @property
    def model_id(self) -> str: ...

    @property
    def model_version(self) -> str: ...

    def detect(self, frame: PreprocessedFrame) -> DetectorResult: ...

    def health(self) -> dict: ...


# --------------------------------------------------------------------------- #
# Frame validation and preprocessing
# --------------------------------------------------------------------------- #


def validate_frame(frame: bytes, meta: FrameMeta) -> FrameCheck:
    if not isinstance(frame, (bytes, bytearray)):
        return FrameCheck(False, "frame must be bytes")
    if not frame:
        return FrameCheck(False, "frame is empty")
    if len(frame) > MAX_FRAME_BYTES:
        return FrameCheck(False, "frame exceeds %d byte limit" % MAX_FRAME_BYTES)
    if meta.format not in ALLOWED_FORMATS:
        return FrameCheck(False, "unsupported frame format %r" % (meta.format,))
    if not isinstance(meta.width, int) or not isinstance(meta.height, int):
        return FrameCheck(False, "frame dimensions must be integers")
    if not (
        MIN_FRAME_DIMENSION <= meta.width <= MAX_FRAME_DIMENSION
        and MIN_FRAME_DIMENSION <= meta.height <= MAX_FRAME_DIMENSION
    ):
        return FrameCheck(
            False,
            "frame dimensions %dx%d are outside %d..%d"
            % (meta.width, meta.height, MIN_FRAME_DIMENSION, MAX_FRAME_DIMENSION),
        )
    if meta.format == "jpeg" and not bytes(frame[:3]) == b"\xff\xd8\xff":
        return FrameCheck(False, "jpeg frame does not start with a JPEG marker")
    if meta.format == "png" and not bytes(frame[:8]) == b"\x89PNG\r\n\x1a\n":
        return FrameCheck(False, "png frame has an invalid signature")
    if meta.format == "gray8" and len(frame) != meta.width * meta.height:
        return FrameCheck(False, "gray8 frame length does not match width*height")
    if meta.format == "rgb24" and len(frame) != meta.width * meta.height * 3:
        return FrameCheck(False, "rgb24 frame length does not match width*height*3")
    return FrameCheck(True)


def _stats(pixels: list[float]) -> tuple[float, float]:
    if not pixels:
        return 0.0, 0.0
    mean = sum(pixels) / len(pixels)
    variance = sum((value - mean) ** 2 for value in pixels) / len(pixels)
    return mean, math.sqrt(variance)


def preprocess_gray(data: bytes, width: int, height: int, frame_id: str = "",
                    captured_at_ms: int = 0) -> PreprocessedFrame:
    pixels = [round(value / 255.0, 6) for value in data]
    mean, std = _stats(pixels)
    return PreprocessedFrame(width, height, tuple(pixels), mean, std, "gray8",
                             frame_id, captured_at_ms)


def preprocess_rgb24(data: bytes, width: int, height: int, target_max: int = 160,
                     frame_id: str = "", captured_at_ms: int = 0) -> PreprocessedFrame:
    """Convert RGB24 bytes to a normalized grayscale tensor.

    Uses deterministic nearest-neighbour downscaling so a large camera frame
    produces a bounded detector input.
    """
    if target_max < 1:
        raise FrameRejected("target_max must be positive")
    step_x = max(1, int(math.ceil(width / target_max)))
    step_y = max(1, int(math.ceil(height / target_max)))
    out_width = len(range(0, width, step_x))
    out_height = len(range(0, height, step_y))
    pixels: list[float] = []
    for y in range(0, height, step_y):
        row_offset = y * width * 3
        for x in range(0, width, step_x):
            index = row_offset + x * 3
            r = data[index]
            g = data[index + 1]
            b = data[index + 2]
            luma = (77 * r + 150 * g + 29 * b) >> 8
            pixels.append(round(luma / 255.0, 6))
    mean, std = _stats(pixels)
    return PreprocessedFrame(out_width, out_height, tuple(pixels), mean, std, "rgb24",
                             frame_id, captured_at_ms)


def preprocess_frame(frame: bytes, meta: FrameMeta,
                     decoder: Callable[[bytes, FrameMeta], tuple[int, int, bytes]] | None = None,
                     target_max: int = 160) -> PreprocessedFrame:
    check = validate_frame(frame, meta)
    if not check.accepted:
        raise FrameRejected(check.reason)
    if meta.format == "gray8":
        return preprocess_gray(bytes(frame), meta.width, meta.height,
                               meta.frame_id, meta.captured_at_ms)
    if meta.format == "rgb24":
        return preprocess_rgb24(bytes(frame), meta.width, meta.height, target_max,
                                meta.frame_id, meta.captured_at_ms)
    if decoder is None:
        raise FrameRejected(
            "encoded %s frames need an explicit decoder before inference" % meta.format
        )
    width, height, gray = decoder(bytes(frame), meta)
    if len(gray) != width * height:
        raise FrameRejected("decoder output length does not match dimensions")
    if not (MIN_FRAME_DIMENSION <= width <= MAX_FRAME_DIMENSION
            and MIN_FRAME_DIMENSION <= height <= MAX_FRAME_DIMENSION):
        raise FrameRejected("decoder output dimensions are outside bounds")
    return preprocess_gray(gray, width, height, meta.frame_id, meta.captured_at_ms)


# --------------------------------------------------------------------------- #
# Model card inspection
# --------------------------------------------------------------------------- #


MODEL_CARD_FIELDS = (
    "model_id", "version", "license", "weights", "sha256",
    "input_format", "labels", "thresholds",
)


def load_model_card(model_dir: str | Path) -> dict:
    path = Path(model_dir).expanduser().resolve()
    card_path = path / "model_card.json"
    if not card_path.is_file():
        raise ModelUnavailable("model_card.json not found")
    try:
        card = json.loads(card_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise ModelUnavailable("model_card.json is not valid JSON") from None
    if not isinstance(card, dict):
        raise ModelUnavailable("model_card.json must be an object")
    missing = [name for name in MODEL_CARD_FIELDS if not card.get(name)]
    if missing:
        raise ModelUnavailable("model card is missing: %s" % ", ".join(missing))
    license_name = str(card["license"]).strip()
    if license_name.lower() in ("", "unknown", "none", "unlicensed", "proprietary-unknown"):
        raise ModelUnavailable("model license is not declared")
    if not isinstance(card["labels"], list) or not set(DETECTION_LABELS) <= set(card["labels"]):
        raise ModelUnavailable("model card labels must include flame, smoke and none")
    return card


def load_detector(provider: DetectorProvider | None, model_dir: str | Path | None,
                  card: dict | None = None) -> FireDetector | None:
    """Load a detector through a provider after checking card metadata.

    A provider is an optional installed backend. With no provider, detection
    stays BLOCKED even when weights and hashes are valid.
    """
    if provider is None:
        return None
    base = Path(str(model_dir or "")).expanduser().resolve()
    card = card or load_model_card(base)
    detector = provider.load(base, card)
    if detector is None:
        raise ModelUnavailable("detector provider returned no detector")
    for name in ("detect", "health"):
        if not callable(getattr(detector, name, None)):
            raise ModelUnavailable("detector is missing %s()" % name)
    if not str(getattr(detector, "model_id", "") or ""):
        raise ModelUnavailable("detector has no model_id")
    if not str(getattr(detector, "model_version", "") or ""):
        raise ModelUnavailable("detector has no model_version")
    return detector


def inspect_model_dir(model_dir: str | Path | None) -> dict:
    """Inspect a detector model directory without claiming inference works."""
    if not model_dir:
        return {
            "status": "NOT_CONFIGURED",
            "available": False,
            "reason": "no detector model directory configured",
            "validated": False,
        }
    try:
        card = load_model_card(model_dir)
    except ModelUnavailable as error:
        return {
            "status": "BLOCKED",
            "available": False,
            "reason": str(error),
            "validated": False,
        }
    base = Path(model_dir).expanduser().resolve()
    weights = (base / str(card["weights"])).resolve()
    try:
        weights.relative_to(base)
    except ValueError:
        return {
            "status": "BLOCKED",
            "available": False,
            "reason": "weights path escapes the model directory",
            "validated": False,
        }
    if not weights.is_file():
        return {
            "status": "BLOCKED",
            "available": False,
            "reason": "weights file not found",
            "model_id": str(card["model_id"]),
            "version": str(card["version"]),
            "license": str(card["license"]),
            "validated": False,
        }
    digest = hashlib.sha256(weights.read_bytes()).hexdigest()
    if digest.lower() != str(card["sha256"]).lower():
        return {
            "status": "BLOCKED",
            "available": False,
            "reason": "weights SHA-256 does not match the model card",
            "model_id": str(card["model_id"]),
            "version": str(card["version"]),
            "license": str(card["license"]),
            "validated": False,
        }
    return {
        "status": "READY_FOR_BACKEND",
        "available": False,
        "reason": "no inference backend is installed; model weights passed integrity checks",
        "model_id": str(card["model_id"]),
        "version": str(card["version"]),
        "license": str(card["license"]),
        "sha256": digest,
        "validated": False,
    }


# --------------------------------------------------------------------------- #
# Temporal validation and pipeline
# --------------------------------------------------------------------------- #


class TemporalValidator:
    """Convert noisy per-frame decisions into a confirmed advisory state."""

    def __init__(self, window: int = 5, confirm_frames: int = 3,
                 release_frames: int = 1):
        if window < 1 or not 1 <= confirm_frames <= window:
            raise ValueError("confirm_frames must be within 1..window")
        if not 1 <= release_frames <= window:
            raise ValueError("release_frames must be within 1..window")
        self.window = window
        self.confirm_frames = confirm_frames
        self.release_frames = release_frames
        self.label: str | None = None
        self._recent: deque[tuple[str, bool]] = deque(maxlen=window)
        self.confirmed = False

    def reset(self) -> None:
        self._recent.clear()
        self.label = None
        self.confirmed = False

    def update(self, label: str, hit: bool) -> tuple[bool, bool]:
        """Record one prediction. Returns (confirmed, changed)."""
        self._recent.append((label, bool(hit)))
        hits = sum(1 for _label, value in self._recent if value)
        previous = self.confirmed
        previous_label = self.label
        if not self.confirmed:
            if hits >= self.confirm_frames:
                # The confirmed label is the majority positive label.
                labels = [l for l, value in self._recent if value]
                self.label = max(set(labels), key=labels.count)
                self.confirmed = True
        else:
            if hits < self.release_frames:
                self.confirmed = False
                self.label = None
            else:
                # Keep the label stable while confirmed.
                pass
        changed = (self.confirmed, self.label) != (previous, previous_label)
        return self.confirmed, changed


@dataclass(frozen=True)
class AdvisoryEvent:
    accepted: bool
    state: str
    label: str
    confidence: float
    confirmed: bool
    reason: str
    frame_id: str
    processing_ms: float
    timestamp_ms: int
    authority: str = ADVISORY_AUTHORITY
    actuator_action: str = ACTUATOR_ACTION
    model_id: str = ""
    model_version: str = ""

    def to_dict(self) -> dict:
        return {
            "accepted": self.accepted,
            "state": self.state,
            "label": self.label,
            "confidence": round(float(self.confidence), 4),
            "confirmed": self.confirmed,
            "reason": self.reason,
            "frame_id": self.frame_id,
            "processing_ms": round(float(self.processing_ms), 3),
            "timestamp_ms": int(self.timestamp_ms),
            "authority": self.authority,
            "actuator_action": self.actuator_action,
            "model_id": self.model_id,
            "model_version": self.model_version,
        }


class VisionPipeline:
    def __init__(self, detector: FireDetector | None = None,
                 min_confidence: float = 0.6,
                 temporal: TemporalValidator | None = None,
                 history_limit: int = 200,
                 model_status: dict | None = None,
                 clock: Callable[[], float] | None = None,
                 wall_clock: Callable[[], float] | None = None,
                 decoder=None,
                 inference_timeout_ms: int = 0):
        if not MIN_CONFIDENCE < min_confidence <= MAX_CONFIDENCE:
            raise ValueError("min_confidence must be within 0..1")
        self.detector = detector
        self.min_confidence = float(min_confidence)
        self.temporal = temporal or TemporalValidator()
        self.history_limit = max(1, int(history_limit))
        self.model_status = dict(model_status or {
            "status": "NOT_CONFIGURED" if detector is None else "LOADED",
            "available": detector is not None,
            "reason": "" if detector is not None else "no detector configured",
            "validated": False,
        })
        self._clock = clock or time.monotonic
        self._wall_clock = wall_clock or time.time
        self.decoder = decoder
        if not isinstance(inference_timeout_ms, int) or isinstance(inference_timeout_ms, bool):
            raise ValueError("inference_timeout_ms must be an integer")
        if inference_timeout_ms < 0 or inference_timeout_ms > 30000:
            raise ValueError("inference_timeout_ms must be within 0..30000")
        self.inference_timeout_ms = inference_timeout_ms
        self._history: deque[AdvisoryEvent] = deque(maxlen=self.history_limit)
        self.frames_processed = 0
        self.frames_rejected = 0
        self.detections = 0
        self.confirmed_events = 0
        self.errors = 0
        self.total_processing_ms = 0.0
        self.max_processing_ms = 0.0
        self.last_error = ""
        self.last_event: AdvisoryEvent | None = None
        self._health = "blocked" if detector is None else "ok"

    def _event(self, **values) -> AdvisoryEvent:
        event = AdvisoryEvent(**values)
        self._history.append(event)
        self.last_event = event
        return event

    def process(self, frame: bytes, meta: FrameMeta) -> AdvisoryEvent:
        started = self._clock()
        stamp = int(self._wall_clock() * 1000)

        def elapsed_ms() -> float:
            return max(0.0, (self._clock() - started) * 1000.0)

        if self.detector is None:
            self.frames_rejected += 1
            self.last_error = str(self.model_status.get("reason") or "detector unavailable")
            return self._event(
                accepted=False, state="model_unavailable", label="none",
                confidence=0.0, confirmed=False, reason=self.last_error,
                frame_id=meta.frame_id, processing_ms=elapsed_ms(),
                timestamp_ms=stamp, model_id="", model_version="",
            )

        check = validate_frame(frame, meta)
        if not check.accepted:
            self.frames_rejected += 1
            self.last_error = check.reason
            return self._event(
                accepted=False, state="invalid_frame", label="none",
                confidence=0.0, confirmed=False, reason=check.reason,
                frame_id=meta.frame_id, processing_ms=elapsed_ms(),
                timestamp_ms=stamp, model_id=self.detector.model_id,
                model_version=self.detector.model_version,
            )

        try:
            prepared = preprocess_frame(frame, meta, decoder=self.decoder)
            raw = self.detector.detect(prepared)
            if (self.inference_timeout_ms
                    and elapsed_ms() > self.inference_timeout_ms):
                raise TimeoutError("inference exceeded %d ms" % self.inference_timeout_ms)
            result = DetectorResult(
                raw.label, raw.confidence,
                raw.model_id or self.detector.model_id,
                raw.model_version or self.detector.model_version,
            ).validated()
        except TimeoutError as error:
            self.errors += 1
            self._health = "degraded"
            self.last_error = str(error)
            return self._event(
                accepted=False, state="timeout", label="none",
                confidence=0.0, confirmed=False, reason=self.last_error,
                frame_id=meta.frame_id, processing_ms=elapsed_ms(),
                timestamp_ms=stamp, model_id=self.detector.model_id,
                model_version=self.detector.model_version,
            )
        except (FrameRejected, ValueError, ModelUnavailable) as error:
            self.errors += 1
            self._health = "degraded"
            self.last_error = str(error)
            return self._event(
                accepted=False, state="error", label="none",
                confidence=0.0, confirmed=False, reason=str(error),
                frame_id=meta.frame_id, processing_ms=elapsed_ms(),
                timestamp_ms=stamp, model_id=self.detector.model_id,
                model_version=self.detector.model_version,
            )
        except Exception as error:  # detector failure must fail safe
            self.errors += 1
            self._health = "degraded"
            self.last_error = "detector error: %s" % type(error).__name__
            return self._event(
                accepted=False, state="error", label="none",
                confidence=0.0, confirmed=False, reason=self.last_error,
                frame_id=meta.frame_id, processing_ms=elapsed_ms(),
                timestamp_ms=stamp, model_id=self.detector.model_id,
                model_version=self.detector.model_version,
            )

        duration = elapsed_ms()
        self.frames_processed += 1
        self.total_processing_ms += duration
        self.max_processing_ms = max(self.max_processing_ms, duration)
        self._health = "ok"

        hit = result.label in ("flame", "smoke") and result.confidence >= self.min_confidence
        if hit:
            self.detections += 1
        confirmed, changed = self.temporal.update(result.label, hit)
        if confirmed and changed:
            self.confirmed_events += 1
        state = "confirmed" if confirmed else ("monitoring" if hit else "clear")
        return self._event(
            accepted=True, state=state, label=result.label if hit else "none",
            confidence=result.confidence, confirmed=confirmed, reason="",
            frame_id=meta.frame_id, processing_ms=duration,
            timestamp_ms=stamp, model_id=result.model_id,
            model_version=result.model_version,
        )

    def history(self, limit: int = 50) -> list[dict]:
        items = list(self._history)[-max(1, min(int(limit), self.history_limit)):]
        return [event.to_dict() for event in items]

    def status(self) -> dict:
        average = (
            self.total_processing_ms / self.frames_processed
            if self.frames_processed else 0.0
        )
        return {
            "authority": ADVISORY_AUTHORITY,
            "actuator_action": ACTUATOR_ACTION,
            "production_ready": False,
            "model": dict(self.model_status),
            "health": self._health,
            "thresholds": {
                "min_confidence": self.min_confidence,
                "inference_timeout_ms": self.inference_timeout_ms,
            },
            "temporal": {
                "window": self.temporal.window,
                "confirm_frames": self.temporal.confirm_frames,
                "release_frames": self.temporal.release_frames,
                "confirmed": self.temporal.confirmed,
                "label": self.temporal.label,
            },
            "metrics": {
                "frames_processed": self.frames_processed,
                "frames_rejected": self.frames_rejected,
                "detections": self.detections,
                "confirmed_events": self.confirmed_events,
                "errors": self.errors,
                "average_processing_ms": round(average, 3),
                "max_processing_ms": round(self.max_processing_ms, 3),
            },
            "last_error": self.last_error,
            "history_size": len(self._history),
            "last_event": self.last_event.to_dict() if self.last_event else None,
        }


def pipeline_from_environment(env=None) -> VisionPipeline:
    import os

    env = os.environ if env is None else env
    model_dir = str(env.get("VYRON_VISION_MODEL_DIR") or "").strip()
    inspection = inspect_model_dir(model_dir or None)
    try:
        threshold = float(env.get("VYRON_VISION_MIN_CONFIDENCE", "0.6"))
    except ValueError:
        threshold = 0.6
    threshold = min(max(threshold, 0.01), 1.0)
    try:
        timeout_ms = int(env.get("VYRON_VISION_INFERENCE_TIMEOUT_MS", "1500"))
    except ValueError:
        timeout_ms = 1500
    timeout_ms = min(max(timeout_ms, 50), 30000)
    return VisionPipeline(
        detector=None,
        min_confidence=threshold,
        model_status=inspection,
        inference_timeout_ms=timeout_ms,
    )


# --------------------------------------------------------------------------- #
# Evaluation tooling
# --------------------------------------------------------------------------- #


def _binary_positive(label: Any) -> bool:
    if isinstance(label, bool):
        return label
    text = str(label or "").strip().lower()
    if text in ("none", "no_fire", "negative", "0", "clear"):
        return False
    if text in ("flame", "smoke", "fire", "positive", "1"):
        return True
    raise ValueError("unsupported label %r" % (label,))


def compute_metrics(samples: list[dict], threshold: float = 0.5) -> dict:
    if not 0.0 <= threshold <= 1.0:
        raise ValueError("threshold must be within 0..1")
    tp = fp = tn = fn = 0
    for sample in samples:
        truth = _binary_positive(sample["label"])
        score = float(sample["score"])
        if not math.isfinite(score) or not 0.0 <= score <= 1.0:
            raise ValueError("score must be a finite value within 0..1")
        predicted = score >= threshold
        if truth and predicted:
            tp += 1
        elif truth and not predicted:
            fn += 1
        elif not truth and predicted:
            fp += 1
        else:
            tn += 1
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if precision + recall else 0.0
    fpr = fp / (fp + tn) if fp + tn else 0.0
    fnr = fn / (fn + tp) if fn + tp else 0.0
    return {
        "threshold": threshold,
        "samples": len(samples),
        "tp": tp, "fp": fp, "tn": tn, "fn": fn,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "false_positive_rate": round(fpr, 4),
        "false_negative_rate": round(fnr, 4),
    }


def validate_dataset_manifest(manifest: dict) -> list[str]:
    findings: list[str] = []
    if not isinstance(manifest, dict):
        return ["manifest must be a JSON object"]
    for field_name in ("dataset", "license", "source", "samples"):
        if not manifest.get(field_name):
            findings.append("missing required dataset field: %s" % field_name)
    license_name = str(manifest.get("license") or "").strip().lower()
    if license_name in ("", "unknown", "none", "unlicensed", "tbd"):
        findings.append("dataset license is not usable for evaluation")
    samples = manifest.get("samples")
    if not isinstance(samples, list):
        findings.append("samples must be a list")
        return findings
    seen_ids: dict[str, str] = {}
    splits: dict[str, int] = {"train": 0, "validation": 0, "test": 0}
    for index, sample in enumerate(samples):
        if not isinstance(sample, dict):
            findings.append("sample %d is not an object" % index)
            continue
        identity = str(sample.get("id") or "")
        split = str(sample.get("split") or "")
        if not identity:
            findings.append("sample %d has no id" % index)
            continue
        if split not in splits:
            findings.append("sample %s has an invalid split %r" % (identity, split))
            continue
        if identity in seen_ids:
            findings.append(
                "sample %s appears in both %s and %s splits" % (identity, seen_ids[identity], split)
            )
        seen_ids[identity] = split
        try:
            _binary_positive(sample.get("label"))
        except ValueError as error:
            findings.append("sample %s: %s" % (identity, error))
        score = sample.get("score")
        if not isinstance(score, (int, float)) or isinstance(score, bool):
            findings.append("sample %s has no numeric score" % identity)
        elif not math.isfinite(float(score)) or not 0.0 <= float(score) <= 1.0:
            findings.append("sample %s score is outside 0..1" % identity)
        splits[split] += 1
    if splits["test"] < MIN_TEST_SAMPLES:
        findings.append(
            "test split has %d samples; at least %d are required" % (splits["test"], MIN_TEST_SAMPLES)
        )
    if splits["train"] and splits["test"] and not manifest.get("split_policy"):
        findings.append("split_policy must describe how train/test separation was enforced")
    return findings


def evaluate_manifest(manifest: dict, threshold: float = 0.5) -> dict:
    findings = validate_dataset_manifest(manifest)
    if findings:
        return {
            "status": "BLOCKED",
            "ready": False,
            "findings": findings,
            "metrics": None,
            "production_ready": False,
            "note": "dataset requirements are not met; no accuracy claim is possible",
        }
    test_samples = [s for s in manifest["samples"] if s.get("split") == "test"]
    metrics = compute_metrics(test_samples, threshold)
    return {
        "status": "EVALUATED_ON_MANIFEST",
        "ready": True,
        "findings": [],
        "dataset": manifest.get("dataset"),
        "license": manifest.get("license"),
        "metrics": metrics,
        "environment_coverage": manifest.get("environment_coverage", {}),
        "production_ready": False,
        "note": (
            "Metrics come only from this manifest's test split. Independent review, "
            "site-specific environmental validation and physical camera acceptance "
            "are still required before any safety use."
        ),
    }
