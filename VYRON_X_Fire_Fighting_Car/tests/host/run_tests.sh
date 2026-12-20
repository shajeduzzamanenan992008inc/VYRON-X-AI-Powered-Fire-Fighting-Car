#!/usr/bin/env bash
# Builds and runs the VYRON-X host unit tests with the system g++.
# These tests cover logic only; they do not drive real hardware.
#
# The Mega adapter is forced so the host build has a real pin map. The
# capability tests then check the Mega feature table.
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
BUILD="$HERE/build"
mkdir -p "$BUILD"

SOURCES=(
  "$ROOT/src/boards/CapabilityRegistry.cpp"
  "$ROOT/src/audio/AudioSubsystem.cpp"
  "$ROOT/src/core/CommandGate.cpp"
  "$ROOT/src/diagnostics/Diagnostics.cpp"
  "$ROOT/src/hal/GpioInterface.cpp"
  "$ROOT/src/core/StateMachine.cpp"
  "$ROOT/src/core/EventLog.cpp"
  "$ROOT/src/sensors/FlameSensors.cpp"
  "$ROOT/src/sensors/GasSensor.cpp"
  "$ROOT/src/fire_system/SuppressionController.cpp"
  "$ROOT/src/gsm/GsmModule.cpp"
  "$ROOT/src/safety/SafetyManager.cpp"
  "$ROOT/src/navigation/Navigator.cpp"
  "$ROOT/src/motors/MotorDriver.cpp"
  "$ROOT/src/servo/NozzleServo.cpp"
  "$HERE/test_main.cpp"
)

g++ -std=c++11 -O1 -g -Wall -Wextra -Wno-unused-parameter \
  -DVYRON_TARGET_BOARD=4 \
  -I "$HERE" \
  "${SOURCES[@]}" -o "$BUILD/vyron_tests"

"$BUILD/vyron_tests"
