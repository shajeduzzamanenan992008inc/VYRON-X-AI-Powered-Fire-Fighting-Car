# VYRON-X — Universal Fire Fighting Vehicle Firmware

One firmware, six board targets. ESP32-S3 is the primary platform.
Developed in the **Arduino IDE** and buildable with **arduino-cli**.

> **Prototype, not a certified appliance.** VYRON-X is an experimental
> engineering platform. It does not replace a fire extinguisher, a certified
> system or human emergency response. Never test it on a real uncontrolled
> fire. Never use water on live electrical or flammable-liquid fires.
> Read [docs/SAFETY.md](VYRON_X_Fire_Fighting_Car/docs/SAFETY.md) before power-up.

## Supported boards (all built in this phase)

| Board | FQBN | Build | Flash | Static RAM | Profile |
|---|---|---|---|---|---|
| ESP32-S3 (primary) | `esp32:esp32:esp32s3` | **pass** | 1 026 398 B (78 %) | 49 420 B (15 %) | FULL |
| ESP32 | `esp32:esp32:esp32` | **pass** | 1 033 867 B (78 %) | 51 364 B (15 %) | FULL |
| Arduino GIGA R1 WiFi | `arduino:mbed_giga:giga` | **pass** | 139 208 B (7 %) | 49 016 B (9 %) | FULL |
| Arduino Mega 2560 | `arduino:avr:mega` | **pass** | 26 924 B (10 %) | 2 662 B (32 %) | FULL |
| Arduino UNO R3 | `arduino:avr:uno` | **pass** | 18 964 B (58 %) | 1 491 B (72 %) | COMPACT |
| Arduino Nano Classic | `arduino:avr:nano` | **pass** | 18 976 B (61 %) | 1 503 B (73 %) | COMPACT |

Details and limitations: [docs/BOARD_COMPATIBILITY.md](VYRON_X_Fire_Fighting_Car/docs/BOARD_COMPATIBILITY.md).
Feature-by-feature matrix: [docs/FEATURE_MATRIX.md](VYRON_X_Fire_Fighting_Car/docs/FEATURE_MATRIX.md).

## What it does

- Three flame sensors with debounce, temporal confirmation and stuck-signal
  suspicion.
- Independent gas alarm (SMS only, never starts the pump).
- Motor navigation with ultrasonic obstacle stop where the board supports it.
- Pump suppression with an 8 s runtime limit, cooldown and low-tank interlock.
- Nozzle servo sweep (LEDC, Servo library, or mbed PWM).
- SIM800L SMS and optional call through a non-blocking AT state machine.
- Token-protected local Wi-Fi dashboard (ESP32 / ESP32-S3 only).
- Physical E-stop latch, fault register, watchdog, safe boot and self-test.

Optional sensors are compile-time flags. A feature that is not compiled is
reported as unsupported at boot; it is never advertised as usable.

## Architecture

```
VYRON_X_Fire_Fighting_Car.ino   orchestration, console, dispatch
src/boards/<Board>/             six board adapters (pins, voltage, features)
src/boards/CapabilityRegistry   what this build can really do
src/hal/                        GPIO, analog, PWM, servo, UART, timing
src/core/                       state machine, event log, held command, watchdog
src/config/                     board detection, pin map, feature config
src/sensors/                    flame, gas, optional sensors
src/motors/ src/navigation/     drive and navigation
src/fire_system/                suppression and pump limits
src/servo/ src/gsm/             nozzle and modem
src/connectivity/               optional dashboard
src/safety/ src/diagnostics/    E-stop, faults, self-test
src/telemetry/                  serial status
tests/host/                     host logic tests
docs/                           design, boards, safety, build
```

Full description: [docs/UNIVERSAL_ARCHITECTURE.md](VYRON_X_Fire_Fighting_Car/docs/UNIVERSAL_ARCHITECTURE.md).

## Install and upload

1. Install Arduino IDE 2.x, or arduino-cli.
2. Install only the core you need: `esp32:esp32` 4.0.0, `arduino:avr` 1.8.8,
   or `arduino:mbed_giga` 4.6.0.
3. Install **Servo 1.3.0** for AVR and GIGA (ESP32 uses LEDC).
4. Open `VYRON_X_Fire_Fighting_Car/VYRON_X_Fire_Fighting_Car.ino`.
5. Set `EMERGENCY_PHONE` and the Wi-Fi values in `src/config/FeatureConfig.h`.
   Never commit real credentials.
