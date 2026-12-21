# Feature Matrix

The table mirrors `src/boards/CapabilityRegistry.cpp`. The firmware prints the
same values at boot, so this document can be checked against a running board.

Legend: **I** implemented, **O** optional hardware, **L** limited by resources,
**U** unsupported, **N** not verified.

| Feature | ESP32-S3 | ESP32 | GIGA R1 | Mega 2560 | UNO R3 | Nano |
|---|---|---|---|---|---|---|
| Flame sensing | I | I | I | I | I | I |
| Gas sensing | I | I | I | I | I | I |
| Motor drive | I | I | I | I | I | I |
| Drive PWM | I | I | I | I | L | L |
| Nozzle servo | I | I | N | I | I | I |
| Water pump + limit | I | I | I | I | I | I |
| GSM SMS alerts | O | O | O | O | L | L |
| Emergency call | O | O | O | O | L | L |
| Wi-Fi | I | I | N | U | U | U |
| Wi-Fi dashboard | I | I | U | U | U | U |
| Bluetooth | N | N | N | U | U | U |
| OTA update | U | U | U | U | U | U |
| Ultrasonic obstacle | O | O | O | O | L | L |
| Tank level | O | O | O | O | L | L |
| Battery monitor | O | O | O | O | O | O |
| Temperature sense | U | U | U | U | U | U |
| Hardware watchdog | I | I | U | I | I | I |
| Event log | I | I | I | I | I | I |
| Serial telemetry | I | I | I | I | L | L |
| Camera / vision | Optional RTSP/HTTP preview + FFmpeg recording in Python dashboard; physical camera input not verified | Optional RTSP/HTTP preview + FFmpeg recording in Python dashboard; physical camera input not verified | Optional network camera only | Optional network camera only | Optional network camera only | Optional network camera only |
| GPS | U | U | U | U | U | U |
| Thermal imaging | U | U | U | U | U | U |
| Display | U | U | U | U | U | U |

## Why some entries are not "implemented"

- **Bluetooth**: the radio exists on ESP32, ESP32-S3 and GIGA, but this firmware
  contains no Bluetooth service. The label is "not verified" for the radio and
  the feature is not advertised as usable. No Bluetooth code is compiled.
- **OTA**: no update server, signature check or rollback exists. Not built.
- **GIGA Wi-Fi**: the radio is on the board, but this build compiles no
  networking code and the mbed core has no bundled `WebServer`. Wi-Fi is
  reported as not verified and the dashboard as unsupported.
- **GIGA drive PWM**: the HAL cannot set a PWM frequency on the mbed core, so
  the motor driver falls back to full speed.
- **GIGA watchdog**: no mbed watchdog binding in this firmware yet.
- **UNO/Nano GSM**: the COMPACT profile removes the modem driver, the buffers
  and the SMS text. The safety chain stays; alerts stay local.
- **Camera, GPS, thermal, display**: no hardware driver, no protocol and no
  pin map in this repository. They are listed so nobody assumes they exist.
- **Temperature**: the ADC path exists behind `VYRON_HAS_ANALOG_TEMP`, but no
  adapter enables it and no sensor was tested.

## Feature flags

`VYRON_HAS_*` macros in the board adapter are the single source of truth. The
registry is built from them and from the profile, so a feature that is not
compiled can never be reported as operational. Tests check that the Mega build
reports Wi-Fi as unsupported and GSM as optional hardware.


**AI vision note:** The optional camera gateway previews and records source video only. There is no validated fire-classification model in this repository, and camera frames are not connected to pump/motor safety logic.


**Dashboard voice:** An optional HTTPS dashboard microphone flow records user speech, uses OpenAI speech-to-text (automatic language detection), then routes recognized text through the normal authenticated command/SafetyGate path. Browser SpeechSynthesis can read replies aloud. This does not connect microphone/speaker audio to the SIM800L phone call path.

## Software completion matrix

