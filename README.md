# VYRON-X — Universal Fire Fighting Vehicle Firmware

One firmware, six board targets. ESP32-S3 is the primary platform.
Developed in the **Arduino IDE** and buildable with **arduino-cli**. The build
figures below were reproduced during Phase 10 with Arduino CLI 1.6.1 and the
documented board cores; all six targets passed again in GitHub Actions Run #75,
attempt 2, on the Phase 10 merge commit. A successful compile does not verify
physical wiring or hardware operation.

> **Prototype, not a certified appliance.** VYRON-X is an experimental
> engineering platform. It does not replace a fire extinguisher, a certified
> system or human emergency response. Never test it on a real uncontrolled
> fire. Never use water on live electrical or flammable-liquid fires.
> Read [docs/SAFETY.md](VYRON_X_Fire_Fighting_Car/docs/SAFETY.md) before power-up.

## Supported boards (latest verified compile results)

| Board | FQBN | Build | Flash | Static RAM | Profile |
|---|---|---|---|---|---|
| ESP32-S3 (primary) | `esp32:esp32:esp32s3` | **pass** | 1 053 550 B (80 %) | 49 900 B (15 %) | FULL |
| ESP32 | `esp32:esp32:esp32` | **pass** | 1 060 687 B (80 %) | 51 828 B (15 %) | FULL |
| Arduino GIGA R1 WiFi | `arduino:mbed_giga:giga` | **pass** | 156 456 B (7 %) | 49 320 B (9 %) | FULL |
| Arduino Mega 2560 | `arduino:avr:mega` | **pass** | 35 508 B (13 %) | 3 437 B (41 %) | FULL |
| Arduino UNO R3 | `arduino:avr:uno` | **pass** | 25 408 B (78 %) | 1 682 B (82 %) | COMPACT |
| Arduino Nano Classic | `arduino:avr:nano` | **pass** | 25 420 B (82 %) | 1 694 B (82 %) | COMPACT |

Details and limitations: [docs/BOARD_COMPATIBILITY.md](VYRON_X_Fire_Fighting_Car/docs/BOARD_COMPATIBILITY.md).
Feature-by-feature matrix: [docs/FEATURE_MATRIX.md](VYRON_X_Fire_Fighting_Car/docs/FEATURE_MATRIX.md).
UNO and Nano retain only 366 B and 354 B of static RAM respectively; their
runtime stack margin has not been validated on hardware.

## What it does

- Three flame sensors with debounce, temporal confirmation and stuck-signal
  suspicion.
- Independent gas alarm (SMS only, never starts the pump).
- Motor navigation with ultrasonic obstacle stop where the board supports it.
- Pump controller has runtime/cooldown/tank interlocks; automatic water discharge is intentionally disabled until fire-class and agent compatibility are validated.
- Nozzle servo sweep (LEDC, Servo library, or mbed PWM).
- SIM800L SMS, modem status and incoming-call control through a non-blocking AT
  state machine. Outgoing and automatic emergency calls are disabled until
  the complete audio path and call workflow are physically validated.
- ESP32 / ESP32-S3 local dashboard with request-header token authentication;
  no TLS, so it is limited to a trusted isolated WLAN.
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
src/audio/                      host-tested audio interfaces and PCM/VAD foundations; no board driver
src/sensors/                    flame, gas, optional sensors
src/motors/ src/navigation/     drive and navigation
src/fire_system/                suppression and pump limits
src/servo/ src/gsm/             nozzle and modem
src/connectivity/               optional dashboard
src/mcp/                        XiaoZhi/ESP-IDF source only; excluded from Arduino builds
src/safety/ src/diagnostics/    E-stop, faults, self-test
src/telemetry/                  serial status
tests/host/                     host logic tests
docs/                           design, boards, safety, build
```

Full description: [docs/UNIVERSAL_ARCHITECTURE.md](VYRON_X_Fire_Fighting_Car/docs/UNIVERSAL_ARCHITECTURE.md).
The embedded `src/mcp` source is not an operational integration because this
repository has no XiaoZhi application or ESP-IDF project. See
[third-party notices](docs/THIRD_PARTY_NOTICES.md). The separate Python
platform MCP service remains the tested, authenticated integration.

## Install and upload

1. Install Arduino IDE 2.x, or arduino-cli.
2. Install only the core you need: `esp32:esp32` 4.0.0, `arduino:avr` 1.8.8,
   or `arduino:mbed_giga` 4.6.0.
3. Install **Servo 1.3.0** for AVR and GIGA (ESP32 uses LEDC).
4. Open `VYRON_X_Fire_Fighting_Car/VYRON_X_Fire_Fighting_Car.ino`.
5. Copy the root `.env.example` to `.env` for the Python dashboard/Telegram process.
   Firmware device credentials are provisioned separately; never commit real credentials.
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
m               toggle MANUAL / ASSISTED drive mode (AUTONOMOUS refused)
t               status
v               event log
h               help
```

Acknowledged bridge commands (each answers `VX_ACK <id> OK|ERR <detail>`):

```
!<id> DRIVE FORWARD|BACKWARD|LEFT|RIGHT|STOP [speedPct]
!<id> SPEED_SET <10..100>
!<id> NOZZLE_SET <50..110>
!<id> STOP | ESTOP | RESET | PUMP_ON | PUMP_OFF | DIAGNOSTICS
!<id> MODE MANUAL|ASSISTED|AUTONOMOUS    (AUTONOMOUS is refused)
!<id> WIFI_SET <base64> | CALL <E.164> | ANSWER | HANGUP
```

