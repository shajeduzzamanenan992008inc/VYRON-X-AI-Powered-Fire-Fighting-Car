#!/usr/bin/env python3
"""Restore VYRON-X archive records from an export JSON backup.

Usage:
    python platform/tools/restore_archive.py --archive platform/data/vyron_archive.sqlite3 \\
        --input vyron-archive.json

The import is idempotent: records already present by record_id are skipped.
Imported records are marked unsynced so cloud sync can upload them again.
Use --dry-run to validate the backup without touching the target database.
Exit codes: 0 success, 1 invalid backup/argument, 2 some records were rejected.
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from vyron.archive import ArchiveStore  # noqa: E402

MAX_BACKUP_BYTES = 200 * 1024 * 1024


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Restore VYRON-X archive records from a backup file")
    parser.add_argument("--archive", required=True, help="target SQLite archive path")
    parser.add_argument("--input", required=True, help="backup JSON file created by archive export")
    parser.add_argument("--dry-run", action="store_true", help="validate only; do not modify the target archive")
    args = parser.parse_args(argv)

    backup_path = Path(args.input).expanduser().resolve()
    if not backup_path.is_file():
        print(json.dumps({"ok": False, "error": "backup file not found"}))
        return 1
    if backup_path.stat().st_size > MAX_BACKUP_BYTES:
        print(json.dumps({"ok": False, "error": "backup file is larger than 200 MB"}))
        return 1
    data = backup_path.read_bytes()

    try:
        if args.dry_run:
            with tempfile.TemporaryDirectory() as temp_dir:
                store = ArchiveStore(Path(temp_dir) / "dry-run.sqlite3")
                try:
                    result = store.import_records(data)
                finally:
                    store.close()
        else:
            store = ArchiveStore(args.archive)
            try:
                result = store.import_records(data)
            finally:
                store.close()
    except ValueError as error:
        print(json.dumps({"ok": False, "error": str(error)}))
        return 1
    except Exception as error:
        print(json.dumps({"ok": False, "error": type(error).__name__}))
        return 1

    result["ok"] = result["invalid"] == 0
    result["dry_run"] = bool(args.dry_run)
    print(json.dumps(result))
    return 0 if result["ok"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
