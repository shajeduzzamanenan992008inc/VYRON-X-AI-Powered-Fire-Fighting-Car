# VYRON-X AI command platform

A real control layer above the firmware: one typed command protocol, one
independent safety gate, a web dashboard and a Telegram bot. Python 3.10+,
standard library only. No install step.

![Dashboard](../assets/dashboard.png)

*The screenshot is the simulator: the header says `SIMULATION`, and the panel
labelled "not hardware" exists only in simulation.*

## What is real and what is not

| Part | State |
| --- | --- |
| Command protocol (allowlist, argument validation, typed acks) | Implemented, tested |
| Safety gate (E-stop priority, pump interlocks, fault blocking) | Implemented, tested |
| Web dashboard (state tiles, joystick, E-stop, command feedback, event log) | Implemented; Phase 14 real-Chrome browser E2E covers login, live telemetry, alerts, comms tiles, pending lock, keyboard focus, reduced motion and desktop/tablet/mobile layout with the simulated device. Connected-vehicle and screen-reader checks are not verified |
| Telegram bot (long polling, chat allowlist, same command path) | Integrated into the dashboard as an optional background worker; command polling and queued sensor alerts are unit-tested, but not live-tested without credentials |
| Cloud AI text assistant | Server-side OpenAI/Gemini API-key integration, live telemetry context and language-aware replies; no LLM-originated hardware commands. Dashboard speech transcription is separate from phone-call audio. |
| WhatsApp Cloud API | Optional allowlisted two-way text commands, HMAC-verified webhook, asynchronous alerts; requires a Meta Business app, public HTTPS callback and credentials |
| Serial link to the firmware (`--serial`) | Acknowledged bridge commands, bounded same-ID retry for idempotent stop commands, telemetry freshness gate; physical board and modem hardware have not been tested |
| Camera preview, recording, AI visual advisory, cloud archive | Implemented in software (FFmpeg preview/recording gateway, authenticated frames/recordings, advisory-only image analysis, SQLite archive, optional Supabase sync/media upload); no physical camera or live cloud credentials were available for verification |
| Autonomous navigation from AI perception | **Not validated.** `mode.set autonomous` is refused with `NOT_IMPLEMENTED` by the platform safety gate and by the firmware. `assisted` needs fresh ultrasonic data and stops fail-safe when it is missing |

The dashboard includes a text assistant backed by OpenAI or Gemini when
`OPENAI_API_KEY` or `GOOGLE_AI_API_KEY` is configured. In `auto` mode, Gemini
is preferred when configured and OpenAI is tried if Gemini fails. If Gemini is
not configured, OpenAI is used directly. Explicit provider selection stays
pinned to that provider; `VYRON_AI_MODEL` applies to the preferred provider, while fallback
uses its provider-specific default model. Text and visual advisories use this
fallback chain; dashboard speech transcription remains OpenAI-only. The AI
status panel reports the fallback order and last successful provider. If every
configured provider fails, the request returns an explicit error instead of a
canned success-shaped answer. Keys remain server-side;
the browser never receives them. The model sees a bounded telemetry snapshot and
cannot directly execute hardware actions. Authenticated text commands are parsed
separately and pass through the Hub and SafetyGate. Optional dashboard microphone transcription uses OpenAI when configured, and
browser SpeechSynthesis can read replies. This does not connect audio to a
SIM800L call; real-time phone speech translation is not implemented.

WhatsApp setup: configure the WhatsApp Business Cloud API credentials and
allowlisted E.164 numbers in the project-root `.env`. Register
`https://YOUR_PUBLIC_HTTPS_HOST/webhooks/whatsapp` as the Meta webhook callback,
use `WHATSAPP_VERIFY_TOKEN` for the verification token, and subscribe to the
`messages` field. Webhook POSTs are checked against Meta's
`X-Hub-Signature-256` using the app secret. Only allowlisted senders can issue
text commands; those commands still pass through the same Hub and SafetyGate.
Outside WhatsApp's customer-service window, proactive alerts may require an
approved message template; configure and approve that in WhatsApp Manager.

## Run it

```bash
cd platform
export VYRON_DASHBOARD_TOKEN="$(python3 -c 'import secrets;print(secrets.token_urlsafe(24))')"
python3 -m vyron.server --port 8080          # simulator
# or: python3 -m vyron.server --port 8080 --serial /dev/ttyUSB0
```

Open `http://127.0.0.1:8080`, paste the token, press Connect. The server
refuses to start with an empty token or one starting with `CHANGE_ME`, the
same rule the firmware uses for its own dashboard.

Telegram:

```bash
export VYRON_TELEGRAM_TOKEN="123456:bot-token-from-BotFather"
export VYRON_TELEGRAM_CHAT_IDS="11111111,22222222"   # operator chat ids
python3 -m vyron.telegram_bot
```

