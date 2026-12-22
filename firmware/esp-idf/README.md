# VYRON-X ESP-IDF Voice and Embedded MCP Application

This directory is a separate **ESP-IDF** application target for an ESP32-S3
voice/MCP board. It is isolated from the Arduino sketch in
`VYRON_X_Fire_Fighting_Car/`; Arduino compilation never includes these files.

## What is implemented

- `components/vyron_core` — hardware-independent C++ logic with host tests:
  - Audio format validation, PCM ring buffer, frame chunker, energy VAD,
    voice-session state machine, reconnect back-off, board audio profile.
  - Deterministic SafetyGate mirror of `platform/vyron/safety.py`.
  - MCP 2024-11-05 bridge core: authenticated session open/close, session TTL,
    tool registry (`vehicle.get_status`, `vehicle.get_health`,
    `sensors.get_all`, `vehicle.submit_command`), typed argument validation,
    replay protection, per-session rate limits, SafetyGate enforcement and
    acknowledgements that match the Python acknowledgement shape.
- `components/vyron_esp` — ESP-IDF adapters:
  - I2S standard-mode microphone/speaker driver (pins from Kconfig only).
  - UART bridge to the Arduino firmware serial protocol (`!<id> ...` /
    `VX_ACK <id>`), with telemetry freshness tracking.
  - HTTPS MCP endpoint (`POST /mcp`) using `esp_https_server` with TLS 1.2+.
- `main` — ESP-IDF application entry point and Kconfig options.
- `mcp_contract.json` — shared protocol/tool/limit contract checked by
  `platform/tests/test_phase12_mcp_parity.py` against the Python MCP server.

## What is NOT verified

- The ESP-IDF project was **not** built in the Phase 12 workspace (ESP-IDF was
  not installed there). Status 2026-12-22: the application builds with ESP-IDF
  v5.5.1 for esp32s3 (`idf.py build` exit 0, app image 607,872 bytes), but
  flashing and on-board behavior remain unverified. CI runs only the host-side
  core tests below.
- Physical I2S capture/playback, DMA timing, board pin assignments, codec
  configuration, wake word, audio encode/decode and voice streaming to a
  speech/AI backend are **NOT VERIFIED** and are not claimed to work.
- Wake-word and Opus codec interfaces are not implemented yet. The voice task
  only performs capture, ring buffering and VAD; no audio leaves the board.

## Host tests (run in CI)

```bash
bash firmware/esp-idf/host_tests/run_tests.sh
```

Expected output: `312 checks, 0 failure(s)`.

## ESP-IDF build procedure (verified with ESP-IDF v5.5.1; not run in Phase 12)

```bash
# Install ESP-IDF 5.x and export its environment first.
cd firmware/esp-idf
idf.py set-target esp32s3
idf.py menuconfig   # set pins, codec name, Wi-Fi, device token, TLS cert/key
idf.py build
idf.py flash monitor
```

No pin numbers, codec model or board wiring are invented here. Pins must come
from the selected board schematic; the application refuses to start audio or
the serial bridge while required pins are `-1`.

## Wiring and hardware selection

See `docs/PHASE_12_EMBEDDED_VOICE_MCP.md` for the hardware selection criteria,
signal directions and acceptance steps.
