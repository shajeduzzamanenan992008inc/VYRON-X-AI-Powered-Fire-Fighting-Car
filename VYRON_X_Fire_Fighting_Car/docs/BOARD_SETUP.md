# Board Setup

Install only the cores you need. Every command was used for the recorded build.

## 1. Tool versions

| Tool | Version used |
|---|---|
| arduino-cli | 1.6.0 |
| ESP32 core | `esp32:esp32` 4.0.0 |
| AVR core | `arduino:avr` 1.8.8 |
| GIGA core | `arduino:mbed_giga` 4.6.0 |
| Servo library | 1.3.0 (AVR only) |

## 2. Install

```bash
arduino-cli core install esp32:esp32 \
  --additional-urls https://espressif.github.io/arduino-esp32/package_esp32_index.json
arduino-cli core install arduino:avr
arduino-cli core install arduino:mbed_giga
arduino-cli lib install Servo
```

## 3. Board settings

| Board | FQBN | Important settings |
|---|---|---|
| ESP32-S3 | `esp32:esp32:esp32s3` | default flash 8 MB, app partition ≥ 1.31 MB |
| ESP32 | `esp32:esp32:esp32` | default 4 MB module |
| GIGA R1 WiFi | `arduino:mbed_giga:giga` | default |
| Mega 2560 | `arduino:avr:mega` | default |
| UNO R3 | `arduino:avr:uno` | default |
| Nano Classic | `arduino:avr:nano` | ATmega328P, old bootloader if needed |

Do not select a Nano 33, Nano Every or Nano ESP32. They are different MCUs and
the firmware rejects them at compile time.

## 4. Open the sketch

Open `VYRON_X_Fire_Fighting_Car/VYRON_X_Fire_Fighting_Car.ino`. The folder name
must match the sketch name. `src/` is compiled recursively by the IDE.

## 5. Configure

Before the first upload, edit `src/config/FeatureConfig.h`:

- `EMERGENCY_PHONE` (GSM builds)
- `WIFI_SSID`, `WIFI_PASSWORD`, `DASHBOARD_TOKEN` (dashboard builds)

Placeholders are detected. The modem refuses to send and the dashboard refuses
to start until real values are set. Do not commit real values. The Python
dashboard settings panel writes `.env` atomically with owner-only permissions;
firmware Wi-Fi settings may be provisioned over the physically attached serial
bridge. Neither flow has been validated against physical hardware in Phase 3.

Edit `src/boards/<Board>/BoardAdapter.h` only after checking the harness: the
pin numbers, `FLAME_ACTIVE_LOW`, `GAS_ACTIVE_LOW`, `PUMP_RELAY_ACTIVE_HIGH` and
`ESTOP_ACTIVE_LOW` are all engineering defaults.

## 6. Compile

```bash
arduino-cli compile --fqbn esp32:esp32:esp32s3 VYRON_X_Fire_Fighting_Car
arduino-cli compile --fqbn arduino:avr:uno    VYRON_X_Fire_Fighting_Car
```

The ESP32 link step is slow (several minutes on a small machine). Use a
persistent `--build-path` to keep object files between attempts:

```bash
arduino-cli compile --fqbn esp32:esp32:esp32s3 \
  --build-path /tmp/vyron-s3 VYRON_X_Fire_Fighting_Car
```

## 7. First power-up

1. Leave the pump disconnected or its fuse out.
2. Connect USB only. Open the serial monitor at 115200 baud.
3. The boot output must show the board name, the capability table and a
   self-test. Any `FAIL` line sends the system to `FAULT`.
4. Send `e` to check the E-stop latch, then `r` to reset (release the switch
   first).
5. Check the flame polarity with `c` before connecting the pump.

## 8. Board-specific wiring cautions

- ESP32 / ESP32-S3 / GIGA: 3.3 V logic. Divide or shift every 5 V sensor
  output. Never feed 5 V into a GPIO.
- Mega / UNO / Nano: 5 V logic. The ESP32 is not 5 V tolerant; do not swap
  boards without checking the harness.
- SIM800L: separate 4.0–4.2 V supply with bulk capacitance. Do not power it
  from the board's 3.3 V or 5 V pin.
- GIGA: `Serial1` is D0/D1. Those pins are also the default serial pins on
  some shields; check for conflicts.