A chat id that is not listed is refused for every command, including
`/estop`: an unauthorised stop request is a denial-of-service risk. The
physical emergency stop stays the primary stop.

## Safety model
The dashboard server starts Telegram command polling and a bounded alert sender
when `VYRON_TELEGRAM_TOKEN` and `VYRON_TELEGRAM_CHAT_IDS` are configured.
Flame, gas, E-stop, low-battery and fault transitions send factual alerts to
those allowlisted chats. SIM800L outgoing and automatic emergency calls remain
disabled by default; the firmware refuses `CALL` until a compatible
microphone/speaker audio gateway and complete call workflow are physically
validated. Incoming-call control does not provide a speech/audio path.



Priority, highest first:

1. Physical E-stop (firmware, latched)
2. Device faults reported in telemetry
3. `SafetyGate` in this platform
4. Operator commands (web, Telegram, serial)

Rules that the tests pin down:

- `safety.estop` is accepted in every state; `motion.stop` and `pump.off` too.
- A latched E-stop blocks motion, pump, nozzle and mode. Reset needs the
  physical switch released.
- The pump is allowed only for a confirmed class A fire. An unknown fire class
  is never treated as water-safe. A low tank, a battery below 10.5 V, a
  controller above 70 °C or a running pump also block it.
- In ASSISTED mode the vehicle stops when the required ultrasonic sensor is
  invalid; it never continues forward on stale data. AUTONOMOUS is refused.
- Every motion command expires. The simulator stops motion after 1200 ms
  (`cfg::MANUAL_HOLD_MS`); the firmware enforces its own timeout.
- Disconnected or stale firmware telemetry blocks actuation and reset. STOP,
  E-stop and pump-off remain allowed so loss of telemetry does not block a
  fail-safe request.
- Losing the page sends a stop and a dead-man request. Only the session that
  started the motion can release it that way.

## Protocol

`POST /api/command`, with the session cookie and CSRF header established by
`POST /api/session` (the long-lived token is used only for session bootstrap),
body:

```json
{"type": "motion.forward", "args": {"speed": 45}, "source": "web-ab12"}
```

Commands: `motion.forward|backward|left|right|stop`, `safety.estop`,
`safety.reset`, `pump.on`, `pump.off`, `nozzle.set {angle: 50..110}`,
`mode.set {mode: manual|assisted|autonomous}`, `system.diagnostics`.
`autonomous` is refused with `NOT_IMPLEMENTED` until perception and control
leases are validated; `manual` and `assisted` are accepted.

Anything else, any extra argument and any out-of-range value is rejected with
`UNKNOWN_COMMAND`, `MALFORMED` or `OUT_OF_RANGE`. Every answer contains
`accepted`, `reason`, `detail`, `command_id`, `state`, `safety` and `device`.

Endpoints: `GET /api/state`, `GET /api/events` (dashboard SSE),
`GET /api/eventlog`, `GET /api/health`, `POST /api/command`,
`POST /api/sim` (simulation only), `POST /api/deadman`, and authenticated MCP
SSE/JSON-RPC at `GET` and `POST /api/mcp`.

The MCP endpoint implements the `2024-11-05` initialize/tools-list/tools-call
flow and legacy SSE transport. The server-sent stream advertises the POST
endpoint and delivers JSON-RPC responses as SSE `message` events. It exposes
up to nine tools backed by implemented services: vehicle status/health, five
read-only sensor views, typed command submission, a read-only text voice query,
and camera status. Voice and camera tools are registered only when their
services exist.
Strict input/output schemas, structured tool results, session-bound duplicate
request tracking, rate limits and tool audit activity are enforced. It shares
the dashboard's short-lived session cookie and
same-origin CSRF checks; every vehicle command still passes through `Hub` and
`SafetyGate`. The voice tool cannot authorize commands, and camera status omits
source URLs and credentials. An official Python MCP SDK smoke test verified
initialize, tool discovery and a structured status call. This is a server-side
adapter, not XiaoZhi firmware, WebSocket, Opus, or codec support. See
[`docs/MCP.md`](docs/MCP.md).

Dashboard microphone transcription and browser speech output remain separate
from embedded audio. The firmware's `src/audio/AudioSubsystem` currently
provides host-tested PCM buffering/downmix, energy VAD and fail-closed session
foundations only. There are no selected ESP32-S3 audio pins, board driver,
codec, wake-word model, Opus pipeline or verified physical capture/playback.
Browser voice is a one-shot recorded clip sent to the STT endpoint, not a
real-time streaming conversation. It does not yet provide an interruptible
embedded session, local speech fallback, or a tested STT/TTS provider failover
chain; current transcription language is reported by the configured provider.

## Tests

