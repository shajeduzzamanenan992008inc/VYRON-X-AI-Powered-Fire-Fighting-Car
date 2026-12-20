# Troubleshooting

## Build errors

| Message | Cause | Fix |
|---|---|---|
| `this ESP32 variant has no adapter` | C3/S2/C6/H2 selected | select an ESP32 or ESP32-S3 board |
| `only the Arduino GIGA R1 WiFi is supported` | Nano 33, Portenta or another mbed board | use the GIGA or add an adapter |
| `a 328P board was detected but the variant is unknown` | Pro Mini or clone | select UNO/Nano in the IDE, or force `VYRON_TARGET_BOARD` |
| `VYRON_TARGET_BOARD ... does not match` | forced id disagrees with the compiler | remove the override or use the right id |
| `region 'iram0_0_seg' overflowed` / app partition too small | ESP32-S3 flash 78 % full | use the default 1.31 MB app partition |
| `WebServer.h: No such file` on GIGA | the mbed GIGA core has no bundled WebServer | the dashboard is disabled on GIGA by design |
| `SoftwareSerial` link error | include placed inside a namespace | keep library includes at file scope |
| `PWM_BITS was not declared` | used unqualified in the HAL | use `board::PWM_BITS` |
| `HardwareSerial::HardwareSerial(int)` on GIGA | mbed exposes `Serial1`, not a numbered constructor | the HAL selects `Serial1` on mbed |
| UNO/Nano `data section exceeds available space` | FULL profile forced onto a 328P | do not set `VYRON_PROFILE_FULL` on UNO/Nano |

The ESP32 link step can take several minutes. Use a persistent `--build-path`
and retry; the object cache is reused.

## Run-time symptoms

| Symptom | Check |
|---|---|
| `FAULT 0x1` at boot | E-stop is pressed or wired open; release it and send `r` |
| `FAULT 0x2` | pin map self-test failed; read the `Pin map rejected:` line |
| `FAULT 0x8` on a GSM build | modem not answering; check supply, TX/RX swap, baud 9600 |
| `Dashboard not started: PLACEHOLDER_CONFIG` | set SSID, password and token |
| `Fire SMS skipped` | `EMERGENCY_PHONE` is still a placeholder |
| `Pump test refused: water tank is low` | float switch closed to GND |
| `Pump test refused: cooldown still active` | wait 2 s after the last run |
| `Move refused` | system is in `FAULT`, `EMERGENCY_STOP`, `BOOT` or self-test |
| Car stops every 1.2 s | that is the manual command timeout; repeat the key |
| Servo does not move on GIGA | the mbed PWM path is not verified; measure the signal |
| Wi-Fi works but no dashboard on GIGA | the dashboard is not compiled for GIGA |

## Sensors read active with no flame

The prototype sensors are active LOW. A reading of `1` with no flame means the
polarity or the wiring is wrong. `c` prints the raw logic state. Fix the
hardware; the firmware does not guess polarity.

## GSM does not register

- SIM800L needs 4.0–4.2 V and bursts above 2 A. Use a dedicated supply.
- TX of the board goes to RX of the modem, and the reverse. Check the labels.
- A 5 V modem TX must be divided before an ESP32 RX pin.
- `AT+CSQ` must return a number before `+CREG` can report registration.

## Dashboard answers 401

The token in the URL must match `DASHBOARD_TOKEN` exactly. The token is required
on every request.

## Nothing on the serial console

- Baud rate 115200.
- On UNO/Nano, USB serial is `Serial`; the GSM port is not present in COMPACT.
- On GIGA, `Serial` is the USB programming port; `Serial1` is the modem.

## Still stuck

Read the boot output. It prints the board name, MCU, profile and the full
capability table. That line list is the ground truth for what this build can do.
