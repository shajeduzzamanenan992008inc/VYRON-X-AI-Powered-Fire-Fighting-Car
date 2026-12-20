# Pin Mapping

The numbers come from the board adapters in `src/boards/<Board>/BoardAdapter.h`.
`config/PinConfig.h` exposes them as one logical map and validates it at boot.
Every pin is an engineering default, not a verified harness.

## ESP32-S3 (primary)

| Function | GPIO | Notes |
|---|---|---|
| Flame left / right / front | 4 / 5 / 6 | active LOW |
| Gas alarm | 7 | active LOW, digital |
| Motor left IN1 / IN2 | 8 / 9 | LEDC PWM |
| Motor right IN1 / IN2 | 10 / 11 | LEDC PWM |
| Pump relay | 12 | active HIGH |
| Nozzle servo | 13 | 50 Hz LEDC |
| Emergency stop | 14 | `INPUT_PULLUP`, switch to GND |
| GSM TX / RX | 17 / 18 | UART1; divider on RX |
| Ultrasonic TRIG / ECHO | 16 / 21 | optional |
| Tank float switch | 38 | `INPUT_PULLUP` |
| Battery sense | 1 | ADC1, divider 5.0 |

## ESP32 (classic)

| Function | GPIO | Notes |
|---|---|---|
| Flame left / right / front | 34 / 35 / 32 | 34 and 35 are input-only, no pull-up |
| Gas alarm | 33 | active LOW |
| Motor left IN1 / IN2 | 18 / 19 | LEDC PWM |
| Motor right IN1 / IN2 | 21 / 22 | LEDC PWM |
| Pump relay | 23 | active HIGH |
| Nozzle servo | 13 | 50 Hz LEDC |
| Emergency stop | 4 | `INPUT_PULLUP` |
| GSM TX / RX | 17 / 16 | UART2 |
| Ultrasonic TRIG / ECHO | 5 / 15 | optional |
| Tank float switch | 39 | input only, no pull-up |
| Battery sense | 36 | ADC1 |

## Arduino GIGA R1 WiFi

| Function | Pin | Notes |
|---|---|---|
| Flame left / right / front | 4 / 5 / 6 | active LOW, 3.3 V |
| Gas alarm | 7 | active LOW |
| Motor left IN1 / IN2 | 8 / 9 | full speed only |
| Motor right IN1 / IN2 | 10 / 11 | full speed only |
| Pump relay | 12 | active HIGH |
| Nozzle servo | 13 | `mbed::PwmOut`, 50 Hz |
| Emergency stop | A0 | `INPUT_PULLUP` |
| GSM TX / RX | 1 / 0 | `Serial1` D1/D0 |
| Ultrasonic TRIG / ECHO | 22 / 23 | optional |
| Tank float switch | A2 | `INPUT_PULLUP` |
| Battery sense | A1 | 16-bit ADC |

## Arduino Mega 2560

| Function | Pin | Notes |
|---|---|---|
| Flame left / right / front | 4 / 5 / 6 | active LOW |
| Gas alarm | 7 | active LOW |
| Motor left IN1 / IN2 | 8 / 9 | 9 is PWM |
| Motor right IN1 / IN2 | 10 / 11 | both PWM |
| Pump relay | 12 | active HIGH |
| Nozzle servo | 13 | Servo 1.3.0 |
| Emergency stop | A0 | `INPUT_PULLUP` |
| GSM TX / RX | 3 / 2 | SoftwareSerial |
| Ultrasonic TRIG / ECHO | 22 / 23 | optional |
| Tank float switch | A2 | `INPUT_PULLUP` |
| Battery sense | A1 | 10-bit ADC |

## Arduino UNO R3 and Nano Classic

| Function | Pin | Notes |
|---|---|---|
| Flame left / right / front | 4 / 5 / 6 | active LOW |
| Gas alarm | 7 | active LOW |
| Motor left IN1 / IN2 | 8 / 9 | pin 8 has no PWM |
| Motor right IN1 / IN2 | 10 / 11 | PWM |
| Pump relay | 12 | active HIGH |
| Nozzle servo | 13 | Servo 1.3.0 |
| Emergency stop | A0 | `INPUT_PULLUP` |
| Battery sense | A1 | 10-bit ADC |
| GSM / ultrasonic / tank | — | removed by the COMPACT profile |

## Validation

`pin::validate()` runs at boot (self-test D02). It rejects:

- the same pin used for two functions (`DUPLICATE_PIN`)
- a missing pump pin (`PUMP_PIN_MISSING`)
- a missing E-stop pin (`ESTOP_PIN_MISSING`)

A failure sends the system to `FAULT` instead of driving outputs.

## Electrical checks

- 3.3 V boards: divide or shift every 5 V sensor output.
- Sensors powered from 5 V can output 5 V. Check the module.
- Keep motor and pump currents out of the logic ground. Use a star ground at
  the battery negative.
- The relay module must be rated for the pump current and have a flyback diode
  on the coil if it is a bare relay.