Statuses used: **IMPLEMENTED**, **INTEGRATED**, **AUTOMATED_TESTED**, **HARDWARE_VERIFIED**, **PARTIALLY_IMPLEMENTED**, **BLOCKED**, **NOT_IMPLEMENTED**. A mocked or host test is never counted as hardware verification.

| Area | Status | Evidence and limits |
|---|---|---|
| Firmware drive, speed limit and command timeout | INTEGRATED, AUTOMATED_TESTED | `DRIVE` bridge commands, `SPEED_SET` clamp (10..100), `MANUAL_HOLD_MS` expiry, historical firmware host tests. Hardware not verified; host suite not rerun in Phase 3 |
| Acknowledged hardware protocol and duplicate handling | INTEGRATED, PARTIALLY_IMPLEMENTED | Correlated `VX_ACK <id> OK\|ERR <detail>`; firmware recognizes four recent safe IDs and rejects conflicting reuse; client tests cover bounded same-ID retry. Firmware compilation not rerun in Phase 3 |
| Platform telemetry freshness gate | INTEGRATED, AUTOMATED_TESTED | Disconnect/stale telemetry blocks actuation and reset; STOP/E-stop/pump-off remain allowed; safety and HTTP/platform tests |
| Assisted navigation fail-safe | INTEGRATED, AUTOMATED_TESTED | `Navigator::decide` returns STOP without valid distance data; main loop enters OBSTACLE_DETECTED; historical host tests. Hardware not verified |
| AUTONOMOUS drive mode | BLOCKED, NOT_IMPLEMENTED | Refused by platform `SafetyGate` and firmware with `NOT_IMPLEMENTED` / `AUTONOMOUS_NOT_IMPLEMENTED` |
| Nozzle angle control | INTEGRATED, AUTOMATED_TESTED | `NOZZLE_SET` bounded 50..110; `NozzleServo::setAngle` holds commanded angle; host + console tests. Hardware not verified |
| Fire detection and suppression safety | IMPLEMENTED, AUTOMATED_TESTED | Flame debounce/confirmation/stuck detection, gas alarm, pump runtime/cooldown/tank limits; automatic water discharge intentionally blocked without fire-class validation |
| Platform MCP adapter | INTEGRATED, AUTOMATED_TESTED | MCP 2024-11-05 `initialize`, `tools/list` and `tools/call` expose up to nine real services, including telemetry-derived health/sensor reads; optional voice/camera tools are filtered by service availability. Authenticated legacy SSE transport and structured response delivery verified with the official Python SDK; strict schemas, replay/rate controls and Hub/SafetyGate authority. Separate XiaoZhi-derived firmware source under `src/mcp` is excluded from Arduino builds and has no ESP-IDF project, transport, or hardware integration |
| AI text, telemetry context, multilingual intent | INTEGRATED, AUTOMATED_TESTED | OpenAI/Gemini provider, Gemini-first automatic text/vision fallback, Bengali/English keywords, language detection, safety-gated commands; fallback and failures tested with fake transports, live provider calls not verified |
| Browser speech-to-text, camera vision advisory | INTEGRATED, AUTOMATED_TESTED | One-shot browser recording with OpenAI STT and advisory-only image analysis; live API keys and camera hardware not verified. No embedded microphone, streaming voice session, wake word, speech-provider failover, or broad language coverage is established |
| Camera preview/recording and recordings lifecycle | IMPLEMENTED, AUTOMATED_TESTED | FFmpeg gateway, authenticated frame/media, delete via media sync; no physical camera verification |
| Archive, export, delete and Supabase sync | IMPLEMENTED, AUTOMATED_TESTED | SQLite WAL archive, search/export/confirmed delete, optional private key validation and upload worker; live Supabase not verified |
| Telegram and WhatsApp | IMPLEMENTED, AUTOMATED_TESTED | Allowlisted chat/sender commands through Hub/SafetyGate, HMAC webhook check, alert workers; no live credentials verified |
| SIM800L control and telephony | PARTIALLY_IMPLEMENTED, AUTOMATED_TESTED | SMS, incoming-call control, CLIP/DTMF/signal/registration state machine and caller auth; outgoing and automatic emergency calls are disabled because no physical audio gateway is validated |
| Secrets and settings | IMPLEMENTED, AUTOMATED_TESTED | `.env` only, placeholders rejected, masked status, atomic owner-only writes, validation and `.gitignore`; remote HTTPS deployment not verified |
| Dashboard session security | IMPLEMENTED, AUTOMATED_TESTED | One-time token bootstrap; 30-minute HttpOnly/SameSite cookie, CSRF/origin checks, 15-second one-use SSE tickets, method/content-type/body bounds and security headers; TLS deployment not verified |
| Embedded ESP32 dashboard authentication | PARTIALLY_IMPLEMENTED | Token sent in `X-VYRON-Token`, not URL or browser storage; firmware dashboard has no TLS/session expiry and is restricted to a trusted isolated WLAN |
| Dashboard controls | INTEGRATED, AUTOMATED_TESTED | Controls use authenticated API endpoints and show acknowledgement/status; telemetry freshness is visible; no fresh browser visual check in Phase 4 |
| Physical board support (all six targets) | PARTIALLY_IMPLEMENTED | Capability registry and historical six-target build figures exist. ESP32-S3/ESP32/GIGA/Mega/UNO/Nano builds were not rerun in Phase 4; no physical board has been verified |
| Embedded audio foundation | PARTIALLY_IMPLEMENTED, AUTOMATED_TESTED | Host-tested fixed-capacity PCM ring buffer, format/downmix validation, energy VAD and fail-closed voice-session state. No board driver, I2S/DMA configuration, codec, wake-word model, Opus path, pinout, or physical audio capture/playback |

