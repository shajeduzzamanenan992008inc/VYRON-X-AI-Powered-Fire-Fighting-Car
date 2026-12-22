# Phase 14 Integration Verification

Date: 2026-12-21. Target branch: `main` (Phase 14 branch
`phase14/completion`). Initial remote `main` SHA:
`d6ec663e2f10af737d6f0ed0d2075cc26df7306b0577cd869c7a04dc56bcbf11`.

All commands below were run from the repository root unless noted. Every
result is an observed local or GitHub result; physical hardware and live
services were not available.

## 1. Unified architecture trace

Command path implemented and tested:

```
Dashboard / HTTP API / MCP / Telegram / WhatsApp / Voice
  -> authentication / allowlist / signature / session checks
  -> Hub.submit_payload / submit (duplicate protection by source+command_id)
  -> SafetyGate (deterministic, platform)
  -> DeviceLink serial/console protocol
  -> ESP-IDF embedded gate (mirror) + serial bridge (optional)
  -> Arduino firmware gate and safety manager (final physical authority)
  -> driver layer
```

- AI provider text/image replies cannot submit commands; a fake-provider test
  confirms no actuator command is created.
- Telegram edited messages are now ignored so an edit cannot replay a command
  (`platform/vyron/telegram_bot.py`, updated test in `test_telegram.py`).
- Browser E2E verifies that while one actuation command is in flight, other
  actuation buttons are disabled and show `Sending…`, while E-stop stays
  enabled. Pump ON with unknown fire class is rejected by SafetyGate and the
  rejection appears in the command log.
- Vision analysis and human confirmation are advisory only: response and
  archive records always carry `authority=advisory_only` and
  `actuator_action=none`; the test asserts no command events were created.

## 2. Exact test commands and results

| Check | Command | Result |
|---|---|---|
| Python platform unit/API tests | `cd platform && python -m unittest discover -s tests -t .` | **330 tests, OK** (was 307 before Phase 14) |
| Arduino firmware host tests | `bash VYRON_X_Fire_Fighting_Car/tests/host/run_tests.sh` | **295 checks, 0 failures** |
| ESP-IDF core host tests | `bash firmware/esp-idf/host_tests/run_tests.sh` | **312 checks, 0 failures** |
| Dashboard JS syntax | `node --check platform/web/app.js` | passed |
| Python compile check | `python -m py_compile` on changed modules/tools | passed |
| Dashboard HTTP E2E | `cd platform && node tools/e2e_http_smoke.mjs` | `E2E_HTTP_SMOKE_OK` |
| Dashboard browser E2E | `cd platform && node tools/e2e_browser_smoke.mjs` | `E2E_BROWSER_OK` (see details below) |
| Whitespace check | `git diff --check` | clean |
| Secrets scan | gitleaks 8.30.1 history scan | 1 finding, reviewed as synthetic test fixture (see below) |
| Arduino CLI compile | local `arduino-cli` 1.6.1, six FQBNs | see final report compile table |

New Phase 14 test files: `platform/tests/test_phase14_dashboard.py` (11
tests), `platform/tests/test_phase14_resilience.py` (12 tests). No existing
test was deleted or skipped; one Telegram test assertion was
strengthened/updated to require that edited messages are ignored.

## 3. Browser E2E details (real Chrome, no npm dependency)

Tool: `platform/tools/e2e_browser_smoke.mjs`. It starts the real dashboard
server in simulation mode, launches installed Chrome headless, connects over
the DevTools Protocol with Node's built-in `WebSocket`, and fails on any
unexpected page error.

Observed output summary:

- Browser: `chrome.exe`; **28** enabled visible buttons checked with
  `DOMDebugger.getEventListeners`; **0 dead buttons**.
- Brand logo loaded (`naturalWidth > 0`) after the `/assets/` route fix;
  title contains `VYRON-X`; ≥8 dashboard cards.
- Real login form: token input focused, `#connectBtn` clicked, SSE reached
  `online`, vehicle state rendered `IDLE`; link chip shows
  `simulated · telemetry fresh` (honest simulation label).
- Flame/gas tiles show `clear`; alert banner hidden initially.
- Comms tiles after real API calls: Telegram `not configured`; Telegram worker
  `not running`; WhatsApp `not configured`; SIM800L `not configured`; cloud
  `local only · cloud not configured`.
- Pump ON click produced visible `REJECTED` log line from SafetyGate.
- Pending command: all `[data-actuation]` buttons became disabled, clicked
  button showed `Sending…` and `aria-busy=true`, E-stop stayed enabled, then
  buttons re-enabled after acknowledgement.
- E-stop click: state tile showed `E-STOP`, alert banner text contained
  `Emergency stop latched`, banner has `role="alert"` and
  `aria-live="assertive"`, command log contained `safety.estop → ACCEPTED`.
- Keyboard: Tab from token input moved focus to `connectBtn`.
- Layout measurements (no horizontal overflow; joystick inside viewport;
  STOP/E-STOP height ≥ 44 px):
  - desktop 1366×900: scrollWidth 1351, joystick 220×220 at x=296..516,
    STOP 225×44, E-STOP 225×44.
  - tablet 820×1180: scrollWidth 820, joystick x=136..356, STOP 130×44,
    E-STOP 130×65.
  - mobile 390×844: scrollWidth 390, joystick x=85..305, STOP 158×44,
    E-STOP 326×44.
- Reduced motion emulated (`prefers-reduced-motion: reduce`): computed
  animation and transition duration `1e-05s` for `.card`, `.btn`, `.chip`.
