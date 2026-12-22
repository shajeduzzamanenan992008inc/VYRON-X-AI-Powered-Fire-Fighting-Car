# VYRON-X — Final System Architecture

Date: 2026-12-22
Documented state: `phase15/software-completion` at HEAD `7c7836e` + working-tree changes. Integrated as commit `53cd7d2` on `phase18/completion-hardening`, merged into `main` by PR #21 at merge commit `e0150c2` (2026-12-22T03:16:22Z).
License: `LicenseRef-VYRON-X-PANC-1.1` (root `LICENSE`, SHA-256 unchanged)

## 1. System layers

```mermaid
flowchart LR
  subgraph Hardware
    S[Sensors: flame, gas, ultrasonic, battery, tank]
    A[Actuators: motors, pump, nozzle servo, buzzer]
    E[Physical E-stop switch]
    CAM[Camera / ESP32-CAM]
    MODEM[SIM800L modem]
  end

  subgraph Firmware["Arduino firmware (6 board targets)"]
    HAL[HAL: GPIO / PWM / ADC / UART / Servo / Timer]
    SAFE[SafetyManager - deterministic interlocks]
    CTRL[StateMachine, CommandGate, MotorDriver, SuppressionController, Navigator]
    TEL[Telemetry + EventLog + Diagnostics]
    WIFI[WifiDashboard / MCP server]
  end

  subgraph Platform["Python platform (stdlib only)"]
    SRV[server.py HTTP + SSE dashboard API]
    AUTH[authz.py roles, sessions, CSRF]
    HUB[hub.py command router]
    GATE[safety.py SafetyGate]
    DEV[device.py DeviceLink / SimulatedDevice]
    ARCH[archive.py SQLite archive + optional Supabase sync]
    AI[vision.py + cloud_ai.py + voice.py - advisory only]
    MSG[telegram_bot.py, whatsapp.py, telephony.py, emergency_calls.py]
    CAM2[camera.py + media_sync.py]
  end

  subgraph Clients
    WEB[Web dashboard app.js/index.html]
    TG[Telegram bot API]
    WA[WhatsApp Business Cloud]
    PHONE[Phone caller via SIM800L]
  end

  S --> HAL --> CTRL
  E --> SAFE
  SAFE --> CTRL
  CTRL --> A
  CTRL --> TEL
  TEL --> WIFI
  WIFI <-->|serial / Wi-Fi / MCP JSON| DEV
  WEB <-->|HTTPS JSON + SSE, session cookie + CSRF| SRV
  SRV --> AUTH --> HUB --> GATE --> DEV
  HUB --> ARCH
  ARCH -. optional HTTPS .-> SUPA[(Supabase Postgres / Storage)]
  SRV --> AI
  SRV --> MSG
  SRV --> CAM2 --> CAM
  MSG <--> TG
  MSG <--> WA
  MSG <--> MODEM --> PHONE
```

## 2. Command data flow (manual control lifecycle)

```mermaid
sequenceDiagram
  participant U as Browser operator
  participant S as server.py
  participant A as authz (session + role + CSRF)
  participant H as Hub
  participant G as SafetyGate
  participant D as DeviceLink / firmware
  participant R as Archive

  U->>S: POST /api/command {type,args,command_id} + cookie + X-VYRON-CSRF
  S->>A: session valid? role allowed? CSRF + Origin valid?
  A-->>S: allow / 401 / 403
  S->>H: submit_payload(payload, source="dashboard")
  H->>H: parse_command allowlist + range validation
  H->>H: duplicate command_id cache (512 entries, 300 s TTL)
  H->>G: authorize(command, telemetry)
  G-->>H: allow or deny(reason, detail)
  alt denied
    H-->>U: Ack accepted=false + reason
    H->>R: record command.rejected (auth audit)
  else allowed
    H->>D: apply(command)
    D-->>H: {ok, reason, detail}
    H-->>U: Ack accepted=ok, state, safety, device result
    H->>R: record command.accepted/failed
  end
```

The firmware independently re-checks safety. `CommandGate` expires motion commands
(1.2 s hold-to-drive), and `SafetyManager` latches the physical E-stop. The
backend never claims physical execution without the device acknowledgement.

