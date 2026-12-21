# Maker boards - animated logo pack

Arduino, ESP32, ESP8266, Raspberry Pi, Raspberry Pi Pico, STM32 and micro:bit, each as an animated SVG.
Every file is self-contained (no JavaScript, no external fonts or images), so it animates in a GitHub README.

**Important:** these are original illustrations of generic boards, not the official brand logos.
Arduino, ESP32/Espressif, Raspberry Pi, STM32 and micro:bit are trademarks of their owners. To show an official logo,
get it from the owner's brand page and follow their guidelines.

## 1. "Works with" row

```html
<p align="center">
  <img src="assets/hardware-row.svg" alt="Generic Arduino, ESP32, ESP8266, Raspberry Pi, Pico, STM32 and micro:bit illustrations" width="100%">
</p>
```

This is generic board artwork, not a compatibility list. Only boards verified in the firmware matrix are supported.

## 2. One badge, one wide logo, one section header

```html
<img src="assets/badges/esp32.svg" alt="Generic ESP32 board illustration" width="200">
<img src="assets/wide/raspberry-pi.svg" alt="Generic Raspberry Pi illustration" width="560">
<img src="assets/headers/arduino.svg" alt="Generic Arduino board illustration" width="100%">
```

A side-by-side table of badges:

```html
<table align="center"><tr>
  <td><img src="assets/badges/arduino.svg" width="180" alt="Generic Arduino board illustration"></td>
  <td><img src="assets/badges/esp32.svg" width="180" alt="Generic ESP32 board illustration"></td>
  <td><img src="assets/badges/raspberry-pi.svg" width="180" alt="Generic Raspberry Pi illustration"></td>
</tr></table>
```

## 3. Files

| Folder | Content |
|---|---|
| `assets/badges/` | Animated generic board illustrations |
| `assets/wide/` | Wide board-art lockups |
| `assets/headers/` | Section headers and board artwork |
| `assets/hardware-row.svg` | All seven generic board illustrations in one strip |
| `assets/png/` | Static PNG fallbacks for the board illustrations |

## 4. Wrap an official logo you are allowed to use

Only use official logos when their owner permits it and their brand guidelines are followed. Save permitted additions under `assets/`; generic illustrations are not official brand logos or evidence of VYRON-X support.

## 5. Notes

- Use an `<img>` tag or Markdown `![alt](path.svg)`. Inline SVG pasted into a README is stripped by GitHub.
- On PyPI or other sites that do not know your repo, use absolute raw URLs (`https://raw.githubusercontent.com/<user>/<repo>/<branch>/...`).
