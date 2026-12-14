# Build Guide

## Quick commands

```bash
cd VYRON_X_Fire_Fighting_Car/..

# Host logic tests (no hardware)
bash VYRON_X_Fire_Fighting_Car/tests/host/run_tests.sh

# Board builds
arduino-cli compile --fqbn esp32:esp32:esp32s3        VYRON_X_Fire_Fighting_Car
arduino-cli compile --fqbn esp32:esp32:esp32          VYRON_X_Fire_Fighting_Car
arduino-cli compile --fqbn arduino:mbed_giga:giga     VYRON_X_Fire_Fighting_Car
arduino-cli compile --fqbn arduino:avr:mega           VYRON_X_Fire_Fighting_Car
arduino-cli compile --fqbn arduino:avr:uno            VYRON_X_Fire_Fighting_Car
arduino-cli compile --fqbn arduino:avr:nano           VYRON_X_Fire_Fighting_Car
```

## Recorded results

See `BUILD_REPORT.md` for exact versions, flash and RAM for every target.

| Board | Result |
|---|---|
| ESP32-S3 | pass |
| ESP32 | pass |
| GIGA R1 WiFi | pass |
| Mega 2560 | pass |
| UNO R3 | pass (COMPACT profile) |
| Nano Classic | pass (COMPACT profile) |

All six were built with arduino-cli 1.6.0 on Linux.

## How the build selects a board

`config/BoardConfig.h` reads compiler macros. The matching adapter in
`src/boards/` supplies pins, voltage, ADC size, PWM frequency and feature flags.
The profile follows the adapter: ESP32/ESP32-S3/GIGA/Mega use FULL, UNO/Nano use
COMPACT.

You can force a board for a custom harness:

```bash
arduino-cli compile --fqbn arduino:avr:mega \
  --build-property "compiler.cpp.extra_flags=-DVYRON_TARGET_BOARD=4" \
  VYRON_X_Fire_Fighting_Car
```

A forced board that does not match the compiler stops the build on AVR.

## ESP32 build time

The ESP32 link is the slow step and can exceed five minutes on a small machine.
Keep the object cache and retry:

```bash
arduino-cli compile --fqbn esp32:esp32:esp32s3 \
  --build-path /tmp/vyron-s3 VYRON_X_Fire_Fighting_Car
```

## Expected build errors

| Error | Cause |
|---|---|
| `this ESP32 variant has no adapter` | C3/S2/C6 selected; only ESP32 and ESP32-S3 are supported |
| `only the Arduino GIGA R1 WiFi is supported` | Another mbed board selected |
| `a 328P board was detected but the variant is unknown` | Pro Mini or a clone; select UNO/Nano or force the id |
| `VYRON_TARGET_BOARD ... does not match` | Forced board disagrees with the compiler |
| `VYRON_PROFILE must be ...` | Invalid profile value |

## Checks in this phase

- six board builds: pass
- host tests: 153 checks, 0 failures
- no physical hardware: not run
