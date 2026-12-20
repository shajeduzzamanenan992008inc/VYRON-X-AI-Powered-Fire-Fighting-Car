# ESP32-S3 Setup (Primary Target)

## 1. Board support

1. Arduino IDE → Preferences → Additional Board Manager URLs:
   `https://espressif.github.io/arduino-esp32/package_esp32_index.json`
2. Boards Manager → install **esp32** by Espressif. Verified with **4.0.0**.
3. Select **ESP32S3 Dev Module**.

Recommended options for a typical module:

| Option | Value |
|---|---|
| Flash size | 8 MB (or your module's size) |
| Partition scheme | Default 4 MB with spiffs (large app) |
| PSRAM | Disabled unless your module has it |
| Upload speed | 921600 (use 115200 if uploads fail) |
| USB CDC on boot | Enabled only if you use the native USB port for serial |

The application uses 1 024 322 bytes (78 % of 1 310 720). A partition scheme
with a smaller app slot will not link. If flash is tight, reduce the dashboard
page or event log; do not guess by shrinking the partition.

## 2. Serial ports

- ESP32-S3 has a native USB port and usually a UART bridge port.
- The firmware prints on `Serial` (USB CDC or UART0 depending on the board
  option).
- The SIM800L uses **UART1** on GPIO 17/18. This is separate from `Serial`.
- Do not use GPIO 19/20 for anything if native USB is enabled.

## 3. GPIO safety

- 3.3 V logic only. 5 V on a GPIO damages the chip.
- The 5 V-tolerant pins on some ESP32 variants are **not** 5 V tolerant on the
  S3 in practice; treat all GPIO as 3.3 V.
- Avoid strapping pins 0, 3, 45, 46 for outputs.
- ADC2 pins do not work while Wi-Fi is active. Battery sense is on ADC1
  (GPIO 1).
- The firmware sets the pump relay LOW before anything else, then stops the
  motors. Keep the relay driver's default state safe even if the MCU is held in
  reset (use a pull-down on the relay input).

## 4. Wi-Fi dashboard

- Fill `WIFI_SSID`, `WIFI_PASSWORD`, `DASHBOARD_TOKEN` in `FeatureConfig.h`.
- The token is checked on every request; commands without it get HTTP 401.
- The server binds port 80. It is meant for a trusted local network.
- No HTTPS, no user accounts, no rate limiting beyond the 4-command queue.
- Emergency stop remains the physical switch. The web E-stop is a convenience.

Endpoints:

| Method | Path | Purpose |
|---|---|---|
| GET | `/` | Dashboard page (token required) |
| GET | `/api/status` | JSON status (token required) |
| POST | `/api/command?cmd=stop` | Queued command (token required) |

Allowed commands: `forward`, `backward`, `left`, `right`, `stop`, `estop`,
`pump_test`, `calibrate`, `diagnostics`. Commands other than stop/E-stop/
diagnostics are refused (HTTP 409) during a critical fault.

## 5. Watchdog

The firmware uses the ESP32 task watchdog with an 8 s timeout and panic
enabled. `watchdog::feed()` runs at the top of every loop. A hang resets the
chip; the pump relay returns to its safe state because the GPIO is
re-initialised LOW at boot. Verify the relay driver has a hardware pull-down as
well.

## 6. Power

- Feed 5 V into the board's 5 V pin from a regulator that can supply the
  board's peak current (Wi-Fi TX + servo + sensors).
- Do not power the SIM800L from the board's 3.3 V pin.
- Add bulk capacitance near the board if resets occur when the motors start.

## 7. Troubleshooting the build

| Symptom | Cause | Fix |
|---|---|---|
| `Servo.h: No such file` | Core 4.0.0 has no bundled Servo | Update the sketch; it uses LEDC. Do not install a servo library for S3 |
| `Sketch too big` | Small app partition | Use the default partition scheme |
| Upload fails | Wrong port or boot mode | Hold BOOT, tap RESET, retry at 115200 |
| Reset when motors start | Supply sag / noise | Bulk capacitor, separate logic supply |
| Dashboard 401 | Missing/wrong token | Open `/` and enter the configured `DASHBOARD_TOKEN` in the dashboard |

## 8. Voice/audio capability status

The repository does not identify a microphone, speaker, codec board or verified
ESP32-S3 audio pinout. `src/audio/AudioSubsystem` is a hardware-neutral,
host-tested foundation only; it is not initialized by the sketch and does not
capture or play audio. I2S pins, DMA settings, task priority, codec drivers,
wake-word processing and Opus support are therefore **not configured or
verified**. Do not wire a module based on guessed pins or advertise embedded
voice support. Identify the exact board and its codec/microphone/speaker
datasheets before implementing a board adapter and physical validation.
