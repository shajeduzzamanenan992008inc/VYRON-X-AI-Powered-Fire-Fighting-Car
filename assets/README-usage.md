# Maker boards - animated logo pack

Arduino, ESP32, ESP8266, Raspberry Pi, Raspberry Pi Pico, STM32 and micro:bit, each as an animated SVG.
Every file is self-contained (no JavaScript, no external fonts or images), so it animates in a GitHub README.

**Important:** these are original illustrations of generic boards, not the official brand logos.
Arduino, ESP32/Espressif, Raspberry Pi, STM32 and micro:bit are trademarks of their owners. To show an official logo,
get it from the owner's brand page, follow their guidelines, and wrap it with `tools/make_badge.py` (see below).

## 1. "Works with" row

```html
<p align="center">
  <img src="docs/boards/hardware-row.svg" alt="Arduino, ESP32, ESP8266, Raspberry Pi, Pico, STM32, micro:bit" width="100%">
</p>
```

## 2. One badge, one wide logo, one section header

```html
<img src="docs/boards/badges/esp32.svg" alt="ESP32" width="200">
<img src="docs/boards/wide/raspberry-pi.svg" alt="Raspberry Pi" width="560">
<img src="docs/boards/headers/arduino.svg" alt="Arduino" width="100%">
```

A side-by-side table of badges:

```html
<table align="center"><tr>
  <td><img src="docs/boards/badges/arduino.svg" width="180" alt="Arduino"></td>
  <td><img src="docs/boards/badges/esp32.svg" width="180" alt="ESP32"></td>
  <td><img src="docs/boards/badges/raspberry-pi.svg" width="180" alt="Raspberry Pi"></td>
</tr></table>
```

## 3. Files

| Folder | Content |
|---|---|
| `badges/` | 320 x 320 animated badges: arduino, esp32, esp8266, raspberry-pi, raspberry-pi-pico, stm32, microbit |
| `wide/` | 900 x 200 lockups (badge + name + tagline) |
| `headers/` | 1200 x 84 section headers |
| `hardware-row.svg` | all seven badges in one strip |
| `png/` | static 640 x 640 PNG fallbacks for places that do not animate SVG |
| `tools/` | generator (`hw.py`) and `make_badge.py` |

## 4. Wrap an official logo you are allowed to use

```
python tools/make_badge.py downloaded-logo.png "Arduino" --tagline "Microcontroller boards" --accent "#00D4D8" --accent2 "#FFB020" -o docs/boards/arduino-official.svg
```

The logo is embedded into the badge (a light tile keeps dark logos readable; `--tile dark` or `--tile none` change that).
Standard library only.

## 5. Add another board

Open `tools/hw.py`, copy one of the `art_*` functions, draw your board around the origin (about 240 x 160 units),
add an entry to `PLATFORMS` and run `python tools/build_assets.py out`.

## 6. Notes

- Use an `<img>` tag or Markdown `![alt](path.svg)`. Inline SVG pasted into a README is stripped by GitHub.
- On PyPI or other sites that do not know your repo, use absolute raw URLs (`https://raw.githubusercontent.com/<user>/<repo>/<branch>/...`).
