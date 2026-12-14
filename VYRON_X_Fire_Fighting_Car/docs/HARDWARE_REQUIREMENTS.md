# Hardware Requirements

## Required for every build

| Item | Requirement |
|---|---|
| Controller | One supported board (see `BOARD_COMPATIBILITY.md`) |
| Flame sensors | 3 × digital flame sensor modules, 3.3 V or 5 V according to the board |
| Gas sensor | 1 × module with a digital alarm output (MQ-2/MQ-5 class) |
| Motor driver | Dual H-bridge rated above the stall current of both motors |
| Motors | 2 × DC gear motors |
| Pump | Water pump with a relay or MOSFET stage rated above its current |
| Nozzle servo | 1 × hobby servo, 4.8–6 V, 500–2500 µs |
| Emergency stop | Physical switch that removes actuator power (normally closed) |
| Protection | Fuse on the battery, flyback diodes, bulk capacitors, star ground |

The firmware does not replace any of these parts. A GPIO can never drive a
motor, a pump or a relay coil directly.

## Optional hardware

| Item | Used for | Boards |
|---|---|---|
| SIM800L + antenna + 4.0–4.2 V supply | SMS alert and optional call | ESP32-S3, ESP32, GIGA, Mega |
| HC-SR04 ultrasonic | Obstacle stop | ESP32-S3, ESP32, GIGA, Mega |
| Float switch | Low-tank pump interlock | ESP32-S3, ESP32, GIGA, Mega |
| Battery divider | Voltage monitoring | all |
| Wi-Fi access point | Local dashboard | ESP32-S3, ESP32 |

## Power and logic levels

| Board | Logic | ADC | Do not |
|---|---|---|---|
| ESP32-S3 | 3.3 V | 12 bit, 3.3 V ref | apply 5 V to a GPIO |
| ESP32 | 3.3 V | 12 bit, 3.3 V ref | use 34–39 as outputs |
| GIGA R1 | 3.3 V | 16 bit, 3.3 V ref | apply 5 V to a GPIO |
| Mega 2560 | 5 V | 10 bit, 5 V ref | power the servo from the 5 V pin |
| UNO R3 | 5 V | 10 bit, 5 V ref | exceed 20 mA per pin |
| Nano | 5 V | 10 bit, 5 V ref | exceed 20 mA per pin |

## Current budget (guidance, not a measurement)

- SIM800L: bursts above 2 A during transmission. Use a dedicated supply.
- Pump: measure it. Size the relay/MOSFET and the fuse for the measured stall
  or inrush current, not the rated current.
- Servo: 0.5–1 A stall. Power it from a separate 5–6 V rail with a common
  ground. Never from a GPIO.
- Motors: stall current can be several amperes. The driver must handle it.

## What was not available in this environment

No physical board, sensor, servo, relay or SIM800L was connected while this
firmware was written. All timing, polarity and current figures are engineering
defaults, not measurements. Measure before you power a real pump.