`PUMP_ON` starts a bounded pump test only. Automatic water discharge stays blocked.
In ASSISTED mode the navigator stops when ultrasonic distance data is invalid.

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
- An authenticated MCP 2024-11-05 adapter over SSE/JSON-RPC. Its available
  tools are limited to implemented VYRON-X services; every control request
  still passes through Hub and the deterministic SafetyGate.
- A serial link that uses acknowledged, request-correlated firmware bridge commands
  and verified telemetry (speed, mode, distance validity). Actuation requires
  fresh connected telemetry; disconnected/stale links reject actuation, while
  STOP, E-stop and pump-off remain available. Only idempotent stop commands
  retry with the same request ID; firmware recognizes recent safe-command IDs
  and rejects conflicting reuse while reapplying the safe output.

The HTTP dashboard exchanges its long-lived setup token once for a short-lived
HttpOnly session cookie. Mutating requests use same-origin CSRF protection;
dashboard telemetry SSE uses a single-use, short-lived ticket. MCP uses an
authenticated session-bound SSE stream and CSRF-protected POSTs. Use HTTPS for
remote access.
Settings are written atomically with owner-only permissions; secret values
remain server-side and are masked in responses.
The separate embedded ESP32 dashboard sends its token in a request header,
but has no TLS or expiring session and must stay on a trusted isolated WLAN.

```bash
cd platform
export VYRON_DASHBOARD_TOKEN="$(python3 -c 'import secrets;print(secrets.token_urlsafe(24))')"
python3 -m vyron.server --port 8080        # simulator
bash ./run_tests.sh                       # platform unit tests
```

![Dashboard](assets/dashboard.png)

Optional camera preview/recording, AI visual advisory (advisory only), local
SQLite archive and optional Supabase sync are implemented in the platform; no
physical camera or live cloud credentials were available for verification.
Browser speech transcription and speech synthesis are dashboard-only. The
firmware audio module is currently a host-tested interface, PCM buffer,
downmix/VAD and fail-closed session foundation; it has no selected ESP32-S3
microphone, codec, speaker, pinout, wake-word model or physical audio support.
No trained fire-classification model exists, and a real autonomous mode does
**not** exist yet: `mode.set autonomous` is refused with `NOT_IMPLEMENTED`.
Automatic movement and automatic water discharge remain disabled pending
validated mode and suppression interlocks.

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

- Platform tests: `cd platform; python -m unittest discover -s tests -q`
  → **245 passed** in the Phase 11 working tree; Phase 10 main baseline was
  241 (see [Phase 11 report](docs/PHASE_11_FINAL_COMPLETION_REPORT.md)).
- Firmware host logic/audio-foundation tests: 295 checks passed with the host
  compiler. This does not verify physical audio or board-specific drivers.
- The official Python MCP client completed initialize, tool discovery and a
  structured status call over the authenticated SSE transport in Phase 8;
  that interoperability check was not rerun in Phase 10.
- All six board builds passed in Phase 10 and again in GitHub Actions Run #75,
  attempt 2, on commit `6f55127771f6ae27ff1db62a7c7636c2626d2467e8aee31da6abce82aa0b44ac`;
  exact sizes and tool versions are
  recorded in [docs/BUILD_REPORT.md](VYRON_X_Fire_Fighting_Car/docs/BUILD_REPORT.md).
- Phase 11 PR #6 CI Run #76 passed all eight jobs on its implementation
  commit; see [Phase 11 report](docs/PHASE_11_FINAL_COMPLETION_REPORT.md).
- Test scope: [docs/TESTING.md](VYRON_X_Fire_Fighting_Car/docs/TESTING.md).

No ESP32-S3 microphone/codec hardware or verified audio pinout was identified.
No physical board, sensor or actuator was available; compile success does not
verify wiring or physical behavior.

## Roadmap

[docs/ROADMAP.md](VYRON_X_Fire_Fighting_Car/docs/ROADMAP.md) separates implemented features from optional
hardware and planned work.

## License and Attribution

This repository is licensed under the **VYRON-X Public Attribution Non-Commercial License v1.1** ([LICENSE](./LICENSE); identifier `LicenseRef-VYRON-X-PANC-1.1`).

- **Non-commercial use only:** viewing, studying, copying, modifying, building, testing, running, deploying, and sharing are permitted only for a Non-Commercial Purpose, subject to the full license.
- **Attribution required:** retain the VYRON-X project identity, original copyright and author notices, this complete license, and the official repository link; clearly identify modifications.
- **Commercial use prohibited:** commercial manufacturing, business deployment, monetization, paid services, resale, and use for commercial advantage require prior written permission.
- **AI/ML training prohibited:** training, fine-tuning, distillation, or model improvement using Covered Materials requires prior written permission. Non-commercial AI-assisted coding is permitted only under the conditions in the LICENSE.
- **Third-party and data boundary:** third-party libraries, Arduino/ESP board packages, hardware, external services, credentials, API keys, telemetry, recordings, and operator/user data remain outside this license or under their own terms.
- **Prototype safety:** VYRON-X is experimental and is not a certified firefighting or life-safety system. Do not test it on a real uncontrolled fire or bypass physical and firmware safety interlocks. Follow [docs/SAFETY.md](VYRON_X_Fire_Fighting_Car/docs/SAFETY.md); independent professional validation is required before any real-world use.

This license is source-available and non-commercial; **it is not an OSI-approved Open Source license**. Read the complete [LICENSE](./LICENSE) before copying, modifying, building, deploying, or redistributing.

- **Project:** VYRON-X — Universal Fire Fighting Vehicle Firmware
- **Founder & Builder:** Shajeduzzaman Enan
- **Platform:** ESP32 / Arduino firmware and Python command platform