## Phase 4 weighted completion score

This is a conservative software/integration score, not a safety certification.
Partial credit reflects source implementation and automated tests only;
historical builds are not treated as fresh builds, mocks are not hardware
verification, and no live service or physical hardware was available. The
previous score was 58; the Phase 4 follow-up adds one AI point for tested
automatic text/vision provider failover and explicit failure reporting.

| Category | Weight | Earned | Basis and remaining blockers |
|---|---:|---:|---|
| Firmware and board support | 20 | 11 | Six recorded build results and board adapters; no Phase 4 compiler or physical board verification |
| Safety, navigation and suppression | 20 | 11 | Deterministic gates, stale-link refusal and fail-safe navigation; autonomous drive and automatic water discharge remain disabled |
| AI, camera and voice | 15 | 9 | Gemini-first automatic text/vision fallback, malformed-response handling and explicit failures are covered by fake-transport tests; live APIs, camera input and fire-class validation are unverified |
| SIM800L | 10 | 3 | AT control/state integration exists; no validated in-call audio path, emergency calling remains disabled |
| Dashboard and remote control | 10 | 8 | Session-secured API, control feedback and fresh telemetry handling; remote HTTPS deployment and visual browser verification remain |
| Cloud and database | 10 | 6 | Local archive and optional private Supabase sync/media worker; live credentials, cloud permissions and end-to-end recovery not verified |
| Telegram and WhatsApp | 5 | 3 | Allowlist/HMAC command and alert integrations are tested without live credentials |
| Security and provisioning | 5 | 4 | Cookie sessions, CSRF, bounded one-use SSE tickets, masked settings and protected writes; production TLS configuration remains external |
| Tests and documentation | 5 | 4 | 215 platform tests pass and status docs updated; firmware host/build tests could not run in this environment |
| **Total** | **100** | **59** | **Partial implementation; hardware and live integration evidence still required** |

Phase 4 verification: all 215 platform tests passed; the dashboard JavaScript
syntax check and `git diff --check` passed. Firmware host tests and six-board
builds could not run because this environment lacks C/C++ compilers,
`arduino-cli`, PlatformIO and board cores. No live-service or hardware-verified
claim is made.