6. Select the board and upload.

Step-by-step: [docs/BOARD_SETUP.md](VYRON_X_Fire_Fighting_Car/docs/BOARD_SETUP.md),
[docs/FIRMWARE_SETUP.md](VYRON_X_Fire_Fighting_Car/docs/FIRMWARE_SETUP.md) and
[docs/BUILD_GUIDE.md](VYRON_X_Fire_Fighting_Car/docs/BUILD_GUIDE.md).

### Serial console (115200 baud)

```
w / a / s / d   forward / left / back / right (1.2 s, repeat to hold)
x               stop
e               emergency stop
r               reset after stop or fault
p               pump test (1.5 s)
c               sensor polarity check
i               diagnostics + capability table
t               status
v               event log
h               help
```

## Hardware minimum

- One supported board
- 3 × flame sensor modules, 1 × gas sensor module with digital output
- 2 × DC gear motors + H-bridge driver
- Water pump + relay/MOSFET stage rated for its current
- Hobby servo for the nozzle
- SIM800L + antenna + separate 4.0–4.2 V supply (GSM builds)
- Physical emergency stop that removes actuator power
- Fuse, flyback diodes, bulk capacitors, star ground

Requirements and power notes: [docs/HARDWARE_REQUIREMENTS.md](VYRON_X_Fire_Fighting_Car/docs/HARDWARE_REQUIREMENTS.md)
and [docs/HARDWARE.md](VYRON_X_Fire_Fighting_Car/docs/HARDWARE.md).
Pin tables for all six boards: [docs/PIN_MAPPING.md](VYRON_X_Fire_Fighting_Car/docs/PIN_MAPPING.md).
Wiring: [docs/WIRING_GUIDE.md](VYRON_X_Fire_Fighting_Car/docs/WIRING_GUIDE.md).

## Command platform (web + Telegram)

[`platform/`](platform/README.md) is the control layer above the firmware:
Python standard library only, no install step.

- One typed command allowlist; unknown types, extra arguments and out-of-range
  values are rejected with a reason.
- An independent safety gate: E-stop priority, fault blocking, pump allowed
  only for a confirmed class A fire, motion that expires by itself.
- A browser dashboard with live telemetry (SSE), a hold-to-drive joystick,
  E-stop, command acknowledgements and an event log.
- A Telegram bot that uses the same command path and refuses unauthorised
  chats.
- A serial link that drives the firmware's existing console keys.

```bash
cd platform
export VYRON_DASHBOARD_TOKEN="$(python3 -c 'import secrets;print(secrets.token_urlsafe(24))')"
python3 -m vyron.server --port 8080        # simulator
./run_tests.sh                             # 78 tests
```

![Dashboard](platform/docs/dashboard.png)

Camera streaming, video recording, trained vision models, cloud storage and a
real autonomous mode do **not** exist yet. Nothing in the platform pretends
that they do.

## Safety

- The pump relay is the first output configured and it starts OFF. It is OFF at
  boot, reset, watchdog reset, fault and E-stop.
- The pump never runs longer than 8 s, then it must cool down for 2 s.
- A remote command cannot override an E-stop or a critical fault.
- Manual commands expire after 1.2 s, so a lost link cannot leave the car
  driving.
- Software limits do not replace a fuse, a rated driver and a physical E-stop.

Read [docs/SAFETY.md](VYRON_X_Fire_Fighting_Car/docs/SAFETY.md).

## Verification

- Host logic tests: `bash VYRON_X_Fire_Fighting_Car/tests/host/run_tests.sh`
  → **153 checks, 0 failures** (state machine, E-stop priority, pump timeout,
  sensor validation, pin map, GSM parsing, command timeout, capability
  detection, config rejection).
- Six real board builds, exact versions and memory in
  [docs/BUILD_REPORT.md](VYRON_X_Fire_Fighting_Car/docs/BUILD_REPORT.md).
- Test scope: [docs/TESTING.md](VYRON_X_Fire_Fighting_Car/docs/TESTING.md).

No physical board, sensor or actuator was available in this environment, so
hardware behaviour is unverified.

## Roadmap

[docs/ROADMAP.md](VYRON_X_Fire_Fighting_Car/docs/ROADMAP.md) separates implemented features from optional
hardware and planned work.
