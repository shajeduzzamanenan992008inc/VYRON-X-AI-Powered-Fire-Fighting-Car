#!/usr/bin/env bash
# Run the platform test suite. Standard library only: no install step.
set -u
cd "$(dirname "$0")" || exit 1
PYTHONPATH=. python3 -m unittest discover -s tests -t . -p 'test_*.py' -v
status=$?
echo "PLATFORM_TESTS_EXIT=$status"
exit "$status"
