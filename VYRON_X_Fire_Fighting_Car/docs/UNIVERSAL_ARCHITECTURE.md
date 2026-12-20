# Universal Architecture

VYRON-X is one firmware with six board adapters. Shared logic never talks to a
pin, a UART or a timer directly. It uses the hardware abstraction layer (HAL).

## Layers

```
VYRON_X_Fire_Fighting_Car.ino    orchestration, console, state dispatch
        |
src/core/                       state machine, event log, held command, watchdog
src/sensors/ src/motors/        feature modules (portable C++)
src/fire_system/ src/navigation/
src/safety/ src/diagnostics/
src/telemetry/ src/gsm/ src/connectivity/ src/audio/
        |
src/hal/                        GPIO, analog, PWM, servo, UART, timing, watchdog
        |
src/boards/<Board>/BoardAdapter.h   pins, voltage, ADC, PWM, feature flags
src/config/BoardConfig.h        compile-time board detection and profile
src/config/PinConfig.h          one logical pin map + runtime validation
src/boards/CapabilityRegistry   what this build can really do
```

## Board detection

`config/BoardConfig.h` detects the target from compiler macros:

| Macro | Board |
|---|---|
| `CONFIG_IDF_TARGET_ESP32S3` | ESP32-S3 |
| `CONFIG_IDF_TARGET_ESP32` | ESP32 |
| `ARDUINO_ARCH_MBED` + `ARDUINO_GIGA` | GIGA R1 WiFi |
| `__AVR_ATmega2560__` | Mega 2560 |
| `ARDUINO_AVR_NANO` | Nano Classic |
| `ARDUINO_AVR_UNO` | UNO R3 |

An unknown target, an unsupported ESP32 variant, a non-GIGA mbed board, or a
bare 328P target without a variant stops the build with an `#error`. A forced
`VYRON_TARGET_BOARD` that disagrees with the compiler also stops the build. The
firmware never falls back silently to another board's pin map.

## HAL interfaces

| Header | Service | Implementation differences |
|---|---|---|
| `hal/GpioInterface.h` | digital in/out, pull-ups, pulse | Arduino pin API on all boards |
| `hal/AnalogInterface.h` | raw ADC and volts | ESP32 `analogReadMilliVolts`, AVR/GIGA ratio |
| `hal/PwmInterface.h` | motor PWM | ESP32 LEDC, AVR `analogWrite`, mbed unsupported |
| `hal/ServoInterface.h` | 50 Hz servo | ESP32 LEDC, AVR Servo 1.3.0, mbed PwmOut |
| `hal/UartInterface.h` | modem serial | ESP32 `HardwareSerial(1)`, mbed `Serial1`, AVR `SoftwareSerial` |
| `hal/TimerInterface.h` | non-blocking time | one place for `millis()` and rollover |
| `core/Watchdog.h` | watchdog supervision | ESP32 task WDT, AVR WDT, mbed none |

`VYRON_PIN_NONE` is a safe no-op in every HAL call, so an optional sensor that
is not wired never causes a bus access.

`audio/AudioSubsystem` currently provides hardware-neutral format validation,
bounded PCM storage/downmix, energy VAD and fail-closed session state. Host
tests exercise these foundations only. It is not connected to the firmware
orchestrator/HAL and provides no I2S, DMA, codec, wake-word, Opus, network
transport or board pin configuration. Do not treat it as audio hardware
support.

## Profiles

The profile decides which optional modules are compiled.

| | FULL | COMPACT |
|---|---|---|
| Boards | ESP32-S3, ESP32, GIGA, Mega | UNO, Nano |
| GSM + SMS/call | yes | no |
| Wi-Fi dashboard | ESP32-S3, ESP32 | no |
| Ultrasonic + tank | yes | no |
| Periodic telemetry | yes | no (status on demand) |
| Event log depth | 32 | 12 |
| Runtime strings | RAM | flash via `PSTR` (AVR) |

The COMPACT build keeps every safety function: E-stop latch, fault latches,
pump limit and cooldown, watchdog, safe boot and self-test.

## Request and decision flow

```
sensors -> FlameSensors / GasSensor / OptionalSensors
        -> SafetyManager (E-stop + faults)
        -> StateMachine (validated transitions)
        -> SuppressionController / MotorDriver / NozzleServo
        -> HAL -> pins
```

Every decision is non-blocking. The only long waits are the bounded HC-SR04
echo (`pulseIn`, max 25 ms) and the bounded AT command timeouts inside the GSM
state machine.

## Adding a board

1. Add `src/boards/<Name>/BoardAdapter.h` with pins, voltage, ADC, PWM and
   `VYRON_HAS_*` flags.
2. Add its detection branch in `config/BoardConfig.h`.
3. Add its capability table entries in `src/boards/CapabilityRegistry.cpp`.
4. Compile it, record flash/RAM, and add it to `BOARD_COMPATIBILITY.md`.
5. Do not claim a feature that the build does not contain.