## 3. Telemetry flow

```mermaid
flowchart LR
  FW[Firmware Telemetry] -->|JSON telemetry| DEV[DeviceLink]
  DEV --> HUB[Hub.tick / snapshot]
  HUB -->|SSE /api/events ticket-authenticated| WEB[Dashboard]
  HUB --> TICK[ArchiveWorker sampler]
  TICK --> SQL[(SQLite archive_records WAL)]
  SQL -->|unsynced batch + tombstones| SUPA[(Supabase PostgREST, optional)]
  HUB --> NOTIF[Telegram / WhatsApp notifier]
```

## 4. AI advisory flow

```mermaid
flowchart LR
  IMG[Camera frame or uploaded frame] --> VAL[Frame validation]
  VAL --> PRE[Preprocess / downscale]
  PRE --> DET[Detector protocol]
  DET --> CONF[Confidence threshold + temporal confirmation]
  CONF --> HIST[Bounded detection history]
  HIST --> UI[Dashboard advisory view]
  UI --> HUMAN[Human confirmation: fire / smoke / false alarm / inspect]
  HUMAN --> LOG[Archive record only]
  DET -. never .-> ACT[Actuators]
```

AI output has no path to `SafetyGate` or `Hub.submit`. It is advisory only.

## 5. Safety interlock chain

```mermaid
flowchart TD
  CMD[Incoming command] --> PARSE[Protocol allowlist]
  PARSE --> GATE[SafetyGate]
  GATE -->|estop latched / critical fault / blocked state| DENY[Reject with reason]
  GATE -->|disconnected or stale telemetry| DENY2[Only stop/estop/pump.off allowed]
  GATE -->|pump.on| PUMP[Class A only, tank, battery >= 10.5 V, temp <= 70 C, not already running]
  GATE --> HUB[Hub.apply -> DeviceLink]
  HUB --> FW[Firmware CommandGate + SafetyManager]
  FW -->|E-stop pressed| LATCH[Latch FAULT_ESTOP, lock actuators]
  FW -->|pin unconfigured| FAILCLOSE[Fail closed: latched + FAULT_ESTOP]
```

## 6. Contracts and identity

- Command protocol: `platform/vyron/protocol.py` (allowlist `CommandType`, strict argument ranges) mirrors `VYRON_X_Fire_Fighting_Car/src/core/CommandGate.*` and `FeatureConfig.h`.
- MCP contract: `firmware/esp-idf/mcp_contract.json`, checked by `platform/tests/test_phase12_mcp_parity.py`.
- Safety mirror: `platform/vyron/safety.py` and `firmware/esp-idf/components/vyron_core/src/safety.cpp`; host-tested on both sides.
- Device identity/auth: dashboard token bootstraps short-lived sessions; role tokens (`viewer`, `operator`, `admin`) gate permissions in `authz.py`; ESP-IDF MCP requires a device token; caller allowlist + optional PIN for SIM800L.
- Telemetry contract: `Telemetry.to_dict()` in `device.py`; firmware `Telemetry.h`; `/api/state` snapshot shape used by `app.js`.
- API versioning: JSON endpoints under `/api/*`; archive backup has `schema_version: 1`.

## 7. Storage, backup, notifications

- Local first: every record is written to SQLite (`journal_mode=WAL`, `synchronous=FULL`) before cloud sync.
- Cloud sync is optional and disabled unless `SUPABASE_URL` and a service/secret key are set. Only `sb_secret_` or legacy `service_role` JWT keys are accepted.
- Delete operations queue tombstones in `archive_deletions` and sync them before new records.
- Notifications: Telegram bot and WhatsApp Cloud API use allowlists; secrets live only in local `.env`; live delivery is NOT verified (no credentials).

## 8. Known architectural limits

- Autonomous driving is refused by firmware and SafetyGate; automatic water discharge is disabled.
- ESP-IDF voice/MCP application builds with ESP-IDF v5.5.1 for esp32s3 (app image 607,872 B); flashing, I2S audio and on-board behavior are not verified.
- No physical hardware or live external service was exercised. All integration tests use the simulated device and mocked transports.
