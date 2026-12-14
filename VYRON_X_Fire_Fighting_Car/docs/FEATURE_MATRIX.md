# Feature Matrix

The table mirrors `src/boards/CapabilityRegistry.cpp`. The firmware prints the
same values at boot, so this document can be checked against a running board.

Legend: **I** implemented, **O** optional hardware, **L** limited by resources,
**U** unsupported, **N** not verified.

| Feature | ESP32-S3 | ESP32 | GIGA R1 | Mega 2560 | UNO R3 | Nano |
|---|---|---|---|---|---|---|
| Flame sensing | I | I | I | I | I | I |
| Gas sensing | I | I | I | I | I | I |
| Motor drive | I | I | I | I | I | I |
| Drive PWM | I | I | I | I | L | L |
| Nozzle servo | I | I | N | I | I | I |
| Water pump + limit | I | I | I | I | I | I |
| GSM SMS alerts | O | O | O | O | L | L |
| Emergency call | O | O | O | O | L | L |
| Wi-Fi | I | I | N | U | U | U |
| Wi-Fi dashboard | I | I | U | U | U | U |
| Bluetooth | N | N | N | U | U | U |
| OTA update | U | U | U | U | U | U |
| Ultrasonic obstacle | O | O | O | O | L | L |
| Tank level | O | O | O | O | L | L |
| Battery monitor | O | O | O | O | O | O |
| Temperature sense | U | U | U | U | U | U |
| Hardware watchdog | I | I | U | I | I | I |
| Event log | I | I | I | I | I | I |
| Serial telemetry | I | I | I | I | L | L |
| Camera / vision | U | U | U | U | U | U |
| GPS | U | U | U | U | U | U |
| Thermal imaging | U | U | U | U | U | U |
| Display | U | U | U | U | U | U |

## Why some entries are not "implemented"

- **Bluetooth**: the radio exists on ESP32, ESP32-S3 and GIGA, but this firmware
  contains no Bluetooth service. The label is "not verified" for the radio and
  the feature is not advertised as usable. No Bluetooth code is compiled.
- **OTA**: no update server, signature check or rollback exists. Not built.
- **GIGA Wi-Fi**: the radio is on the board, but this build compiles no
  networking code and the mbed core has no bundled `WebServer`. Wi-Fi is
  reported as not verified and the dashboard as unsupported.
- **GIGA drive PWM**: the HAL cannot set a PWM frequency on the mbed core, so
  the motor driver falls back to full speed.
- **GIGA watchdog**: no mbed watchdog binding in this firmware yet.
- **UNO/Nano GSM**: the COMPACT profile removes the modem driver, the buffers
  and the SMS text. The safety chain stays; alerts stay local.
- **Camera, GPS, thermal, display**: no hardware driver, no protocol and no
  pin map in this repository. They are listed so nobody assumes they exist.
- **Temperature**: the ADC path exists behind `VYRON_HAS_ANALOG_TEMP`, but no
  adapter enables it and no sensor was tested.

## Feature flags

`VYRON_HAS_*` macros in the board adapter are the single source of truth. The
registry is built from them and from the profile, so a feature that is not
compiled can never be reported as operational. Tests check that the Mega build
reports Wi-Fi as unsupported and GSM as optional hardware.
