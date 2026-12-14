# Build Report — Phase 2

All figures are from real builds on Linux with arduino-cli 1.6.0. No figure is
estimated.

## Toolchain

| Tool | Version |
|---|---|
| arduino-cli | 1.6.0 (commit 50a0e80da) |
| esp32 core | `esp32:esp32` 4.0.0 |
| AVR core | `arduino:avr` 1.8.8 |
| GIGA core | `arduino:mbed_giga` 4.6.0 |
| Servo library | 1.3.0 (AVR and GIGA builds; not used by ESP32) |
| Host compiler | g++ 13.3.0 |

## Build matrix

Command used for every row:

```bash
arduino-cli compile --fqbn <FQBN> VYRON_X_Fire_Fighting_Car
```

| Board | FQBN | Result | Flash | Static RAM | Profile |
|---|---|---|---|---|---|
| ESP32-S3 | `esp32:esp32:esp32s3` | pass | 1 026 398 B / 1 310 720 B (78 %) | 49 420 B / 327 680 B (15 %) | FULL |
| ESP32 | `esp32:esp32:esp32` | pass | 1 033 867 B / 1 310 720 B (78 %) | 51 364 B / 327 680 B (15 %) | FULL |
| GIGA R1 WiFi | `arduino:mbed_giga:giga` | pass | 139 208 B / 1 966 080 B (7 %) | 49 016 B / 523 624 B (9 %) | FULL |
| Mega 2560 | `arduino:avr:mega` | pass | 26 924 B / 253 952 B (10 %) | 2 662 B / 8 192 B (32 %) | FULL |
| UNO R3 | `arduino:avr:uno` | pass | 18 964 B / 32 256 B (58 %) | 1 491 B / 2 048 B (72 %) | COMPACT |
| Nano Classic | `arduino:avr:nano` | pass | 18 976 B / 30 720 B (61 %) | 1 503 B / 2 048 B (73 %) | COMPACT |

The ESP32 application partition limit is the default 1 310 720 B. A smaller
partition scheme will not link.

## Host tests

```bash
bash VYRON_X_Fire_Fighting_Car/tests/host/run_tests.sh
```

```
VYRON-X host unit tests
153 checks, 0 failure(s)
```

The host tests force the Mega adapter (`-DVYRON_TARGET_BOARD=4`) and replace the
Arduino API with `tests/host/Arduino.h`.

## What was rejected at compile time (by design)

| Configuration | Result |
|---|---|
| ESP32-C3/S2/C6 (no adapter) | `#error`: unsupported ESP32 variant |
| Non-GIGA mbed board | `#error`: only GIGA R1 WiFi supported |
| Bare 328P without a variant | `#error`: unknown 328P board |
| Forced board disagreeing with an AVR compiler | `#error`: mismatch |
| Invalid `VYRON_PROFILE` value | `#error`: profile must be FULL or COMPACT |

## Phase 1 comparison (same repository)

| Board | Phase 1 | Phase 2 |
|---|---|---|
| ESP32-S3 | 1 024 322 B / 49 452 B | 1 026 398 B / 49 420 B |
| Mega 2560 | 25 310 B / 3 198 B | 26 924 B / 2 662 B |
| UNO | rejected, 3 089 B needed | builds at 1 491 B |
| Nano | rejected | builds at 1 503 B |
| ESP32 | not built | builds |
| GIGA R1 | not built | builds |

The small increases on ESP32/Mega come from the HAL, the capability registry
and the pin validator. The Mega RAM went down because AVR name strings moved to
flash and the compact-only modules are excluded.

## Not verified

- No physical board, sensor, servo, relay, pump or SIM800L was connected.
- No upload was performed.
- The GIGA servo path (`mbed::PwmOut`) builds but was not measured.
- The GIGA watchdog is not implemented, so it is reported as unsupported.
- The ESP32 (classic) pin map was not checked on a physical module.
