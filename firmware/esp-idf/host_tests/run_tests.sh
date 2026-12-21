#!/usr/bin/env bash
# Build and run the host-side tests for the ESP-IDF voice/MCP core.
# This tests hardware-independent logic only; ESP-IDF drivers and physical
# audio capture/playback remain NOT VERIFIED.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
root="$(cd "$here/.." && pwd)"
build_dir="${TMPDIR:-/tmp}/vyron-esp-idf-host-tests"
mkdir -p "$build_dir"
g++ -std=c++17 -Wall -Wextra -Werror \
  -I"$root/components/vyron_core/include" \
  "$root/components/vyron_core/src/audio.cpp" \
  "$root/components/vyron_core/src/safety.cpp" \
  "$root/components/vyron_core/src/mcp_bridge.cpp" \
  "$here/test_vyron_core.cpp" \
  -o "$build_dir/vyron_core_tests"
"$build_dir/vyron_core_tests"