```bash
bash ./run_tests.sh                    # Python unit/HTTP suite (330 tests in Phase 14)
node tools/e2e_http_smoke.mjs          # real server HTTP smoke flow
node tools/e2e_browser_smoke.mjs       # real Chromium/Chrome CDP browser smoke
```

The HTTP tests start a real `DashboardServer` on an ephemeral port and use
`http.client`, so routing, session authentication, CSRF, SSE tickets and the
command path are exercised. The browser smoke test starts the real server in
simulation mode and drives installed Chrome/Chromium headlessly over CDP; it
prints `E2E_BROWSER_SKIPPED` if no browser is installed (set `CHROME_PATH` to
choose one). Firmware host tests live in
`../VYRON_X_Fire_Fighting_Car/tests/host/run_tests.sh` (295 checks) and
`../firmware/esp-idf/host_tests/run_tests.sh` (312 checks). Compilation and
host tests do not prove physical hardware behaviour.

## Archive backup and restore

Export from the dashboard or with `ArchiveStore.export_json()`. Validate or
restore a backup file idempotently (records already present are skipped;
imported records are marked unsynced so cloud sync re-uploads them):

```bash
python tools/restore_archive.py --archive data/vyron_archive.sqlite3 --input backup.json --dry-run
python tools/restore_archive.py --archive data/vyron_archive.sqlite3 --input backup.json
```

Exit codes: 0 success, 1 invalid backup/arguments, 2 some records rejected.

## Files

```
platform/
  vyron/protocol.py       allowlist, validation, ack
  vyron/safety.py         deterministic interlocks
  vyron/device.py         Telemetry, DeviceLink, SimulatedDevice, telemetry parser
  vyron/hub.py            gate -> device -> ack -> event log
  vyron/server.py         HTTP + SSE dashboard
  vyron/console_link.py   serial link to the firmware
  vyron/telegram_bot.py   long polling bot
  web/                    dashboard (HTML, CSS, JS)
  tests/                  unittest suite
```

## Limits

- The platform adds no new hardware capability. It cannot move a vehicle it
  cannot reach.
- The serial link uses acknowledged, request-correlated bridge commands
  (`!<id> DRIVE ...`, `SPEED_SET`, `NOZZLE_SET`, `STOP`, `ESTOP`, `RESET`,
  `PUMP_ON`, `PUMP_OFF`, `MODE`, `DIAGNOSTICS`, `WIFI_SET`, `CALL`, `ANSWER`,
  `HANGUP`). It never treats a raw serial write as success: the firmware must
  answer `VX_ACK <id> OK|ERR <detail>`. `PUMP_ON` is a bounded pump test only;
  automatic water discharge remains blocked. `mode.set autonomous` is refused
  with `NOT_IMPLEMENTED` by both the safety gate and the firmware.
- Retry is limited to STOP, E-stop and pump-off, with the original request ID;
  firmware recognizes recent IDs and rejects conflicting reuse while
  reapplying the requested safe output. Motion,
  suppression-start, reset, call and other non-idempotent/ambiguous commands
  are not automatically retried.
- The dashboard exchanges its bootstrap token for a 30-minute HttpOnly,
  SameSite=Strict cookie session. Mutations require same-origin CSRF checks;
  an SSE connection uses a 15-second single-use ticket, not the long-lived
  token. Content type and body size are validated, and security headers are
  sent. Remote deployment still requires correctly configured HTTPS.
- The firmware telemetry line includes motor speed, drive mode and distance
  validity (`speed=`, `mode=`, `distv=`), so the dashboard shows the real
  commanded speed and mode rather than a default label.
- Assisted mode fails safe: when ultrasonic distance data is missing or stale,
  the navigator returns STOP instead of driving forward blindly. The runtime
  speed limit is clamped by the firmware and can be set with `SPEED_SET`.
- No live credentials are stored in this repository. Copy `.env.example` to the project-root `.env`; the optional standard-library loader reads it without overriding process environment variables. Settings writes are atomic and restricted to the owner; secret values are masked. Firmware credentials are provisioned separately. Cloud/AI keys in the example are placeholders, and live integrations require real credentials and service validation.
- The voice hardware interface is not a driver. No network-loss fallback, wake-word functionality, or microphone/speaker capability is claimed for physical boards.
- The requested real-time voice/AI pipeline is not complete: no embedded STT/TTS, audio-to-MCP session orchestrator, barge-in/cancellation transport, or provider-tested support for all requested languages is claimed.


## Durable event and telemetry archive

The dashboard records Hub events and periodic sensor snapshots into SQLite at
`platform/data/vyron_archive.sqlite3` by default. The database uses WAL and
full synchronous commits, survives dashboard restarts, supports authenticated
search and JSON export, and requires an explicit confirmation to delete. Deletion
tombstones are kept locally until the optional cloud worker removes remote copies.