## Phase 8 verification update

The conservative feature score remains **59/100**. Phase 8 added protocol
interoperability and host-only audio groundwork; these harden existing platform
features but do not establish new physical board, microphone, codec, wake-word,
or offline speech capabilities and therefore do not earn feature-score points.
CI run #63 was blocked by GitHub billing admission before a runner started; it
is reported separately and is not included in the feature score.

In the Phase 8 integration environment, all 241 platform tests and 284 firmware
host checks passed. The official MCP Python SDK completed an authenticated
2024-11-05 initialize/list/call round trip. ESP32-S3 and the other board builds
were not rerun; no physical hardware or live speech/AI credentials were
verified. The specific hardware limits and GitHub CI evidence are recorded in
`docs/PHASE_8_FINAL_ENGINEERING_REPORT.md` and the Phase 8 audit reports.

## Phase 9 verification update

The evidence-based score remains **59/100**. Phase 9 corrected AVR
compatibility and reduced compact-profile memory use, fixed the SIM800L ring
timeout when the timer begins at `millis() == 0`, and added focused regression
coverage. These are reliability/buildability improvements to existing
capabilities, not newly verified hardware features.

All six board targets freshly compiled; exact sizes and tool versions are in
[`BUILD_REPORT.md`](BUILD_REPORT.md). The firmware host suite passed **295
checks**, the platform suite passed **241 tests**, and the dashboard JavaScript
syntax check passed. The new host coverage confirms the time-zero ring timeout
and preserves all 13 diagnostic rows. No physical board or connected
peripheral was available. UNO and Nano retain just 366 B and 354 B of static
RAM, with no runtime stack verification.

The complete Phase 9 task evidence matrix, unverified integrations, CI
admission status and dependency-aware remaining-work plan are in
[`../../docs/PHASE_9_ENGINEERING_REPORT.md`](../../docs/PHASE_9_ENGINEERING_REPORT.md).

## Phase 10 verification update

The Phase 10 evidence-based score remains **59/100**. Fresh host and platform
tests preserve the Phase 9 behavior, and all six board targets compile after
the MCP source isolation change. XiaoZhi-derived C++ MCP sources are
isolated from Arduino builds and are not an operational ESP-IDF integration;
the Python MCP adapter remains the tested platform implementation.
Autonomous motion, automatic pump discharge and emergency voice calling remain
disabled or refused. No physical hardware or live service verification is
claimed. The six-target Phase 10 build results and exact remaining work are in
[`../../docs/PHASE_10_FINAL_ENGINEERING_REPORT.md`](../../docs/PHASE_10_FINAL_ENGINEERING_REPORT.md)
and [`../../docs/PHASE_10_HARDWARE_VERIFICATION_REPORT.md`](../../docs/PHASE_10_HARDWARE_VERIFICATION_REPORT.md).

## Phase 11 evidence update

The Phase 10 merge is current `main` at
`6f55127771f6ae27ff1db62a7c7636c2626d2467e8aee31da6abce82aa0b44ac`.
GitHub Actions Run #75 attempt 1 hit the account billing admission gate before
runner startup; attempt 2 subsequently completed successfully, with all eight
jobs green (platform tests, firmware host tests and six board builds). The
latest run conclusion is therefore **success**, not failure.

Phase 11 adds automated regression coverage for two WhatsApp webhook edge
cases: a full inbound queue no longer consumes the provider's deduplication
ID, and malformed signed text payload shapes are ignored without raising.
Provider JSON response reads are now bounded to 2 MiB. These reliability and
resource-bound fixes do not verify live messaging/provider behavior or new
physical features. The score remains **59/100**; physical acceptance remains
unverified. See [`../../docs/PHASE_11_FEATURE_COMPLETION_MATRIX.md`](../../docs/PHASE_11_FEATURE_COMPLETION_MATRIX.md).
