# Phase 13 Asset Usage Matrix

Assets are preserved under the centralized root `assets/` folder. This matrix
maps each visual family to its intended product/documentation use and states
where an image must not be mistaken for operational evidence. The
[asset inventory](PHASE_13_ASSET_INVENTORY.md) contains exact dimensions,
formats, sizes, existing references and per-file recommendations for all 75
visual files.

| Visual component / family | Existing assets | Appropriate use | Guardrail |
|---|---|---|---|
| Product identity | `assets/logo.svg`, `assets/logo.png`, `assets/logo-vx.svg`, `assets/logo-vx.png`, `assets/logo-wordmark.svg`, `assets/logo-wordmark.png` | Brand wordmark and crest in README or product chrome | Preserve exact project name; do not recolor/replace originals without a design reason |
| App and browser icons | `assets/favicon.svg`, `assets/favicon.ico`, `assets/favicon-16.png`, `assets/favicon-32.png`, `assets/favicon-48.png`, `assets/icon-192.png`, `assets/icon-512.png`, `assets/apple-touch-icon.png` | Browser/PWA identity where the existing app supports those manifests | Do not claim a PWA feature from icon presence alone |
| Brand hero and social preview | `assets/banner.svg`, `assets/banner.png`, `assets/social-preview.svg`, `assets/social-preview.png` | README hero and repository/social preview | Artwork is illustrative; do not represent it as a live vehicle view |
| Vehicle illustrations | `assets/car-scene.svg`, `assets/car-scene.png`, `assets/intro-boot.svg`, `assets/intro-boot.png` | README overview, onboarding and architecture explanations | Concept art only; not a photograph or telemetry/camera status |
| AI/thermal concept artwork | `assets/ai-vision.svg`, `assets/ai-vision.png` | AI vision architecture/advisory illustration | Not a validated model output; the displayed fire label/score in the artwork is not measured accuracy |
| Suppression concept artwork | `assets/extinguish-fx.svg`, `assets/extinguish-fx.png` | Explain the design concept in documentation | Never imply water was discharged, a fire was detected or automatic extinguishing is implemented |
| Architecture and system diagrams | `assets/architecture.svg`, `assets/mission-map.svg`, `assets/mission-map.png`, `assets/features.svg`, `assets/telemetry.svg` | README/docs system architecture, process and telemetry explanation | Label conceptual or illustrative diagrams; telemetry illustration is not a live device source |
| Decorative separators | `assets/divider.svg`, `assets/divider-pulse.svg`, `assets/footer.svg`, `assets/typing.svg` | Optional static documentation decoration | Avoid continuous motion in the command dashboard; typing art is not a live “thinking” status |
| Combined board strip | `assets/hardware-row.svg`, `assets/badges.svg` | Documentation with explicit supported-board labels | The strip includes unrelated board families; it must not stand alone as a list of supported VYRON-X hardware |
| Board badges | `assets/badges/arduino.svg`, `assets/badges/esp32.svg`, `assets/badges/esp8266.svg`, `assets/badges/microbit.svg`, `assets/badges/raspberry-pi-pico.svg`, `assets/badges/raspberry-pi.svg`, `assets/badges/stm32.svg` | Board documentation only when each label corresponds to an actual supported target | ESP8266, micro:bit, Raspberry Pi/Pico and STM32 are not among the six supported targets; do not imply they compile or run this firmware |
| Wide board lockups | `assets/wide/arduino.svg`, `assets/wide/esp32.svg`, `assets/wide/esp8266.svg`, `assets/wide/microbit.svg`, `assets/wide/raspberry-pi-pico.svg`, `assets/wide/raspberry-pi.svg`, `assets/wide/stm32.svg` | Documentation board labels | Same support caveat; prefer exact board names in text (ESP32-S3, ESP32, GIGA R1 WiFi, Mega 2560, UNO R3, Nano Classic) |
| Board-section headers | `assets/headers/ai-vision.svg`, `assets/headers/arduino.svg`, `assets/headers/esp32.svg`, `assets/headers/esp8266.svg`, `assets/headers/features.svg`, `assets/headers/hardware.svg`, `assets/headers/how-it-works.svg`, `assets/headers/license.svg`, `assets/headers/microbit.svg`, `assets/headers/raspberry-pi-pico.svg`, `assets/headers/raspberry-pi.svg`, `assets/headers/roadmap.svg`, `assets/headers/safety.svg`, `assets/headers/setup.svg`, `assets/headers/stm32.svg`, `assets/headers/usage.svg`, `assets/headers/wiring.svg` | Matching documentation section art | Board-specific headers for unsupported platforms should not be used as evidence of capability |
| Static board illustration fallbacks | `assets/png/arduino.png`, `assets/png/esp32.png`, `assets/png/esp8266.png`, `assets/png/microbit.png`, `assets/png/raspberry-pi-pico.png`, `assets/png/raspberry-pi.png`, `assets/png/stm32.png` | Documentation fallback where animated SVG is unsuitable | Apply the same supported-board caveat; these are generic illustrations, not official vendor marks |

## Current direct use

- The README uses the VYRON-X fire-rescue banner, brand/architecture
  illustrations and board artwork with scope captions.
- The dashboard uses CSS/HTML structure and status tokens; the art that depicts
  a thermal fire score, mission progression, ready subsystems or successful
  suppression is intentionally not shown as live telemetry.
- No visual assets were deleted, replaced, recompressed or rewritten in Phase
  13. SVG source was checked for script, event-handler, `foreignObject` and
  external-href patterns; none were found.