To enable Supabase sync, run `platform/docs/SUPABASE_ARCHIVE_SETUP.sql` once in
your Supabase SQL Editor and set `SUPABASE_URL` and `SUPABASE_SECRET_KEY` in
`.env`. The server accepts only a Supabase Secret key (`sb_secret_...`) or a
legacy JWT with the `service_role` claim; anon/publishable keys are rejected.
The cloud worker retries while the network is down; local SQLite recording
continues regardless.

This archive currently stores events and telemetry metadata only. Camera frames,
video files, audio recordings and other binary media are not captured or uploaded:
those require real camera/audio drivers and a media-storage pipeline.


## Camera preview and video recording

The optional camera gateway accepts an RTSP/RTSPS or HTTP(S) source such as an
ESP32-CAM MJPEG endpoint or IP-camera stream. Set `VYRON_CAMERA_URL` in the
server-side `.env` and install FFmpeg on the dashboard host. The dashboard
proxies authenticated JPEG preview frames and offers start/stop recording.
Video is stored locally below `platform/data/media` in time-segmented MP4
files. Camera URL credentials are never returned by the status endpoint or sent
to the browser.

Recording start/stop metadata is saved in the durable event archive. Video files
remain local by default. When SUPABASE_URL, SUPABASE_SECRET_KEY and
VYRON_SUPABASE_MEDIA_BUCKET are configured, a background TUS resumable-upload
worker sends only completed, stable MP4 segments to a private Supabase Storage
bucket. Upload state is tracked locally so already-uploaded files are not sent
again. The worker uses 6 MB chunks and retries interrupted transfers.
Use a persistent disk/volume and configure a disk-retention policy. This gateway
does not identify/classify fire and cannot authorize the pump or autonomous drive.


Camera recordings can be downloaded from the authenticated dashboard; the
server streams MP4 files in bounded chunks and only accepts generated recording
filenames from the configured media directory. Dashboard voice input uses
OpenAI Whisper transcription with no forced language and browser-native
SpeechSynthesis for replies. Microphone use requires HTTPS and an OpenAI key.
This remains dashboard audio only, not SIM800L in-call speech.


## Secure integration settings

An authenticated dashboard panel can configure allowlisted AI, Telegram,
WhatsApp, SIM800L caller access, camera and Supabase credentials. Settings are
validated and written atomically to the project-root .env file with owner-only
permissions. The browser receives only configured flags and safe non-secret
settings; saved API keys, bot tokens, caller PINs and camera URLs are never
returned. Integrations created when the process starts require a dashboard
restart after changes. Use HTTPS when exposing the dashboard beyond a trusted
local network.


Safety policy: automatic SIM800L emergency phone calls remain disabled until a
real modem audio path can play a verified alert message and has passed physical
tests. The modem can dial and answer control calls, but no spoken alert/AI audio
is bridged. Sensor alerts continue through enabled Telegram and WhatsApp
integrations.


To enable video cloud sync, run the bucket creation SQL in
`platform/docs/SUPABASE_ARCHIVE_SETUP.sql`, then set
`VYRON_SUPABASE_MEDIA_BUCKET=vyron-media` in the server settings panel.
The bucket is private; only the server-side Supabase Secret/service_role key
can upload. Camera recordings remain on the local media disk as well.



## ESP32 Wi-Fi provisioning

The authenticated Settings panel can store `VYRON_DEVICE_WIFI_SSID` and
`VYRON_DEVICE_WIFI_PASSWORD`. When the backend runs with `--serial` attached
to an ESP32/ESP32-S3, the server sends a request-correlated provisioning
message over physical USB. The firmware stores the SSID, password and current
dashboard token in ESP32 NVS using Preferences. The device does not echo these
secrets to logs or status. A board whose dashboard was not active at the time
of provisioning must be restarted to load the saved network settings. This is
not supported on UNO/Nano/Mega or the current GIGA adapter.


## AI visual advisory

When a camera stream and OpenAI/Gemini vision-capable model are configured, the dashboard can analyse a current JPEG frame and save a visual advisory to the event archive. It describes possible visible smoke-like haze, flame-like light, obstacles and uncertainty. This is not a trained/certified fire classifier, does not determine fire class or extinguishing-agent compatibility, and is never allowed to start the pump or motors. Human inspection remains required.

Phase 14 adds an advisory detection-history panel (`GET /api/vision/history`) and operator confirmation buttons (`POST /api/vision/confirm`). Confirmations are stored as `vision.human_confirmation` archive records with `authority=advisory_only` and `actuator_action=none`; they never send actuator commands. The deterministic vision pipeline (`vyron/vision.py`) remains blocked until a licensed model card, weights and inference backend exist; see `docs/PHASE_12_FIRE_DETECTION_MODEL_EVALUATION.md`.
