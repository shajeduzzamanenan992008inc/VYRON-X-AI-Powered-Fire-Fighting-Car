# Phase 14 Remaining Blockers

Date: 2026-12-21.

Each blocker states what is missing, why it blocks completion, and the exact
evidence needed to close it. None of these are hidden by a mock or a compile.

## Hardware and firmware acceptance

| Blocker | Current status | Evidence needed |
|---|---|---|
| No physical boards connected | `arduino-cli board list` found no boards. All physical acceptance is NOT VERIFIED (0%). | Run `docs/PHASE_12_HARDWARE_ACCEPTANCE_PLAN.md` on each board: E-stop under motion, motor timeout, stale telemetry, pump interlocks, nozzle limits, watchdog reset, power loss, autonomous refusal |
| ESP-IDF toolchain absent | `idf.py` not found; `IDF_PATH` unset; no `~/esp` installation; `C:/Espressif` not present. ESP-IDF app is NOT built and audio is NOT VERIFIED. | Install ESP-IDF 5.x, run the documented `idf.py set-target esp32s3; idf.py menuconfig; idf.py build` with real pins/certificate/token and record binary size and warnings |
| Physical audio path unknown | No board schematic pin map, codec or speaker/microphone hardware chosen; profile refuses `-1` pins. | Choose hardware, enter real pins, pass I2S tone + microphone level + DMA underrun tests |
| SIM800L audio gateway missing | Modem call state is tested, but there is no audio path between modem and speaker/microphone. Emergency calls remain disabled. | Build supervised gateway, pass DTMF/audio test calls, then review before enabling |
| Arduino UNO/Nano RAM margin | UNO leaves 366 bytes, Nano 354 bytes static RAM headroom. | Treat as compile-only support; verify stack on hardware or keep advanced features disabled |

## AI / vision

| Blocker | Current status | Evidence needed |
|---|---|---|
| No licensed fire/smoke model or inference backend | Pipeline reports NOT_CONFIGURED/BLOCKED; fixtures test logic only. | Add licensed weights with model card + SHA-256 and an inference backend |
| No licensed evaluation dataset | Evaluation tooling exists; no dataset. Detection accuracy NOT VERIFIED. | ≥50 held-out test samples with recorded license, split policy, environmental/lighting/background coverage; report precision, recall, F1, FPR, FNR |
| Live camera and model acceptance | Camera path tested with fixture JPEG only. | Real camera captures, live-camera acceptance and independent safety review before any non-advisory use |

## External services (live integration NOT VERIFIED)

| Service | Current status | Evidence needed |
|---|---|---|
| Telegram | Command routing, alerts, dedupe, status and photo queue tested with fakes only. | Staging bot: real messages, real `sendPhoto` delivery, rate-limit and outage recovery logs |
| WhatsApp | Webhook signature/allowlist/dedupe/queue logic tested with fixtures. | Meta staging number with signed webhook and delivery status evidence |
| Supabase | Archive/media sync and RLS SQL verified locally/static only. | Live project with RLS policies applied, object upload, restore and deletion evidence |
| OpenAI / Gemini | Provider orchestration tested with fakes; no live API calls. | Staging keys, recorded safe responses and failure/fallback evidence |
| Remote HTTPS deployment | TLS server option tested with self-signed cert; no reverse-proxy test. | TLS proxy deployment test with real certificate |

## Platform capabilities deliberately not implemented

| Item | Status | Reason |
|---|---|---|
| Dashboard user roles / per-action permissions | NOT IMPLEMENTED | Single-privilege dashboard session token; role separation needs design and audit storage |
| Authentication audit persistence | PARTIAL | Command events and archive exist; login failures/success are not persisted |
| Secret rotation automation | NOT IMPLEMENTED | Settings writes replace secrets; no dual-key overlap/rotation schedule |
| Wake word, Opus codec, voice streaming | NOT IMPLEMENTED | Requires compatible licensed components and network transport |
| Platform SMS command handling / DTMF command control | NOT IMPLEMENTED | Firmware has SMS/DTMF event handling; platform only maps DTMF digits to language menu. SMS/DTMF must not actuate without verified authorization |
| Autonomous motion / automatic discharge | NOT IMPLEMENTED | Must stay disabled until perception, feedback and physical acceptance pass |
| Light/LED actuator | NOT APPLICABLE | No firmware command or hardware output exists; not faked |
| Browser E2E inside CI | Depends on runner browser | Step added; if the runner has no Chromium-based browser the script prints `E2E_BROWSER_SKIPPED` and exits 0. Local Chrome run and VYRON-X CI run 50735586730 (`google-chrome`) both passed. |

## Security findings reviewed in Phase 14

- `gitleaks` 8.30.1 scanned 100 commits and found 1 generic-api-key finding in
  `platform/tests/test_hub.py` at commit `b87ae210`: the value
  `token = "<synthetic 24-char test value>"` in `test_real_token_is_used`. This is a
  synthetic unit-test fixture, not a live credential; the current file no
  longer contains that line (only a shorter test value). No rotation is
  required. Do not add real tokens to tests.
- CodeQL alert #3 (URL substring sanitization in a test transport) was already
  fixed on `main` in `d715b9c`; Phase 14 keeps the hostname-based check.
- Residual deployment risk: public exposure without TLS/reverse proxy;
  single-privilege token; no role separation. Follow
  `PHASE_12_SECURITY_AUDIT.md`.
