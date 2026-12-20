# Component Inventory

## Confirmed by the original prototype

| Component | Quantity | Notes |
|---|---|---|
| ESP32-S3 development board | 1 | Primary controller |
| Digital flame sensor module | 3 | Left, right, front |
| Digital gas sensor module (MQ class) | 1 | Digital alarm output |
| DC gear motor | 2 | Drive |
| Motor driver module (L298N class) | 1 | Needs heatsink for stall current |
| Water pump | 1 | 12 V class, separate fuse |
| Relay module | 1 | Rated above pump stall current |
| Hobby servo | 1 | Nozzle |
| SIM800L module | 1 | With antenna and SIM |
| Battery pack | 1 | Voltage not specified in the prototype |
| Emergency-stop switch | 1 | Recommended; not in the original sketch |

## Optional / supported by the firmware

| Component | Flag | Default |
|---|---|---|
| HC-SR04 ultrasonic | `VYRON_HAS_ULTRASONIC` | On for ESP32-S3 and Mega |
| Tank float switch | `VYRON_HAS_TANK_SENSOR` | On for ESP32-S3 and Mega |
| Battery divider (2 resistors) | `VYRON_HAS_BATTERY_SENSE` | On for all targets |
| LM35 temperature sensor | `VYRON_HAS_ANALOG_TEMP` | Off, unverified |
| OLED/TFT display | — | Not implemented |
| Camera / vision module | — | Not implemented |

## Required support parts

| Part | Why |
|---|---|
| 3.3 V regulator (≥ 800 mA) | Controller and sensors |
| 5 V buck (≥ 1 A) | Servo |
| 4.0–4.2 V buck (≥ 2 A) | SIM800L |
| 1000 µF electrolytic | SIM800L burst current |
| 470 µF + 100 nF | Motor driver supply |
| Flyback diode | Pump motor |
| Fuses 10 A + 5 A | Battery and pump branches |
| Level divider (2 resistors) | 5 V sensor output to ESP32-S3 |
| JST/terminal blocks, ferrules | Reliable harness |

## Software dependencies

| Target | Library | Version used in verification |
|---|---|---|
| ESP32-S3 | ESP32 Arduino core | 4.0.0 |
| ESP32-S3 | No external servo library | LEDC PWM |
| Mega 2560 | Arduino AVR core | 1.8.8 |
| Mega 2560 | Servo | 1.3.0 |
| Mega 2560 | SoftwareSerial | Bundled with AVR core |

The ESP32 Arduino core 4.0.0 no longer bundles `Servo.h`. The firmware avoids
that dependency by driving the servo with LEDC. Do not add a servo library to
the ESP32 build unless you also change `NozzleServo.cpp`.