- Page errors: 0 uncaught exceptions; only expected network log was the
  pre-login `/api/session` 401 probe; a stray pre-auth `/api/ai/status` request
  was removed by an authentication guard. Server log had no
  `background integration error`.

Not verified by browser test: real camera video, microphone permission flows,
Telegram/WhatsApp live delivery, screen-reader output, automated contrast
measurement, physical vehicle.

## 4. Vision human confirmation workflow

API additions:

- `GET /api/vision/history?limit=1..200` (authenticated): advisory events and
  operator confirmations, always `authority=advisory_only`.
- `POST /api/vision/confirm` (authenticated + CSRF): decisions
  `fire_observed`, `smoke_observed`, `false_alarm`, `needs_inspection`;
  requires an accepted flame/smoke advisory event; label mismatch returns 409;
  invalid decision 400; records `vision.human_confirmation` in the archive with
  `advisory_only` and `actuator_action=none`.
- `POST /api/camera/analyze` now also runs the vision pipeline on the current
  JPEG (dimensions parsed from SOF marker) and returns `fire_detection.event`.

Tests use a fixture detector and fixture JPEG; this validates the workflow
logic, not real fire detection accuracy. Validated detection remains BLOCKED.

## 5. Communications, telephony and archive restore

- Telegram: `/api/telegram/status` (authenticated) exposes configured,
  polling_running, authorised_chats, notifier counters/queue and error.
  `TelegramNotifier` deduplicates identical alerts within 5 s (injectable
  clock), counts sent/failed/dropped/deduplicated, and queues bounded JPEG/PNG
  evidence via `notify_photo`; multipart `sendPhoto` request builder tested
  with a patched transport. `POST /api/telegram/photo` (authenticated + CSRF)
  queues the current camera frame, returns 202 with advisory-only flags,
  records `telegram.evidence_queued`, validates caption ≤ 1024 chars, and
  returns 503 when camera or Telegram is unavailable.
- WhatsApp: `/api/whatsapp/status` now includes received, sent, failed,
  deduplicated and ignored_unauthorised counters; worker increments
  sent/failed per destination. Existing signature, allowlist and queue-full
  retry-safe dedupe tests still pass.
- Telephony DTMF: `TelephonyManager.handle_dtmf` maps digits 1–9/0 to the
  existing language menu only after caller PIN verification (for incoming
  calls); `*`/`#` are ignored and logged; never maps to motion or pump.
  Backend polling optionally drains `pop_dtmf()` when a backend provides it.
- Archive backup/restore:
  - Backup: dashboard Export JSON (`/api/archive/export`) or
    `ArchiveStore.export_json()`.
  - Validate only: `python platform/tools/restore_archive.py --archive <db> --input <backup.json> --dry-run`.
  - Restore: same without `--dry-run`. Idempotent by `record_id`; invalid
    records are reported (exit 2); imported records are marked unsynced so
    cloud sync can upload them; schema_version must be 1; ≤200000 records;
    200 MB file cap.
  - Live Supabase backup/restore NOT VERIFIED.

## 6. Security scan and dependency review

- gitleaks version 8.30.1. Command:
  `gitleaks detect --source . --no-banner --report-format json --report-path <temp>`.
  Result: 100 commits scanned, ~3.78 MB, 1 finding: rule `generic-api-key`,
  file `platform/tests/test_hub.py`, line 238 in commit `b87ae210`, value
  `token = "<synthetic 24-char test value>"` inside `test_real_token_is_used`.
  This is a synthetic unit-test fixture, not a live credential; the current
  file no longer contains that line. No credential rotation is required.
  The temporary report file was deleted and was not committed.
- CodeQL alert #3 (URL substring check in `test_cloud_ai.py`) was fixed on
  `main` at `d715b9c`; Phase 14 keeps the hostname-based assertion.
- Asset serving: only `/assets/<safe-name>.(png|jpg|jpeg|webp|gif|svg|ico)` and
  `/favicon.ico` are served, path confinement to root `assets/` is checked,
  traversal and other extensions return 404, POST returns 405. Five tests
  cover this.
- Static POST to `/assets/...` and `/favicon.ico` rejected with 405.
- No third-party Python or Node runtime dependencies exist in `platform/`
  (standard library and Node built-ins only); no npm/pip manifests to audit.
  Arduino dependencies are existing `Servo` 1.3.0 and the three installed
  board cores.
- `.env` remains git-ignored; `.env.example` contains placeholders only;
  browser/firmware secret-boundary tests still pass in the 330-test suite.

## 7. ESP-IDF changes (host-tested core; build NOT VERIFIED)

- `TelemetrySnapshot` gained flame/gas/motor/speed/mode/servo/distance fields
  (appended with defaults); `serial_bridge_sink.cc` now parses the firmware
  telemetry tokens `flame=`, `gas=`, `motor=`, `speed=`, `mode=`, `servo=`,
  `dist=`, `distv=`, `temp=` instead of the previous no-op flame block.
- `https_mcp_server.cc`: JSON string escaping for ids, error messages and
  session tokens; removed duplicate manual JSON construction for
  `notifications/initialized`; added `<cstdio>`.
- `main.cc`: periodic heap minimum/free and voice-task stack high-water log
  every 30 s (`esp_get_free_heap_size`, `esp_get_minimum_free_heap_size`,
  `uxTaskGetStackHighWaterMark`).
- Component CMake dependencies extended (`esp_timer`, `mbedtls` for `vyron_esp`;
  `esp_system`, `esp_timer` for `main`).
- Host tests: 312 checks pass. **ESP-IDF build not executed**: no `idf.py`,
  `IDF_PATH` unset, no ESP-IDF installation found. These C/C++ adapter changes
  are therefore NOT compile-verified outside the host core.
