# Phase 12 Initial Audit

Date: 2026-12-21. Target branch: `main`.

## Verified repository baseline

| Item | Verified value |
|---|---|
| Remote | `shajeduzzamanenan992008inc/VYRON-X-AI-Powered-Fire-Fighting-Car` |
| Latest `main` before Phase 12 | `07deb363691ed4b3c4f3255a20f4f82a1cc1f9260fe5758b4040af19519ad6c9` |
| Pull requests | #6 merged, #7 merged, no open PRs at audit start |
| Actions Run #81 | ID `50715950874`, **success**, all 8 jobs passed at `07deb36` |
| Tracked files at baseline (`07deb36`) | 242 (later 246 on `d8c2018` after Phase 13) |
| Directory count after Phase 13 merge | 45 |
| Existing Phase 11 work | Present: WhatsApp queue-full retry/dedupe, malformed text guard, 2 MiB AI response cap, Phase 11 docs |
| Phase 12 state at start | Does not exist (no Phase 12 code or docs) |
| Phase 13 state at start | Uncommitted work on `phase13/visual-design`; completed, delivered as PR #8, merged at `d8c2018` |

Run #81 completed successfully after the Phase 11 audit, so the Phase 11 stale
"Run #81 in progress" note is reconciled in the Phase 11 documents with a dated
correction (history preserved).

## Sources inspected

- `platform/vyron/*.py` (all modules), `platform/tests/*.py`, `platform/web/*`.
- `VYRON_X_Fire_Fighting_Car/**` (Arduino sketch, boards, HAL, safety, MCP,
  audio foundation, GSM, telemetry, host tests, docs).
- `.github/workflows/ci.yml`, `.env.example`, `.gitignore`.
- `docs/PHASE_7..11_*.md`, `docs/PHASE_13_*.md`, `docs/THIRD_PARTY_NOTICES.md`.
- `assets/`, `VYRON-X-ASSET-MANIFEST.json`.
- `xiaozhi-esp32-main.zip` (reference only; not copied).

## Findings and resolution

| # | Source path | Severity | Evidence | Planned / actual resolution |
|---|---|---|---|---|
| 1 | `platform/vyron/server.py` (`poll()`) | High | `previous_alerts` was assigned inside `poll()` without `nonlocal`, raising `UnboundLocalError` every tick. The alert diff loop never ran, so Telegram/WhatsApp notifications and emergency-call triggers from server alerts were effectively dead. Reproduced as `background integration error: UnboundLocalError` in the E2E smoke test. | **Fixed** with `nonlocal previous_alerts`; E2E smoke test asserts no background error in server logs. |
| 2 | `platform/vyron/hub.py` | Medium | Client retries with the same `command_id` were executed again; MCP had replay protection but dashboard/voice/Telegram did not. | **Fixed**: bounded 512-entry, 300 s cache for successful commands keyed by source + id + type + args; duplicate returns the original ack and records `command.duplicate`. Rejected commands can still be retried with the same id. |
| 3 | `platform/vyron/server.py` | Medium | No login or authenticated request rate limits; unbounded in-memory session map; no TLS server option; default bind `0.0.0.0`. | **Fixed**: failed-login sliding-window limit (10 / 60 s / IP), authenticated POST limit (120 / 60 s / session), session cap 512 with eviction, `--tls-cert`/`--tls-key` plus FR env vars with TLS 1.2+ context, default bind `127.0.0.1`. Tests added, including HTTPS cookie Secure/HSTS test. |
| 4 | `platform/vyron/vision.py` (absent) | Medium | Only generic cloud image description existed at `/api/camera/analyze`; no separated detector framework, temporal validation, metrics or evaluation tooling. | **Implemented framework**: frame validation, RGB24/gray8 preprocessing, detector protocol, model-card/weights/license integrity inspection, temporal validator, bounded history, timing metrics, failure fallback, advisory-only events, evaluation metrics + CLI, `/api/vision/status`. Validated model remains **BLOCKED** (no weights/dataset). |
| 5 | `firmware/esp-idf/` (absent) | High | Only Arduino host audio foundation and isolated reference MCP C++ existed; no ESP-IDF app, no I2S driver implementation, no embedded MCP integration. | **Implemented** isolated ESP-IDF project with host-tested core (audio ring buffer, chunker, VAD, session, reconnect, SafetyGate mirror, MCP bridge with sessions/replay/rate limits), I2S/HTTPS MCP/serial-bridge adapters. Host tests pass; ESP-IDF build and physical audio are **NOT VERIFIED**. |
| 6 | `platform/vyron/archive.py` | Low-Medium | No retention/prune helper; SQL RLS policy not regression-tested. | **Fixed**: `ArchiveStore.prune(retention_days)` + tests; SQL policy test asserts RLS, revoke from anon/authenticated, service_role-only grant, private bucket. Live Supabase remains **NOT VERIFIED**. |
| 7 | Dashboard browser E2E | Medium | No browser test runner or window-based tests existed. | **Partial**: dependency-free Node HTTP E2E smoke test (`platform/tools/e2e_http_smoke.mjs`) runs the real server, login, telemetry, safety rejection, E-stop, audit, logout. Real browser rendering/input remains **NOT VERIFIED**. |
| 8 | `platform/vyron/telephony.py`, `emergency_calls.py` | Medium | Platform telephony has call state, authorization, PIN and cooldown, but no SMS command routing or DTMF command parsing (only a DTMF language-menu constant in `languages.py`). Firmware `GsmModule` handles AT/SMS/call notifications including `+DTMF:` detection. | **NOT IMPLEMENTED** for platform SMS/DTMF command execution; documented. Emergency spoken calls stay disabled. Tests added for state transition, PIN lock, unauthorized caller, cooldown and unconfirmed-fire refusal. |
| 9 | `platform/vyron/server.py` GET routes | Low | `/api/settings` was found in neither GET-only nor POST-only sets (both GET and POST are valid by design). Not changed in the allowlist refactor after regression check. | Verified by existing tests. |
| 10 | `docs/PHASE_11_*.md` | Low | Stale statements: PR #6 "not merged", Run #81 "in progress". | Dated correction appended to Phase 11 final report/matrix; old text preserved. |
| 11 | Firmware Arduino sources | None found | Firmware host suite 295 checks passed; six-board compile results recorded in the final report/CI. | No Arduino source defect identified in Phase 12 audit; board physical acceptance remains 0%. |
| 12 | `platform/web/*` | None found | HTML IDs referenced by `app.js` all exist (0 missing); Phase 13 visual work merged with CI success. | No dead control found at ID level; real browser interaction not executed. |

## Contradictory or unsafe paths checked

- Dashboard `/api/command`, voice text/transcribe, MCP `vehicle.submit_command`,
  Telegram and WhatsApp all reach `Hub.submit_payload`/`Hub.submit` and the
  deterministic `SafetyGate`. No transport writes to the device link directly.
- AI provider free-form replies cannot submit commands; a fake provider test
  confirms no actuator command is issued.
- Autonomous mode is refused by the platform gate, the embedded SafetyGate
  mirror and the firmware.
- Pump is blocked for unknown/non-A classes across MCP, Telegram, voice,
  WhatsApp and HTTP in tests.
