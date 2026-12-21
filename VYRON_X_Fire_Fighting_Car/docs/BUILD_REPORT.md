# Build Report — Phase 2 results and Phase 3 verification

The Phase 2 figures below are from real builds on Linux with arduino-cli 1.6.0.
No figure is estimated. They are historical repository evidence and were not
reproduced during Phase 3. They predate the Phase 3 serial ACK-cache changes
and are not current memory/link measurements.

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

## Phase 3 environment verification

- Platform suite: 207 tests passed with `python -m unittest discover -s tests -q`
  from `platform/`.
- Python syntax checks, dashboard JavaScript syntax check and `git diff --check`
  passed.
- Firmware host tests could not run: `g++` is unavailable.
- Board builds could not be rerun: `arduino-cli` and C/C++ toolchains are
  unavailable.
- No physical hardware, live cloud credentials, cellular service or camera
  installation was available. No hardware-verified result is claimed.

## Phase 4 environment verification

- Platform suite: 215 tests passed with `python -m unittest discover -s tests -q`
  from `platform/` (Python 3.15.2).
- Dashboard JavaScript syntax check passed with Node.js 26.13.0.
- Secret-pattern scan found no tracked credential-like values.
- Auto-mode Gemini-to-OpenAI failover (including malformed responses), visual
  advisory failover, explicit provider pinning, provider status reporting and
  surfaced provider failures are covered with isolated fake transports; no
  live AI requests were made.
- Firmware host tests were not run: no `g++`, `c++`, `gcc` or `clang++`
  executable is installed.
- Board builds were not run: `arduino-cli`, PlatformIO (`pio`) and the required
  Arduino board cores are not installed. Install Arduino CLI, then the ESP32
  4.0.0, AVR 1.8.8 and GIGA mbed 4.6.0 cores plus Servo 1.3.0 as described in
  `BUILD_GUIDE.md` before compiling all six targets.
- No live API credentials, modem, board, sensors, actuators or camera were
  connected for service or physical verification. No such result is claimed.
- Firmware outgoing emergency calls are now disabled by default and covered
  by a host-test assertion; this C++ test could not be executed without a
  compiler.

## Phase 9 fresh verification

These builds use Arduino CLI 1.6.1, ESP32 core 4.0.0, AVR core 1.8.8,
GIGA mbed core 4.6.0 and Servo 1.3.0. Builds ran in an isolated worktree
containing the tracked Phase 9 changes, so unrelated untracked files in the
main worktree were excluded. The host suite was compiled with g++ 16.2.0 and
the Mega adapter; it is logic coverage, not hardware validation.

| Board | FQBN | Result | Flash | Static RAM | Profile |
|---|---|---|---|---|---|
| ESP32-S3 | `esp32:esp32:esp32s3` | pass | 1 053 550 B / 1 310 720 B (80 %) | 49 900 B / 327 680 B (15 %) | FULL |
| ESP32 | `esp32:esp32:esp32` | pass | 1 060 687 B / 1 310 720 B (80 %) | 51 828 B / 327 680 B (15 %) | FULL |
| GIGA R1 WiFi | `arduino:mbed_giga:giga` | pass | 156 456 B / 1 966 080 B (8 %) | 49 320 B / 523 624 B (9 %) | FULL |
| Mega 2560 | `arduino:avr:mega` | pass | 35 508 B / 253 952 B (14 %) | 3 437 B / 8 192 B (42 %) | FULL |
| UNO R3 | `arduino:avr:uno` | pass | 25 408 B / 32 256 B (79 %) | 1 682 B / 2 048 B (82 %) | COMPACT |
| Nano Classic | `arduino:avr:nano` | pass | 25 420 B / 30 720 B (83 %) | 1 694 B / 2 048 B (83 %) | COMPACT |

Phase 9 host checks: **295 passed**. The platform suite had **241 tests
passed**; `node --check platform/web/app.js` passed. No board, modem, pump,
camera, audio codec, sensor harness or cloud/provider credential was available
for physical or live-service verification. UNO and Nano have 366 B and 354 B
of static RAM remaining, respectively; the CLI warns of low memory and runtime
stack safety remains unverified.

## Phase 10 fresh verification

These six builds were rerun sequentially on the Phase 10 working tree using
Arduino CLI 1.6.1, ESP32 core 4.0.0, AVR core 1.8.8, GIGA mbed core 4.6.0 and
Servo 1.3.0. Sequential execution avoids collisions in Arduino CLI's shared
build cache. This verifies compilation only, not physical board operation.

| Board | FQBN | Result | Flash | Static RAM | Profile |
|---|---|---|---|---|---|
| ESP32-S3 | `esp32:esp32:esp32s3` | pass | 1 053 550 B / 1 310 720 B (80 %) | 49 900 B / 327 680 B (15 %) | FULL |
| ESP32 | `esp32:esp32:esp32` | pass | 1 060 687 B / 1 310 720 B (80 %) | 51 828 B / 327 680 B (15 %) | FULL |
| GIGA R1 WiFi | `arduino:mbed_giga:giga` | pass | 156 456 B / 1 966 080 B (7 %) | 49 320 B / 523 624 B (9 %) | FULL |
| Mega 2560 | `arduino:avr:mega` | pass | 35 508 B / 253 952 B (13 %) | 3 437 B / 8 192 B (41 %) | FULL |
| UNO R3 | `arduino:avr:uno` | pass | 25 408 B / 32 256 B (78 %) | 1 682 B / 2 048 B (82 %) | COMPACT |
| Nano Classic | `arduino:avr:nano` | pass | 25 420 B / 30 720 B (82 %) | 1 694 B / 2 048 B (82 %) | COMPACT |

Phase 10 verification also reran the firmware host suite (**295 checks, 0
failures**), platform suite (**241 tests passed**) and dashboard JavaScript
syntax check. UNO and Nano retain only 366 B and 354 B of static RAM,
respectively, and Arduino CLI warns of low memory; physical stack stability is
unverified. No physical board or connected peripheral was available.

## Run #75 main-branch CI confirmation

Run [#75](https://github.com/shajeduzzamanenan992008inc/VYRON-X-AI-Powered-Fire-Fighting-Car/actions/runs/50707480497)
ran against merge commit
`6f55127771f6ae27ff1db62a7c7636c2626d2467e8aee31da6abce82aa0b44ac`.
Attempt 1 was stopped before runner steps by the account billing/spending
admission gate. Attempt 2 subsequently completed successfully: firmware host
tests, Python platform tests, dashboard JavaScript syntax, and all six Arduino
compile-matrix jobs passed. This CI result verifies the merged Phase 10
baseline, not later Phase 11 Python-only changes or physical behavior.
