#!/usr/bin/env python3
"""Restore VYRON-X archive records from an export JSON backup.

Usage:
    python platform/tools/restore_archive.py --archive platform/data/vyron_archive.sqlite3 \
        --input vyron-archive.json

The import is idempotent: records already present by record_id are skipped.
Imported records are marked unsynced so cloud sync can upload them again.
Use --dry-run to validate the backup without touching the target database.
Exit codes: 0 success, 1 invalid backup/argument, 2 some records were rejected.

Safety: an existing --archive file is only accepted when it is a VYRON
archive (SQLite with an archive_records table). This prevents the tool from
overwriting an unrelated file or database by mistake. A missing path is
created as a new archive.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from vyron.archive import ArchiveStore, parse_backup  # noqa: E402

MAX_BACKUP_BYTES = 200 * 1024 * 1024


def validate_target(path: Path) -> str | None:
    """Return an error message when the target must not be written, else None."""
    if not path.exists():
        return None
    if path.is_dir():
        return "target archive path is a directory"
    try:
        connection = sqlite3.connect(str(path), timeout=5)
        try:
            row = connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='archive_records'"
            ).fetchone()
        finally:
            connection.close()
    except sqlite3.Error:
        return "target file is not a VYRON archive; refusing to overwrite"
    if not row:
        return "target file is not a VYRON archive; refusing to overwrite"
    return None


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

    # Validate the backup before touching (or creating) the target archive.
    try:
        parse_backup(data)
    except ValueError as error:
        print(json.dumps({"ok": False, "error": str(error)}))
        return 1

    target_path = Path(args.archive).expanduser().resolve()
    if not args.dry_run:
        target_error = validate_target(target_path)
        if target_error:
            print(json.dumps({"ok": False, "error": target_error}))
            return 1

    try:
        if args.dry_run:
            with tempfile.TemporaryDirectory() as temp_dir:
                store = ArchiveStore(Path(temp_dir) / "dry-run.sqlite3")
                try:
                    result = store.import_records(data)
                finally:
                    store.close()
        else:
            store = ArchiveStore(target_path)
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
