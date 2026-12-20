# Arduino Compatibility

This file is kept for existing links. The detailed six-board matrix is in
[BOARD_COMPATIBILITY.md](BOARD_COMPATIBILITY.md).

## Summary

| Board | FQBN | Result | Profile |
|---|---|---|---|
| ESP32-S3 | `esp32:esp32:esp32s3` | builds | FULL |
| ESP32 | `esp32:esp32:esp32` | builds | FULL |
| Arduino GIGA R1 WiFi | `arduino:mbed_giga:giga` | builds | FULL |
| Mega 2560 | `arduino:avr:mega` | builds | FULL |
| UNO R3 | `arduino:avr:uno` | builds | COMPACT |
| Nano Classic | `arduino:avr:nano` | builds | COMPACT |

## What changed from the first phase

The first phase rejected the UNO and Nano with a compile error because the full
firmware needed 3 089 B of static RAM. Phase 2 adds a COMPACT profile:

- GSM, dashboard, ultrasonic, tank sensor and periodic telemetry are not
  compiled;
- the event log is shorter;
- runtime name strings are read from flash (`PSTR`) on AVR;
- unused module sources are excluded with `#if VYRON_HAS_*`.

Measured result: UNO 1 491 B (72 %), Nano 1 503 B (73 %), with 557/545 B left
for the stack. Both build.

## Remaining limitations

- UNO/Nano: no PWM on the left channel (pin 8), no GSM, no Wi-Fi dashboard,
  no ultrasonic or tank sensor.
- Mega: no Wi-Fi or Bluetooth.
- GIGA: no dashboard (no `WebServer` in the mbed core), no drive PWM, servo not
  verified on hardware, no watchdog binding.
- No target has an OTA update path.

## What "builds" means

The firmware compiles and links with the recorded core and library versions. No
physical board, sensor or actuator was available, so wiring and behaviour are
still unverified.
