# Phase 12 Fire Detection Model Evaluation

## Separation from generic AI description

`/api/camera/analyze` asks a general LLM to describe an image for an operator.
That is **not** a validated fire detector and is never used for safety
decisions. Phase 12 adds a separate, deterministic pipeline in
`platform/vyron/vision.py`:

```
Camera frame -> Frame validation -> Preprocessing -> Fire/smoke detector
             -> Confidence threshold -> Temporal validation -> Advisory event
```

Every event carries `"authority": "advisory_only"` and
`"actuator_action": "none"`. No pipeline output submits commands, and no
automatic water discharge or motion exists.

## Current status

| Item | Status | Evidence |
|---|---|---|
| Frame validation and preprocessing | COMPLETE | `validate_frame`, `preprocess_rgb24`, `preprocess_gray`; `test_vision.py` |
| Model interface, model card/weights/license inspection | COMPLETE | `FireDetector` protocol, `inspect_model_dir` |
| Threshold, temporal smoothing, history, metrics, failure fallback | COMPLETE | `VisionPipeline`, `TemporalValidator` |
| Evaluation metrics and CLI tooling | COMPLETE | `compute_metrics`, `evaluate_manifest`, `platform/tools/evaluate_vision.py` |
| Licensed model weights and inference backend | BLOCKED | No weights, no runtime backend; status reports `NOT_CONFIGURED`/`BLOCKED` |
| Evaluation dataset | BLOCKED | No licensed dataset available |
| Validated detection accuracy (precision/recall/F1) | NOT VERIFIED | Cannot be measured without weights and dataset |
| Production readiness | NOT READY | Explicit `production_ready: false` in every status/report |

## Model card requirements

A detector directory must contain `model_card.json` and the weight file:

```json
{
  "model_id": "example-fire-v1",
  "version": "1.0.0",
  "license": "MIT-or-other-verified-license",
  "weights": "model.bin",
  "sha256": "<sha256 of weights file>",
  "input_format": "gray8-160x160",
  "labels": ["flame", "smoke", "none"],
  "thresholds": {"min_confidence": 0.6}
}
```

Inspection rules implemented and tested:

- Missing directory -> `NOT_CONFIGURED`.
- Missing fields, unknown/empty license, labels missing `flame/smoke/none` ->
  `BLOCKED`.
- Weights path escaping the model directory -> `BLOCKED`.
- Missing weights or SHA-256 mismatch -> `BLOCKED`.
- Valid card + matching weights with no installed inference backend ->
  `READY_FOR_BACKEND`, `available: false`, `validated: false`. The pipeline
  never reports a detection without a real detector object.

Only legally usable, appropriately licensed weights and datasets may be added.
Do not add weights merely to make the pipeline "available".

## Dataset requirements

The evaluation manifest (`--manifest`) must declare:

- `dataset` name, `source`, and a usable `license` (not empty/unknown/none).
- `split_policy` describing how train/test separation was enforced (for
  example grouped by recording site or session, not random frame leakage).
- `samples`: list of `{id, split, label, score}` where `label` is
  `flame|smoke|fire|positive` or `none|negative|clear`, `score` is 0..1, and
  `split` is `train|validation|test`.
- At least 50 test samples; the same sample id must not appear in more than
  one split; `train` and `test` must both exist and be separated by policy.

Recommended dataset coverage before any credible evaluation:

1. Real flame, real smoke, and negative scenes (no fire/smoke).
2. Smoke without flame (cooking, dust, steam) to measure smoke/flame
   ambiguity and false positives.
3. Flame-like distractors (orange/red lights, sunset, reflective signs).
4. Lighting: daylight, dusk, night, artificial light, glare, backlight.
5. Background variation: indoor, outdoor, industrial, clutter, reflective
   surfaces, camera motion blur.
6. Distance/scale variation and partial occlusion.
7. Camera-specific captures from the actual VYRON-X camera model and mount.
8. Per-scene train/validation/test separation to prevent leakage.

## Metrics definitions

`compute_metrics(samples, threshold)` defines a positive detection as
`score >= threshold` and a positive ground truth as flame/smoke/fire.

| Metric | Formula |
|---|---|
| Precision | TP / (TP + FP) |
| Recall | TP / (TP + FN) |
| F1 | 2 × Precision × Recall / (Precision + Recall) |
| False-positive rate | FP / (FP + TN) |
| False-negative rate | FN / (FN + TP) |

`evaluate_manifest` reports the dataset's test split metrics with
`status: EVALUATED_ON_MANIFEST` only when all dataset requirements pass. It
always sets `production_ready: false`; independent review and physical camera
acceptance are still required.

## Usage

```bash
python platform/tools/evaluate_vision.py --manifest path/to/manifest.json --threshold 0.5
# exit 0: metrics produced; exit 2: dataset requirements blocked; exit 1: invalid input
```

The test suite validates metric math with a synthetic manifest fixture. That
fixture only tests the tooling; it is **not** fire-detection evidence.

## Runtime integration

- `GET /api/vision/status` (authenticated session) returns model status,
  health, thresholds, temporal configuration, counters, timing metrics and
  the last advisory event.
- `/api/camera/analyze` adds a `fire_detection` block that states
  `advisory_only`, `actuator_action: none`, the model status, and a note that
  generic image description is not a validated fire detector.
- The default server creates a pipeline with no detector; its state is
  `NOT_CONFIGURED` unless `VYRON_VISION_MODEL_DIR` passes inspection.

## Required before any future safety use

1. Add licensed weights plus an inference backend; record license and hash.
2. Collect and label a licensed evaluation dataset with environmental
   coverage above.
3. Report precision, recall, F1, FPR, FNR on the held-out test split and per
   environment/lighting subgroup.
4. Run live camera acceptance on the real hardware and record failure modes.
5. Obtain independent safety review. Until then detection stays advisory and
   autonomous suppression stays disabled.
