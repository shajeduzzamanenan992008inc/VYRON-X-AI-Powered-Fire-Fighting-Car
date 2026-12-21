#!/usr/bin/env bash
# Run the platform test suite. Standard library only: no install step.
set -u
cd "$(dirname "$0")" || exit 1
PYTHON_BIN="${PYTHON:-python3}"
if ! "$PYTHON_BIN" -c "import sys" >/dev/null 2>&1; then
  PYTHON_BIN=python
fi
PYTHONPATH=. "$PYTHON_BIN" -m unittest discover -s tests -t . -p 'test_*.py' -v
status=$?
echo "PLATFORM_TESTS_EXIT=$status"
exit "$status"
