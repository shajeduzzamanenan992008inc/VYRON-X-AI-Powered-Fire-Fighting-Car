# VYRON-X v0.1.0-experimental — Public Software Prototype

Release date: 2026-12-22
Repository: https://github.com/shajeduzzamanenan992008inc/VYRON-X-AI-Powered-Fire-Fighting-Car
License: VYRON-X Public Attribution Non-Commercial License v1.1 (`LicenseRef-VYRON-X-PANC-1.1`)

> [!CAUTION]
> **Experimental software prototype — NOT a production, certified, or life-safety product.**
> This release is source code and documentation only. No physical hardware was tested, no live external service was verified, and no validated fire-detection AI model is included.
> Autonomous movement and automatic water discharge stay disabled.
> Never test on an uncontrolled fire. Never use water on live electrical equipment or flammable-liquid fires.

## What is in this release

- Universal Arduino firmware source for six compile targets: ESP32-S3, ESP32, Arduino GIGA R1 WiFi, Arduino Mega 2560, Arduino UNO R3, Arduino Nano Classic.
- ESP-IDF v5.5.1 voice/MCP application source (`firmware/esp-idf/`) that compiles for ESP32-S3; flashing and on-board audio are not verified.
- Python command platform (standard library only): typed command allowlist, deterministic safety gate, acknowledged serial bridge, SQLite archive with backup/restore, optional camera/AI/messaging/cloud adapters with mock-tested paths.
- Browser dashboard with telemetry, joystick, E-stop and command feedback.
- Visual asset pack under `assets/`.
- Final audit and validation reports (`FINAL_*.md`).

## Verified in this release

| Check | Result |
|---|---|
| Platform tests | 383 / 383 pass |
| Firmware host tests | 305 / 305 checks pass |
| ESP-IDF host tests | 312 / 312 checks pass |
| Arduino compile matrix | 6 / 6 boards compile |
| ESP-IDF app build (esp32s3) | Build passes, app image 607,872 bytes |
| Dashboard JS + HTTP smoke + browser smoke | Pass |
| Gitleaks worktree scan | Clean |
| Bandit / Semgrep | 0 findings |
| GitHub CI + CodeQL on `main` | Pass |

## Not verified — open blockers

- **Physical hardware acceptance: 0%.** No board, physical E-stop, motor, pump, servo, sensor, camera or modem was connected or tested.
- **Live external services: 0%.** Telegram, WhatsApp, Supabase, OpenAI/Gemini and SIM800L paths are mock-tested only.
- **AI validation: none.** No licensed model weights, labelled dataset or accuracy evaluation exists. AI output is advisory only.
- **HTTPS deployment:** the server defaults to HTTP; deploy behind TLS for any real use.
- **ESP-IDF app:** flashing, I2S audio and on-board behaviour are unverified.
- UNO and Nano targets have very little free static RAM.

## Scores

| Category | Score |
|---|---:|
| Software implementation and automated verification | 96 / 100 |
| Physical hardware acceptance | 0 / 100 |
| Live external-service acceptance | 0 / 100 |
| Overall production readiness | 24 / 100 |

**Decision: experimental prototype pre-release only. NOT PRODUCTION-READY.**

## Quick start

```bash
cd platform
python3 -m vyron.server --port 8080
```

```bash
cd platform
bash ./run_tests.sh
```

See `README.md`, `VYRON_X_Fire_Fighting_Car/docs/SAFETY.md`, `FINAL_RELEASE_READINESS_REPORT.md` and `FINAL_BLOCKER_REGISTER.md` for setup, safety rules and the full blocker list.

## License

Source-available, non-commercial: see `LICENSE` and `docs/THIRD_PARTY_NOTICES.md`. Commercial use, resale and AI/ML training on covered materials need prior written permission.
