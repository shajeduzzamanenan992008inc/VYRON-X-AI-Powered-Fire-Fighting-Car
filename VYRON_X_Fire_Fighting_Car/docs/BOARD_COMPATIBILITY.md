# Board Compatibility

Every result below is a fresh Phase 10 compile with the versions in
`BUILD_REPORT.md`. "Builds" means the firmware linked for that target; it does
not mean the wiring or an actuator was tested on that board.

| Board | Adapter | Build | Host tests | Flash | Static RAM | Profile |
|---|---|---|---|---|---|---|
| ESP32-S3 | `src/boards/ESP32S3` | **Pass** | Pass (295 host checks) | 1 053 550 B (80 %) | 49 900 B (15 %) | FULL |
| ESP32 | `src/boards/ESP32` | **Pass** | Pass (295 host checks) | 1 060 687 B (80 %) | 51 828 B (15 %) | FULL |
| Arduino GIGA R1 WiFi | `src/boards/ArduinoGIGA` | **Pass** | Pass (295 host checks) | 156 456 B (7 %) | 49 320 B (9 %) | FULL |
| Mega 2560 | `src/boards/ArduinoMega` | **Pass** | Pass (295 host checks) | 35 508 B (13 %) | 3 437 B (41 %) | FULL |
| UNO R3 | `src/boards/ArduinoUNO` | **Pass** | Pass (295 host checks) | 25 408 B (78 %) | 1 682 B (82 %) | COMPACT |
| Nano Classic | `src/boards/ArduinoNano` | **Pass** | Pass (295 host checks) | 25 420 B (82 %) | 1 694 B (82 %) | COMPACT |

The host tests build the logic with the Mega adapter. They are not a board
build; see `TESTING.md`. Firmware compile and physical verification remain
separate evidence levels. No physical board was connected during Phase 10.

## Per-board notes

### ESP32-S3 (primary)

- Full profile, Wi-Fi dashboard, LEDC servo, hardware UART 1 for GSM.
- Flash use is 80 % of the default 1.31 MB application partition. A smaller
  partition scheme will fail to link.
- 3.3 V only. GPIO 1 is used for the battery divider; check your module.

### ESP32 (classic)

- Separate adapter, not a copy of the S3 map. GPIO 34/35/39 are input-only and
  have no pull-ups, so the flame sensors and tank switch use plain inputs.
- Same feature set as the S3 build.
- **These pins have not been checked on a physical classic ESP32.**

### Arduino GIGA R1 WiFi

- Core `arduino:mbed_giga` 4.6.0. `Serial1` (D0/D1) is the GSM port.
- Wi-Fi hardware exists, but no networking code is compiled: the GIGA core
  does not bundle the `WebServer` library used by the dashboard. The
  capability table reports `wifi=NOT_VERIFIED`,
  `wifi_dashboard=UNSUPPORTED`.
- Motor PWM is limited: the HAL cannot select a PWM frequency on the mbed core,
  so the motors run at full speed (`drive_pwm=LIMITED`).
- Servo uses `mbed::PwmOut`; it compiles but was **not** measured on hardware
  (`nozzle_servo=NOT_VERIFIED`).
- No watchdog binding yet (`hardware_watchdog=UNSUPPORTED`).

### Arduino Mega 2560

- Servo 1.3.0 and the bundled SoftwareSerial (D2/D3). No Wi-Fi or Bluetooth.
- 4 755 B of static RAM remain for the stack. The deepest path is the SMS
  format plus the status line.

### Arduino UNO R3 and Nano Classic

- Both use the COMPACT profile. They now **build** instead of stopping with an
  error. Earlier measurements (3 089 B) came from the full profile; the compact
  profile removes GSM, the dashboard, the ultrasonic/tank sensors, periodic
  telemetry and shortens the event log. AVR runtime strings also moved to flash.
- Pins 8 and 13 are not PWM capable: the left motor channel runs at full speed
  (`drive_pwm=LIMITED`).
- The servo library uses timer 1 on pin 13. It is the only servo in the system.
- GSM and the Wi-Fi dashboard are not available. Alerts stay local.
- 366 B (UNO) and 354 B (Nano) of static RAM remain for the stack. The compiler
  warns of low memory; do not add large local buffers. Stack stability has not
  been measured on physical boards.

## Meaning of the capability labels

| Label | Meaning |
|---|---|
| `IMPLEMENTED` | Compiled into this build and used by the scheduler |
| `OPTIONAL_HW` | Compiled, needs an external module to be useful |
| `LIMITED` | Compiled with reduced function (no PWM, no SMS, ...) |
| `UNSUPPORTED` | Not available on this board/build |
| `NOT_VERIFIED` | Code exists, no measurement on that board yet |

The firmware prints this table at boot and on the `i` command.

## Unresolved hardware assumptions

- The physical variant of every board (especially the classic ESP32 module and
  the GIGA revision) is unknown.
- Flame sensor polarity is assumed active LOW, as in the original prototype.
- The pump relay is assumed active HIGH.
- The battery divider ratio is 5.0 and must be measured on the real harness.
- The E-stop is assumed a normally-closed switch to GND on the adapter pin.
