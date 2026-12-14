# Hardware Guide

VYRON-X is a prototype vehicle. This page separates **existing prototype
hardware** (confirmed by the original sketch), **optional hardware** (supported
by the firmware when fitted) and **assumptions** that need physical checks.

## 1. Existing prototype hardware

Confirmed by the original firmware and its comments:

| Item | Purpose | Interface in firmware |
|---|---|---|
| ESP32-S3 dev board (or AVR board) | Controller | — |
| 3 × digital flame sensor modules | Fire direction | Active LOW inputs |
| 1 × digital gas sensor module | Gas alarm | Active LOW input |
| 2 × DC gear motors | Drive | 4 direction inputs |
| Motor driver (L298N class) | Motor power stage | Both inputs HIGH = brake |
| Water pump | Suppression | Relay, active HIGH |
| Relay module | Pump switching | Single GPIO |
| Hobby servo | Nozzle aim | PWM |
| SIM800L + SIM + antenna | SMS/call | UART / SoftwareSerial |
| Battery pack | Power | Not measured in the prototype |

The original sketch did not measure battery voltage, tank level, distance or
temperature. Those features are optional and disabled unless the hardware and
the feature flags exist.

## 2. Optional hardware

| Item | Flag / pin | Behaviour when absent |
|---|---|---|
| HC-SR04 ultrasonic | `VYRON_HAS_ULTRASONIC` | Navigation runs without obstacle stop |
| Tank float switch | `VYRON_HAS_TANK_SENSOR` | No low-water interlock |
| Battery divider | `VYRON_HAS_BATTERY_SENSE` | No voltage warning |
| LM35/NTC analog temperature | `VYRON_HAS_ANALOG_TEMP` (off) | Not compiled |
| OLED/TFT, camera, BLE | not implemented | — |

Optional sensors never block the base system: each read is behind a compile
flag and a pin check.

## 3. Power budget (must be measured)

| Load | Typical | Peak | Supply |
|---|---|---|---|
| ESP32-S3 | 120 mA | 350 mA (Wi-Fi TX) | 3.3 V regulator |
| SIM800L | 20 mA idle | **2 A burst** | separate 4.0–4.2 V, ≥ 2 A |
| Servo | 100 mA idle | 700 mA–1 A stall | 5 V, ≥ 1 A |
| Pump | depends | stall current + margin | battery via relay/fuse |
| Motors | depends | stall current | battery via driver |

Rules:

- Never power motors, pump or servo from the controller's regulator.
- Give the SIM800L its own supply and 1000 µF bulk capacitance.
- Size the battery fuse for the total stall current, and give the pump its own
  fuse.
- Leave headroom of at least 30 % on the relay and driver ratings.

## 4. Protection

- Fuse at the battery positive, as close to the battery as practical.
- Separate fuse for the pump branch.
- Flyback diode across the pump motor and across any relay coil driven
  directly.
- 100 nF + 470 µF at the motor driver supply.
- TVS or RC snubber across long motor leads if resets occur.
- Reverse-polarity protection (ideal-diode or MOSFET) is recommended.
- A physical E-stop that removes actuator power, independent of firmware.

## 5. Signal levels

| Signal | Level | Action |
|---|---|---|
| ESP32-S3 GPIO | 3.3 V | Never apply 5 V |
| Flame/gas module output | often 5 V | Divider or level shifter |
| HC-SR04 ECHO | 5 V | Divider required |
| SIM800L RX | 2.8–3.3 V tolerant | Verify; divider if unsure |
| Relay input | 3.3–5 V | Check module threshold |
| Servo signal | 3.3 V pulse | Usually accepted; verify |

## 6. GPIO constraints (ESP32-S3)

- GPIO 0, 3, 45, 46 are strapping pins: avoid for actuators.
- GPIO 19/20 are USB D−/D+ on native-USB modules.
- GPIO 26–32 are used by flash; 33–37 may be used by octal PSRAM.
- ADC2 pins are unavailable while Wi-Fi is active; battery sense uses ADC1
  (GPIO 1) for this reason.
- The chosen pins are documented in `PIN_MAPPING.md` and remain **unverified**
  against your exact module.

## 7. Unverified assumptions

These come from the prototype and must be checked:

1. Flame and gas sensor outputs are active LOW.
2. Both motor inputs HIGH brakes the motor instead of shorting the driver.
3. The pump relay is active HIGH.
4. The pump can run for 8 s without damage; a real pump may need a different
   limit. Change `PUMP_MAX_RUN_MS` only after checking the pump datasheet.
5. The battery divider ratio is 5.0.
6. The SIM800L module is 3.3 V logic compatible and unlocked.

If any assumption is wrong, fix `BoardConfig.h`/`FeatureConfig.h` and re-test
on the bench with the pump disconnected.
