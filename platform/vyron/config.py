"""Minimal, dependency-free loader for a project-root .env file.

Only KEY=VALUE lines are accepted. Existing process environment variables win.
Values are never expanded or logged.
"""
from __future__ import annotations

import os
import re
import shlex
from pathlib import Path

_KEY = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def load_dotenv(path: str | Path | None = None) -> bool:
    env_path = Path(path) if path is not None else Path(__file__).resolve().parents[2] / ".env"
    if not env_path.is_file():
        return False
    for line_number, raw in enumerate(env_path.read_text(encoding="utf-8").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].lstrip()
        key, separator, value = line.partition("=")
        key = key.strip()
        if not separator or not _KEY.fullmatch(key):
            raise ValueError(f"Invalid .env entry on line {line_number}")
        value = value.strip()
        if value.startswith(("'", '"')):
            try:
                parts = shlex.split(value, comments=False, posix=True)
            except ValueError:
                raise ValueError(f"Invalid quoted .env entry on line {line_number}") from None
            if len(parts) != 1:
                raise ValueError(f"Invalid quoted .env entry on line {line_number}")
            value = parts[0]
        os.environ.setdefault(key, value)
    return True
