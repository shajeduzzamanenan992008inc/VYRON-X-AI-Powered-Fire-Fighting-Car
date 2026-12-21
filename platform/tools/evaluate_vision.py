"""Evaluate a fire/smoke detector manifest and print a metrics report.

Usage:
    python platform/tools/evaluate_vision.py --manifest path/to/manifest.json
    python platform/tools/evaluate_vision.py --manifest manifest.json --threshold 0.6

Exit codes: 0 metrics produced, 1 invalid input, 2 dataset blocked.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from vyron.vision import evaluate_manifest  # noqa: E402


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="VYRON-X fire detector manifest evaluation")
    parser.add_argument("--manifest", required=True, help="labelled manifest JSON")
    parser.add_argument("--threshold", type=float, default=0.5)
    parser.add_argument("--output", default="", help="optional output JSON report path")
    args = parser.parse_args(argv)

    try:
        manifest = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        print("Invalid manifest: %s" % type(error).__name__, file=sys.stderr)
        return 1
    if not 0.0 <= args.threshold <= 1.0:
        print("Threshold must be within 0..1", file=sys.stderr)
        return 1
    report = evaluate_manifest(manifest, threshold=args.threshold)
    text = json.dumps(report, indent=2, ensure_ascii=False)
    if args.output:
        Path(args.output).write_text(text + "\n", encoding="utf-8")
    else:
        print(text)
    return 0 if report["ready"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
