# Phase 14 Hardware Acceptance Report

Date: 2026-12-21. Physical hardware acceptance performed: **0%**. No physical
board, sensor, motor, pump, servo, camera, audio hardware or SIM800L modem was
connected to this computer.

## Arduino CLI environment (existing installation, reused)

| Item | Observed value |
|---|---|
| Executable | `C:\Program Files\Arduino CLI\arduino-cli` (on PATH) |
| Version | `arduino-cli 1.6.1 Commit: 36efbd95c Date: 2026-12-17T17:12:47Z` |
| Config dump | `{}` (no custom config; not modified) |
| Installed cores | `arduino:avr 1.8.8`, `arduino:mbed_giga 4.6.0`, `esp32:esp32 4.0.0` (no installs or upgrades performed) |
| Installed libraries | `Servo 1.3.0` (user) |
| Connected boards | `No boards found.` |

## Six-target Arduino compile results (local, existing CLI)

Command pattern per target:
`arduino-cli compile --fqbn <FQBN> --warnings all VYRON_X_Fire_Fighting_Car`

| Target | FQBN | Core | Flash used | Static RAM used | Result |
|---|---|---|---|---|---|
| ESP32-S3 | `esp32:esp32:esp32s3` | `esp32:esp32@4.0.0` | 1,053,550 / 1,310,720 bytes (80%) | 49,900 / 327,680 bytes (15%), 277,780 free | EXIT 0 |
| ESP32 | `esp32:esp32:esp32` | `esp32:esp32@4.0.0` | 1,060,687 / 1,310,720 bytes (80%) | 51,828 / 327,680 bytes (15%), 275,852 free | EXIT 0 |
| Arduino GIGA R1 WiFi | `arduino:mbed_giga:giga` | `arduino:mbed_giga@4.6.0` | 156,456 / 1,966,080 bytes (7%) | 49,320 / 523,624 bytes (9%), 474,304 free | EXIT 0 |
| Arduino Mega 2560 | `arduino:avr:mega` | `arduino:avr@1.8.8` | 35,508 / 253,952 bytes (13%) | 3,437 / 8,192 bytes (41%), 4,755 free | EXIT 0 |
| Arduino UNO R3 | `arduino:avr:uno` | `arduino:avr@1.8.8` | 25,408 / 32,256 bytes (78%) | 1,682 / 2,048 bytes (82%), 366 free | EXIT 0 |
| Arduino Nano Classic | `arduino:avr:nano` | `arduino:avr@1.8.8` | 25,420 / 30,720 bytes (82%) | 1,694 / 2,048 bytes (82%), 354 free | EXIT 0 |

Warning/error lines captured from the compile output: none for the completed
targets (the command used `--warnings all`). UNO and Nano keep very small
static-memory headroom; advanced features must remain disabled there and
stack use needs hardware measurement.

## What compile success does and does not prove

- Proves: the sketch, board adapters and conditional compilation build with
  the installed cores and Servo library for these six FQBNs.
- Does not prove: real GPIO/PWM/timer/servo/motor behaviour, memory safety
  under runtime load, watchdog behaviour, sensor calibration, power integrity
  or E-stop wiring.

## Physical acceptance still required (all NOT VERIFIED)

Per `docs/PHASE_12_HARDWARE_ACCEPTANCE_PLAN.md`:

1. Supervised E-stop test during motion, latch and reset behaviour.
2. Motor hold timeout, stale telemetry and communication loss.
3. Pump interlocks: class A only, tank/battery/temperature/overrun/cooldown.
4. Nozzle range limits 50..110 and servo motion under load.
5. Watchdog reset and power-loss safe boot state.
6. Autonomous and automatic-discharge refusal on real firmware.
7. One remote path per transport on hardware (HTTP/MCP/Telegram/WhatsApp/voice).
8. ESP-IDF voice board: I2S tone, microphone capture, UART bridge `VX_ACK`,
   telemetry freshness, HTTPS MCP with real certificate/token.
9. Camera capture and recording with real camera/FFmpeg.
10. SIM800L modem registration, caller ID, PIN, SMS and supervised audio path.

## ESP-IDF build result

**NOT RUN / NOT VERIFIED.** `idf.py` was not found on PATH, `IDF_PATH` is
unset, and no ESP-IDF installation directory was present. Only the host-testable
core and adapter code exist; host tests (312 checks) do not verify ESP-IDF
application compilation, I2S timing, TLS server or UART behaviour.

Reproducible build procedure (from `docs/PHASE_12_EMBEDDED_VOICE_MCP.md`):

```bash
cd firmware/esp-idf
idf.py set-target esp32s3
idf.py menuconfig   # set real pins, Wi-Fi, device token, TLS cert/key
idf.py build flash monitor
```

No pin numbers, tokens or certificates are pre-filled in the repository.
