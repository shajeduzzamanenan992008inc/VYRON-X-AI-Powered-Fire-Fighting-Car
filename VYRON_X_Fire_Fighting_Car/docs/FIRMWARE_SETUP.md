# Firmware Setup

## 1. Requirements

- Arduino IDE 2.x, or arduino-cli ≥ 1.x
- ESP32 Arduino core 4.0.0 (ESP32-S3, ESP32)
- Arduino AVR core 1.8.8 (Mega, UNO, Nano)
- Arduino mbed GIGA core 4.6.0 (GIGA R1 WiFi)
- Servo 1.3.0 (AVR and GIGA only; ESP32 uses LEDC)

## 2. Open the sketch

```
VYRON_X_Fire_Fighting_Car/VYRON_X_Fire_Fighting_Car.ino
```

The folder name must match the sketch name. Do not rename the `.ino` file.
`src/` is compiled recursively.

## 3. Configure before the first flash

Edit `src/config/FeatureConfig.h`:

```cpp
constexpr char EMERGENCY_PHONE[] = "+8801712345678";   // GSM builds only
constexpr char WIFI_SSID[] = "...";                    // dashboard builds
constexpr char WIFI_PASSWORD[] = "...";
constexpr char DASHBOARD_TOKEN[] = "...";
constexpr bool ENABLE_EMERGENCY_CALL = false;           // keep disabled until audio is physically validated
```

Placeholders are detected: the modem will not send and the dashboard will not
start. `EMERGENCY_PHONE` is used for SMS; outgoing calls must remain disabled
until the complete SIM800L audio path and emergency-call workflow have been
implemented and physically validated. Keep real values in a local copy, not
in Git.

The pin numbers and polarity live in `src/boards/<Board>/BoardAdapter.h`. Edit
them only after checking the real harness.

## 4. Select the board

| Target | IDE board | FQBN | Profile |
|---|---|---|---|
| ESP32-S3 | "ESP32S3 Dev Module" | `esp32:esp32:esp32s3` | FULL |
| ESP32 | "ESP32 Dev Module" | `esp32:esp32:esp32` | FULL |
| GIGA R1 WiFi | "Arduino Giga R1" | `arduino:mbed_giga:giga` | FULL |
| Mega 2560 | "Arduino Mega or Mega 2560" | `arduino:avr:mega` | FULL |
| UNO R3 | "Arduino Uno" | `arduino:avr:uno` | COMPACT |
| Nano Classic | "Arduino Nano" (ATmega328P) | `arduino:avr:nano` | COMPACT |

The profile is selected by the adapter. Do not force `VYRON_PROFILE_FULL` on a
328P board; the RAM will not fit.

For the ESP32-S3, keep the default flash size and the 1.31 MB application
partition. The build uses 78 % of it.

## 5. Compile with Arduino CLI

```bash
arduino-cli core install esp32:esp32 \
  --additional-urls https://espressif.github.io/arduino-esp32/package_esp32_index.json
arduino-cli core install arduino:avr
arduino-cli core install arduino:mbed_giga
arduino-cli lib install Servo

arduino-cli compile --fqbn esp32:esp32:esp32s3 VYRON_X_Fire_Fighting_Car
arduino-cli compile --fqbn arduino:avr:mega      VYRON_X_Fire_Fighting_Car
```

The ESP32 link is slow. Use `--build-path` to reuse objects between attempts.

## 6. Self-test codes

| Code | Check | Failure action |
|---|---|---|
| D01 | Controller boot | always passes after boot |
| D02 | Pin map valid | duplicate or missing pin in the adapter |
| D03 | Flame inputs configured | fix the pin map |
| D04 | Gas input configured | fix the pin map |
| D05 | Motor outputs at safe stop | check driver wiring |
| D06 | Pump output commanded OFF | check relay wiring/polarity |
| D07 | Servo attach (WARN) | check servo power/signal |
| D08 | GSM modem responds (WARN) | check supply, baud, SIM |
| D09 | GSM registered (WARN) | check antenna, SIM credit |
| D10 | Emergency contact (WARN) | set a real number |
| D11 | Battery sense (SKIP/WARN) | check divider |
| D12 | Water tank (SKIP/WARN) | check float switch |
| D13 | Fault register clear (WARN) | read the fault code |

A PASS means the software path is correct. It does not prove that an actuator
moved.

## 7. Serial console (115200 baud)

```
w a s d   move (1.2 s pulse, repeat to hold)
x         stop
e         emergency stop
r         reset after stop/fault
p         pump test 1.5 s
c         calibration/polarity check
i         diagnostics + capability table
t         status
v         event log
h         help
```

Manual movement is refused in `BOOT`, `HARDWARE_SELF_TEST`, `FAULT` and
`EMERGENCY_STOP`, and while an E-stop or critical fault is latched.

## 8. Wi-Fi dashboard

Only ESP32 and ESP32-S3. Set non-placeholder values, then open:

```
http://<device-ip>/
```

Enter the dashboard token in the page. It is sent in the `X-VYRON-Token`
request header and is never placed in the URL or browser storage. The embedded
dashboard is local-only, has no TLS, and should only be used on a trusted,
isolated WLAN; it is not hardened for the internet. It is not compiled for
GIGA, AVR boards or the COMPACT profile.

## 9. First power-up

1. Disconnect the pump or remove its fuse.
2. Connect USB only. Watch the console.
3. Expected: board name, MCU, capability table, self-test, `STATE -> IDLE`.
4. Send `e` then `r` to check the E-stop latch.
5. Set the flame polarity with `c` before you connect the pump.
