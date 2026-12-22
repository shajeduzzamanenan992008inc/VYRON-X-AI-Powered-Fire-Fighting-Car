<a id="readme-top"></a>

<div align="center">

<a href="assets/banner.png">
  <img src="assets/banner.svg" alt="Official VYRON-X fire-rescue banner" width="100%">
</a>

<p>
  <img src="assets/logo-wordmark.svg" alt="VYRON-X AI-powered fire-fighting car wordmark" width="76%">
</p>

<h1>VYRON-X — AI-Powered Fire Fighting Car</h1>

<p>
  <b>UNIVERSAL FIRMWARE · AI ADVISORY · REMOTE COMMAND PLATFORM · DETERMINISTIC SAFETY</b><br>
  One firmware architecture for six Arduino / ESP32 board targets, with a Python command platform and web dashboard.
</p>

<p>
  <a href="#architecture"><b>Architecture</b></a> &nbsp;·&nbsp;
  <a href="#flowcharts">Flowcharts</a> &nbsp;·&nbsp;
  <a href="#supported-boards">Boards</a> &nbsp;·&nbsp;
  <a href="#getting-started">Setup</a> &nbsp;·&nbsp;
  <a href="#safety-model">Safety</a> &nbsp;·&nbsp;
  <a href="#verification">Verification</a> &nbsp;·&nbsp;
  <a href="#asset-pack">Assets</a>
</p>

<p><sub>Phase 13: <a href="docs/PHASE_13_VISUAL_DESIGN_SYSTEM.md">design system</a> · <a href="docs/PHASE_13_ASSET_INVENTORY.md">asset inventory</a> · <a href="docs/PHASE_13_ASSET_USAGE_MATRIX.md">usage matrix</a> · <a href="docs/PHASE_13_DASHBOARD_REDESIGN_REPORT.md">dashboard report</a></sub></p>

[![Firmware](https://img.shields.io/badge/Firmware-6%20board%20targets-27D3FF?style=for-the-badge&labelColor=1B0D0B)](#supported-boards)
[![Primary board](https://img.shields.io/badge/Primary-ESP32--S3-FF8A1F?style=for-the-badge&labelColor=1B0D0B)](#supported-boards)
[![CI](https://img.shields.io/badge/Main%20CI-8%2F8%20passed-43E6A0?style=for-the-badge&labelColor=1B0D0B)](#verification)
[![Stage](https://img.shields.io/badge/Stage-Experimental%20Prototype-FFC83D?style=for-the-badge&labelColor=1B0D0B)](#project-status)

<p>
  <a href="assets/banner.svg">Animated banner</a> &nbsp;·&nbsp;
  <a href="assets/social-preview.png">Social preview</a> &nbsp;·&nbsp;
  <a href="assets/README-usage.md">Asset usage guide</a>
</p>

<p><sub>Founder &amp; Builder: <a href="https://github.com/shajeduzzamanenan992008inc">Shajeduzzaman Enan</a></sub></p>

</div>

<p align="center"><img src="assets/divider-pulse.svg" alt="Animated VYRON-X divider" width="100%"></p>

> [!CAUTION]
> **Experimental prototype — not a certified firefighting appliance or life-safety system.** Never test on an uncontrolled fire. Never use water on live electrical equipment or flammable-liquid fires. Keep a trained human operator, rated electrical protection, fuse and independent physical E-stop in the loop. Read [`VYRON_X_Fire_Fighting_Car/docs/SAFETY.md`](VYRON_X_Fire_Fighting_Car/docs/SAFETY.md) before powering hardware.

## Project status

VYRON-X combines a portable firmware layer with a host-side command platform. The repository contains meaningful software implementation and automated tests, but it is **not fully autonomous, hardware-certified, or production-ready**.

| Area | Current status | What the evidence means |
|---|---|---|
| Universal firmware | **Compile verified** | Six target boards compile in the current CI matrix; physical wiring and behavior are not certified |
| Manual / assisted control | **Software integrated** | Commands, timeouts and fail-safe checks are tested; real vehicle acceptance remains open |
| Autonomous driving | **Not implemented** | Firmware and platform explicitly refuse autonomous mode |
| Automatic water discharge | **Disabled** | No validated fire-class model or agent-compatibility evidence |
| AI text / visual advisory | **Partially integrated** | Provider code and isolated tests exist; live credentials, camera and detector quality are unverified |
| Camera / recording | **Implemented in platform, hardware optional** | RTSP/HTTP and FFmpeg paths exist; no physical camera was verified |
| Cloud archive sync | **Optional / live unverified** | Local archive and sync worker exist; live Supabase policy, recovery and restore need acceptance |
| Telegram / WhatsApp | **Automated-test verified** | Authentication and command paths are tested; live account delivery remains unverified |
| Embedded voice | **Foundation only** | No selected ESP32-S3 mic/codec/speaker or I2S/DMA application |
| Physical hardware acceptance | **Not performed** | 0% acceptance recorded in the Phase 11 feature matrix |

> Decorative badges, SVGs, AI-vision mockups and telemetry artwork in this README are visual assets. They are not live device state, measured detections, or proof that a subsystem is connected.

<p align="center"><img src="assets/headers/features.svg" alt="Project features" width="100%"></p>

## What the project includes

### Firmware capabilities

- Three flame sensor inputs with debounce, temporal confirmation and stuck-signal suspicion.
- Independent gas alarm and SMS cooldown; a gas alarm never starts the pump.
- Manual drive commands with a 1.2-second expiry / hold-to-drive behavior.
- Assisted navigation with ultrasonic obstacle stop where the optional sensor is compiled and valid.
- Capability registry and board-specific HAL for the six listed targets.
- Pump runtime and cooldown limits, tank interlock, and safe OFF behavior on boot, reset, watchdog reset, critical fault and E-stop.
- Nozzle servo control where the board profile and hardware support it.
- SIM800L SMS / modem state handling; emergency spoken calls remain disabled pending physical audio validation.

### Python command platform

- One typed command allowlist and strict argument validation.
- Shared `Hub` and deterministic `SafetyGate` for dashboard, Telegram, WhatsApp and MCP requests.
- Acknowledged serial bridge using request-correlated `VX_ACK` responses and telemetry freshness checks.
- Browser dashboard with live telemetry, joystick, E-stop, command feedback and event log.
- Optional RTSP/HTTP camera preview, FFmpeg recording, local SQLite archive and optional Supabase media/data sync.
- Gemini / OpenAI text and visual advisory provider paths, with response bounds and explicit errors; provider output is not an actuator authority.
- Optional Telegram bot, WhatsApp webhook and authenticated MCP adapter.

<p align="center"><img src="assets/features.svg" alt="VYRON-X feature artwork" width="100%"></p>

## Supported boards

<p align="center"><img src="assets/headers/hardware.svg" alt="Hardware" width="100%"></p>

The ESP32-S3 is the primary target. These are the six board targets in the firmware compile matrix:

| Board | FQBN | Profile | Latest reported flash | Static RAM |
|---|---|---|---:|---:|
| ESP32-S3 | `esp32:esp32:esp32s3` | FULL | 1,053,550 B (80%) | 49,900 B (15%) |
| ESP32 (classic) | `esp32:esp32:esp32` | FULL | 1,060,687 B (80%) | 51,828 B (15%) |
| Arduino GIGA R1 WiFi | `arduino:mbed_giga:giga` | FULL | 156,456 B (7%) | 49,320 B (9%) |
| Arduino Mega 2560 | `arduino:avr:mega` | FULL | 35,508 B (13%) | 3,437 B (41%) |
| Arduino UNO R3 | `arduino:avr:uno` | COMPACT | 25,408 B (78%) | 1,682 B (82%) |
| Arduino Nano Classic | `arduino:avr:nano` | COMPACT | 25,420 B (82%) | 1,694 B (82%) |

UNO and Nano have only 366 B and 354 B of static RAM remaining respectively; runtime stack margin has not been validated on hardware. The GIGA adapter reports watchdog support as unavailable in this build. See [`BOARD_COMPATIBILITY.md`](VYRON_X_Fire_Fighting_Car/docs/BOARD_COMPATIBILITY.md) and [`BUILD_REPORT.md`](VYRON_X_Fire_Fighting_Car/docs/BUILD_REPORT.md).

<table align="center"><tr>
  <td align="center"><img src="assets/badges/esp32.svg" alt="Generic ESP32 illustration" width="180"></td>
  <td align="center"><img src="assets/badges/arduino.svg" alt="Generic Arduino illustration" width="180"></td>
</tr></table>

Supported target families shown above — generic board artwork, not official logos. The additional ESP8266, Raspberry Pi, Pico, STM32 and micro:bit illustrations do **not** imply VYRON-X firmware support for those targets.

## Architecture

<p align="center"><img src="assets/headers/how-it-works.svg" alt="How VYRON-X works" width="100%"></p>

<p align="center"><img src="assets/architecture.svg" alt="VYRON-X conceptual architecture illustration" width="100%"></p>

### Repository layout

```text
repository-root/
├── .env.example
├── .github/workflows/ci.yml
├── assets/                         # VYRON-X identity, diagrams and media
├── docs/                           # Phase reports, audit and acceptance plans
├── platform/
│   ├── vyron/                      # Hub, safety, AI, camera, archive, adapters
│   ├── web/                        # Browser dashboard
│   └── tests/                      # Python platform tests
└── VYRON_X_Fire_Fighting_Car/
    ├── VYRON_X_Fire_Fighting_Car.ino
    ├── src/boards/                 # Six board adapters + capability registry
    ├── src/hal/                    # GPIO, ADC, PWM, servo, UART, timing
    ├── src/core/                   # State machine, event log, watchdog
    ├── src/sensors/                # Flame, gas, optional inputs
    ├── src/motors/                 # Motor drive
    ├── src/navigation/             # Manual / assisted navigation
    ├── src/fire_system/            # Pump and suppression interlocks
    ├── src/safety/                 # E-stop and fault management
    ├── src/audio/                  # Host-tested audio foundation only
    ├── src/mcp/                    # XiaoZhi / ESP-IDF reference source; not operational firmware
    ├── tests/host/                 # Host logic tests
    └── docs/                       # Wiring, setup, safety and board guides
```

## Flowcharts

<p align="center"><img src="assets/headers/how-it-works.svg" alt="System flowcharts" width="100%"></p>

<p align="center"><img src="assets/architecture.svg" alt="VYRON-X conceptual architecture and brand language" width="100%"></p>

The diagrams use the exact visual tokens sampled from the supplied VYRON-X identity artwork, not a generic blue / violet dashboard theme:

| Brand token | Hex | Diagram role |
|---|---|---|
| Obsidian | `#080404` / `#1B0D0B` | Canvas, clusters and deep surfaces |
| Fire orange | `#FF8A1F` | Primary execution path and core nodes |
| Flame red | `#FF3B30` | Hazard, refusal, fault and blocked paths |
| Signal gold | `#FFC83D` | Entry points, decisions and review boundaries |
| Electric cyan | `#27D3FF` | Telemetry, data and command transport |
| Safety green | `#43E6A0` | Validated software success paths |
| Warm white | `#FFFDF9` | High-contrast labels |

The diagrams document the current source boundaries and safety behavior. A dashed or animated arrow is visual guidance only. A software diagram is not proof of physical integration. **Negative / blocked paths are deliberately static** so a rejection path is not presented as an active execution route.

### 1. System architecture

How the operator, command platform, AI advisory services, firmware and optional cloud archive connect.

```mermaid
%%{init: {"theme": "base", "themeVariables": {"background": "#080404", "primaryColor": "#241009", "primaryTextColor": "#FFF3EA", "primaryBorderColor": "#FF8A1F", "lineColor": "#27D3FF", "secondaryColor": "#1B0D0B", "tertiaryColor": "#100807", "clusterBkg": "#140706", "clusterBorder": "#FFC83D", "edgeLabelBackground": "#241009", "fontFamily": "Segoe UI, Helvetica Neue, Arial, sans-serif"}, "flowchart": {"curve": "basis", "htmlLabels": true, "nodeSpacing": 46, "rankSpacing": 62}}}%%
flowchart LR
    OP(["Operator"])
    OP e01@--> WEB["Web dashboard<br/>joystick · status · E-stop"]
    OP e02@--> MSG["Telegram / WhatsApp<br/>authenticated remote channel"]
    OP e03@--> MCP["Authenticated MCP adapter"]
    WEB e04@--> HUB["Command Hub<br/>typed allowlist · event log"]
    MSG e05@--> HUB
    MCP e06@--> HUB
    HUB e07@--> GATE["Deterministic SafetyGate"]
    GATE e08@--> LINK["Acknowledged serial link<br/>fresh telemetry required"]
    LINK e09@--> FW["Universal Arduino firmware"]
    FW e10@--> HAL["Board adapter + HAL"]
    HAL e11@--> IO["Sensors · motors · servo<br/>bounded pump test"]
    IO e12@--> TEL["Telemetry + events"]
    TEL e13@--> HUB
    HUB e14@--> ARCH["Local SQLite / media archive"]
    ARCH e15@-.-> CLOUD["Optional Supabase sync"]
    AI["Gemini / OpenAI<br/>text + visual advisory"] e16@-.-> HUB
    AI e17@-.-> ADVICE["Advisory only<br/>never actuator authority"]
    class OP entry
    class WEB,MSG,MCP,FW,HAL,LINK core
    class HUB,GATE decision
    class IO,TEL safe
    class ARCH,CLOUD data
    class AI,ADVICE muted
    class e01,e04,e07,e08,e09,e10 flowCyan
    class e02,e05,e06 flowOrange
    class e11,e12,e13 flowGreen
    class e14,e15 flowCyanSoft
    class e16,e17 flowGold
    e01@{ animation: fast }
    e02@{ animation: fast }
    e03@{ animation: fast }
    e04@{ animation: fast }
    e05@{ animation: fast }
    e06@{ animation: fast }
    e07@{ animation: fast }
    e08@{ animation: fast }
    e09@{ animation: fast }
    e10@{ animation: fast }
    e11@{ animation: fast }
    e12@{ animation: fast }
    e13@{ animation: fast }
    e14@{ animation: slow }
    e15@{ animation: slow }
    e16@{ animation: slow }
    e17@{ animation: slow }

    classDef entry fill:#241009,stroke:#FFC83D,stroke-width:2.8px,color:#FFFDF9
    classDef core fill:#1B0D0B,stroke:#FF8A1F,stroke-width:2.4px,color:#FFF3EA
    classDef data fill:#0E2026,stroke:#27D3FF,stroke-width:2.2px,color:#EAFBFF
    classDef decision fill:#34200C,stroke:#FFC83D,stroke-width:2.8px,color:#FFF3D6
    classDef safe fill:#0E2720,stroke:#43E6A0,stroke-width:2.4px,color:#E9FFF5
    classDef danger fill:#32110D,stroke:#FF3B30,stroke-width:2.5px,color:#FFF0EB
    classDef muted fill:#211512,stroke:#C09A8C,stroke-width:1.7px,color:#F4E7DF
    classDef flowCyan stroke:#27D3FF,stroke-width:3.2px,stroke-dasharray:10\,5
    classDef flowCyanSoft stroke:#149DB8,stroke-width:3px,stroke-dasharray:9\,5
    classDef flowOrange stroke:#FF8A1F,stroke-width:3.2px,stroke-dasharray:8\,5
    classDef flowGreen stroke:#43E6A0,stroke-width:3.1px,stroke-dasharray:10\,5
    classDef flowGold stroke:#FFC83D,stroke-width:3.2px,stroke-dasharray:8\,5
    classDef flowRed stroke:#FF3B30,stroke-width:3.2px,stroke-dasharray:7\,5
```

### 2. Firmware safe boot and self-test

The pump output is made safe first; unsupported targets and failed checks remain in a safe fault state.

```mermaid
%%{init: {"theme": "base", "themeVariables": {"background": "#080404", "primaryColor": "#241009", "primaryTextColor": "#FFF3EA", "primaryBorderColor": "#FF8A1F", "lineColor": "#27D3FF", "secondaryColor": "#1B0D0B", "tertiaryColor": "#100807", "clusterBkg": "#140706", "clusterBorder": "#FFC83D", "edgeLabelBackground": "#241009", "fontFamily": "Segoe UI, Helvetica Neue, Arial, sans-serif"}, "flowchart": {"curve": "basis", "htmlLabels": true, "nodeSpacing": 46, "rankSpacing": 62}}}%%
flowchart TD
    POWER(["Power applied / reset"])
    POWER e01@--> PUMP["Configure pump output first<br/>force OFF"]
    PUMP e02@--> MOTORS["Set motor outputs to safe brake"]
    MOTORS e03@--> TARGET["Detect / validate target board"]
    TARGET e04@--> CAP["Load board capability registry"]
    CAP e05@--> PINS["Validate pin map and feature flags"]
    PINS e06@--> SELF["Run startup self-test D01–D13"]
    SELF e07@--> READY{"All required checks pass?"}
    READY e08@-->|"Yes"| RUN["Enter safe operational state"]
    READY e09@-->|"No"| FAULT["Latch FAULT<br/>all actuators OFF"]
    TARGET e10@-->|"Unsupported target"| REJECT["Compile-time / startup rejection"]
    REJECT e11@--> FAULT
    RUN e12@--> WDT["Watchdog + event log + telemetry<br/>where supported"]
    class POWER entry
    class PUMP,MOTORS,SELF core
    class TARGET,CAP,PINS data
    class READY decision
    class RUN,WDT safe
    class FAULT,REJECT danger
    class e01,e02,e03,e04,e05,e06,e07 flowCyan
    class e08,e12 flowGreen
    class e09,e10,e11 flowRed
    e01@{ animation: fast }
    e02@{ animation: fast }
    e03@{ animation: fast }
    e04@{ animation: fast }
    e05@{ animation: fast }
    e06@{ animation: fast }
    e07@{ animation: fast }
    e08@{ animation: fast }
    e12@{ animation: slow }

    classDef entry fill:#241009,stroke:#FFC83D,stroke-width:2.8px,color:#FFFDF9
    classDef core fill:#1B0D0B,stroke:#FF8A1F,stroke-width:2.4px,color:#FFF3EA
    classDef data fill:#0E2026,stroke:#27D3FF,stroke-width:2.2px,color:#EAFBFF
    classDef decision fill:#34200C,stroke:#FFC83D,stroke-width:2.8px,color:#FFF3D6
    classDef safe fill:#0E2720,stroke:#43E6A0,stroke-width:2.4px,color:#E9FFF5
    classDef danger fill:#32110D,stroke:#FF3B30,stroke-width:2.5px,color:#FFF0EB
    classDef muted fill:#211512,stroke:#C09A8C,stroke-width:1.7px,color:#F4E7DF
    classDef flowCyan stroke:#27D3FF,stroke-width:3.2px,stroke-dasharray:10\,5
    classDef flowCyanSoft stroke:#149DB8,stroke-width:3px,stroke-dasharray:9\,5
    classDef flowOrange stroke:#FF8A1F,stroke-width:3.2px,stroke-dasharray:8\,5
    classDef flowGreen stroke:#43E6A0,stroke-width:3.1px,stroke-dasharray:10\,5
    classDef flowGold stroke:#FFC83D,stroke-width:3.2px,stroke-dasharray:8\,5
    classDef flowRed stroke:#FF3B30,stroke-width:3.2px,stroke-dasharray:7\,5
```

### 3. Sensor and event pipeline

Flame confirmation, gas alarms and optional distance sensing have separate roles; gas detection never starts the pump.

```mermaid
%%{init: {"theme": "base", "themeVariables": {"background": "#080404", "primaryColor": "#241009", "primaryTextColor": "#FFF3EA", "primaryBorderColor": "#FF8A1F", "lineColor": "#27D3FF", "secondaryColor": "#1B0D0B", "tertiaryColor": "#100807", "clusterBkg": "#140706", "clusterBorder": "#FFC83D", "edgeLabelBackground": "#241009", "fontFamily": "Segoe UI, Helvetica Neue, Arial, sans-serif"}, "flowchart": {"curve": "basis", "htmlLabels": true, "nodeSpacing": 46, "rankSpacing": 62}}}%%
flowchart TD
    SENS(["Sensor sampling cycle"])
    SENS e01@--> FLAME["Three flame channels"]
    FLAME e02@--> FILTER["Debounce + temporal confirmation<br/>stuck-signal suspicion"]
    FILTER e03@--> FCONF{"Flame event confirmed?"}
    FCONF e04@-->|"Yes"| EVENT["Record fire event<br/>confidence + timestamp"]
    FCONF e05@-->|"No"| WAIT["Continue sampling"]
    SENS e06@--> GAS["Independent gas sensor"]
    GAS e07@--> GASALERT["Gas alarm + SMS cooldown<br/>never starts pump"]
    SENS e08@--> RANGE["Optional ultrasonic range"]
    RANGE e09@--> VALID{"Fresh valid distance?"}
    VALID e10@-->|"Yes"| NAV["Distance available to<br/>manual / assisted navigation"]
    VALID e11@-->|"No"| STOP["Assisted navigation STOP"]
    EVENT e12@--> OP["Operator notification / review"]
    class SENS entry
    class FLAME,FILTER,GAS,RANGE core
    class FCONF,VALID decision
    class EVENT,GASALERT,NAV safe
    class WAIT,STOP danger
    class OP data
    class e01,e02,e03,e06,e08,e12 flowCyan
    class e04,e07,e09,e10 flowGreen
    class e05,e11 flowRed
    e01@{ animation: fast }
    e02@{ animation: fast }
    e03@{ animation: fast }
    e04@{ animation: fast }
    e06@{ animation: fast }
    e07@{ animation: fast }
    e08@{ animation: fast }
    e09@{ animation: fast }
    e10@{ animation: fast }
    e12@{ animation: slow }

    classDef entry fill:#241009,stroke:#FFC83D,stroke-width:2.8px,color:#FFFDF9
    classDef core fill:#1B0D0B,stroke:#FF8A1F,stroke-width:2.4px,color:#FFF3EA
    classDef data fill:#0E2026,stroke:#27D3FF,stroke-width:2.2px,color:#EAFBFF
    classDef decision fill:#34200C,stroke:#FFC83D,stroke-width:2.8px,color:#FFF3D6
    classDef safe fill:#0E2720,stroke:#43E6A0,stroke-width:2.4px,color:#E9FFF5
    classDef danger fill:#32110D,stroke:#FF3B30,stroke-width:2.5px,color:#FFF0EB
    classDef muted fill:#211512,stroke:#C09A8C,stroke-width:1.7px,color:#F4E7DF
    classDef flowCyan stroke:#27D3FF,stroke-width:3.2px,stroke-dasharray:10\,5
    classDef flowCyanSoft stroke:#149DB8,stroke-width:3px,stroke-dasharray:9\,5
    classDef flowOrange stroke:#FF8A1F,stroke-width:3.2px,stroke-dasharray:8\,5
    classDef flowGreen stroke:#43E6A0,stroke-width:3.1px,stroke-dasharray:10\,5
    classDef flowGold stroke:#FFC83D,stroke-width:3.2px,stroke-dasharray:8\,5
    classDef flowRed stroke:#FF3B30,stroke-width:3.2px,stroke-dasharray:7\,5
```

### 4. Command authorization lifecycle

Every remote command passes through validation, the shared Hub and the deterministic safety gate before the acknowledged firmware bridge.

```mermaid
%%{init: {"theme": "base", "themeVariables": {"background": "#080404", "primaryColor": "#241009", "primaryTextColor": "#FFF3EA", "primaryBorderColor": "#FF8A1F", "lineColor": "#27D3FF", "secondaryColor": "#1B0D0B", "tertiaryColor": "#100807", "clusterBkg": "#140706", "clusterBorder": "#FFC83D", "edgeLabelBackground": "#241009", "fontFamily": "Segoe UI, Helvetica Neue, Arial, sans-serif"}, "flowchart": {"curve": "basis", "htmlLabels": true, "nodeSpacing": 46, "rankSpacing": 62}}}%%
flowchart TD
    INPUT(["Command received"])
    INPUT e01@--> SOURCE["Dashboard / Telegram / WhatsApp / MCP"]
    SOURCE e02@--> PARSE["Parse typed command"]
    PARSE e03@--> VALID{"Known command and valid arguments?"}
    VALID e04@-->|"No"| REJECT["Reject with reason<br/>no device write"]
    VALID e05@-->|"Yes"| HUB["Hub records request<br/>source + request ID"]
    HUB e06@--> TELE["Read device telemetry"]
    TELE e07@--> GATE["SafetyGate authorization"]
    GATE e08@--> SAFE{"E-stop clear, faults clear,<br/>telemetry fresh and operation allowed?"}
    SAFE e09@-->|"No"| DENY["Deny / preserve safe state"]
    SAFE e10@-->|"Yes"| SERIAL["Send correlated firmware command"]
    SERIAL e11@--> ACK{"Matching VX_ACK received?"}
    ACK e12@-->|"No"| TIMEOUT["Report timeout / stale link<br/>do not assume success"]
    ACK e13@-->|"Yes"| RESULT["Record acknowledgement + event"]
    class INPUT entry
    class SOURCE,PARSE,HUB,TELE,SERIAL core
    class VALID,SAFE,ACK decision
    class RESULT safe
    class REJECT,DENY,TIMEOUT danger
    class e01,e02,e05,e06,e07,e10,e11 flowCyan
    class e13 flowGreen
    class e04,e09,e12 flowRed
    e01@{ animation: fast }
    e02@{ animation: fast }
    e03@{ animation: fast }
    e05@{ animation: fast }
    e06@{ animation: fast }
    e07@{ animation: fast }
    e08@{ animation: fast }
    e10@{ animation: fast }
    e11@{ animation: fast }
    e13@{ animation: fast }

    classDef entry fill:#241009,stroke:#FFC83D,stroke-width:2.8px,color:#FFFDF9
    classDef core fill:#1B0D0B,stroke:#FF8A1F,stroke-width:2.4px,color:#FFF3EA
    classDef data fill:#0E2026,stroke:#27D3FF,stroke-width:2.2px,color:#EAFBFF
    classDef decision fill:#34200C,stroke:#FFC83D,stroke-width:2.8px,color:#FFF3D6
    classDef safe fill:#0E2720,stroke:#43E6A0,stroke-width:2.4px,color:#E9FFF5
    classDef danger fill:#32110D,stroke:#FF3B30,stroke-width:2.5px,color:#FFF0EB
    classDef muted fill:#211512,stroke:#C09A8C,stroke-width:1.7px,color:#F4E7DF
    classDef flowCyan stroke:#27D3FF,stroke-width:3.2px,stroke-dasharray:10\,5
    classDef flowCyanSoft stroke:#149DB8,stroke-width:3px,stroke-dasharray:9\,5
    classDef flowOrange stroke:#FF8A1F,stroke-width:3.2px,stroke-dasharray:8\,5
    classDef flowGreen stroke:#43E6A0,stroke-width:3.1px,stroke-dasharray:10\,5
    classDef flowGold stroke:#FFC83D,stroke-width:3.2px,stroke-dasharray:8\,5
    classDef flowRed stroke:#FF3B30,stroke-width:3.2px,stroke-dasharray:7\,5
```

### 5. Safety priority and emergency-stop chain

Independent physical protection has priority over software, remote commands and AI output.

```mermaid
%%{init: {"theme": "base", "themeVariables": {"background": "#080404", "primaryColor": "#241009", "primaryTextColor": "#FFF3EA", "primaryBorderColor": "#FF8A1F", "lineColor": "#27D3FF", "secondaryColor": "#1B0D0B", "tertiaryColor": "#100807", "clusterBkg": "#140706", "clusterBorder": "#FFC83D", "edgeLabelBackground": "#241009", "fontFamily": "Segoe UI, Helvetica Neue, Arial, sans-serif"}, "flowchart": {"curve": "basis", "htmlLabels": true, "nodeSpacing": 46, "rankSpacing": 62}}}%%
flowchart TD
    REQUEST(["Any motion / pump / reset request"])
    PHYSICAL["1 · Physical E-stop<br/>removes actuator power"]
    PHYSICAL e01@--> LATCH["2 · Firmware E-stop latch"]
    LATCH e02@--> FAULTS["3 · Critical fault register<br/>motor · watchdog · invalid state"]
    FAULTS e03@--> FRESH["4 · Telemetry freshness + state checks"]
    FRESH e04@--> GATE["5 · Deterministic command gate"]
    REQUEST e05@--> GATE
    GATE e06@--> ALLOW{"All safety conditions satisfied?"}
    ALLOW e07@-->|"Yes"| EXEC["Execute bounded allowed action"]
    ALLOW e08@-->|"No"| SAFE["Keep outputs safe<br/>reject command"]
    ESTOP(["E-stop activation"])
    ESTOP e09@--> CUT["Actuator supply physically disconnected"]
    CUT e10@--> LOG["Latch + record event"]
    LOG e11@--> HUMAN["Human inspection and local reset only"]
    class REQUEST,ESTOP entry
    class PHYSICAL,LATCH,FAULTS,FRESH,GATE core
    class ALLOW decision
    class EXEC safe
    class SAFE,CUT danger
    class LOG,HUMAN data
    class e01,e02,e03,e04,e05,e06 flowGold
    class e07,e09,e10,e11 flowGreen
    class e08 flowRed
    e01@{ animation: fast }
    e02@{ animation: fast }
    e03@{ animation: fast }
    e04@{ animation: fast }
    e05@{ animation: fast }
    e06@{ animation: fast }
    e07@{ animation: fast }
    e09@{ animation: fast }
    e10@{ animation: fast }
    e11@{ animation: slow }

    classDef entry fill:#241009,stroke:#FFC83D,stroke-width:2.8px,color:#FFFDF9
    classDef core fill:#1B0D0B,stroke:#FF8A1F,stroke-width:2.4px,color:#FFF3EA
    classDef data fill:#0E2026,stroke:#27D3FF,stroke-width:2.2px,color:#EAFBFF
    classDef decision fill:#34200C,stroke:#FFC83D,stroke-width:2.8px,color:#FFF3D6
    classDef safe fill:#0E2720,stroke:#43E6A0,stroke-width:2.4px,color:#E9FFF5
    classDef danger fill:#32110D,stroke:#FF3B30,stroke-width:2.5px,color:#FFF0EB
    classDef muted fill:#211512,stroke:#C09A8C,stroke-width:1.7px,color:#F4E7DF
    classDef flowCyan stroke:#27D3FF,stroke-width:3.2px,stroke-dasharray:10\,5
    classDef flowCyanSoft stroke:#149DB8,stroke-width:3px,stroke-dasharray:9\,5
    classDef flowOrange stroke:#FF8A1F,stroke-width:3.2px,stroke-dasharray:8\,5
    classDef flowGreen stroke:#43E6A0,stroke-width:3.1px,stroke-dasharray:10\,5
    classDef flowGold stroke:#FFC83D,stroke-width:3.2px,stroke-dasharray:8\,5
    classDef flowRed stroke:#FF3B30,stroke-width:3.2px,stroke-dasharray:7\,5
```

### 6. Driving modes and fail-safe behavior

Manual and assisted driving are bounded; autonomous mode is explicitly refused in both platform and firmware.

```mermaid
%%{init: {"theme": "base", "themeVariables": {"background": "#080404", "primaryColor": "#241009", "primaryTextColor": "#FFF3EA", "primaryBorderColor": "#FF8A1F", "lineColor": "#27D3FF", "secondaryColor": "#1B0D0B", "tertiaryColor": "#100807", "clusterBkg": "#140706", "clusterBorder": "#FFC83D", "edgeLabelBackground": "#241009", "fontFamily": "Segoe UI, Helvetica Neue, Arial, sans-serif"}, "flowchart": {"curve": "basis", "htmlLabels": true, "nodeSpacing": 46, "rankSpacing": 62}}}%%
flowchart TD
    MODE(["Operator selects drive mode"])
    MODE e01@--> KIND{"Requested mode?"}
    KIND e02@-->|"Manual"| MANUAL["Manual command lease<br/>1.2 s expiry"]
    KIND e03@-->|"Assisted"| RANGE["Read ultrasonic distance + freshness"]
    RANGE e04@--> VALID{"Distance valid and safe?"}
    VALID e05@-->|"Yes"| ASSIST["Allow bounded assisted movement"]
    VALID e06@-->|"No"| STOP["STOP / OBSTACLE state"]
    KIND e07@-->|"Autonomous"| BLOCK["NOT_IMPLEMENTED<br/>request refused"]
    MANUAL e08@--> DEADMAN{"Fresh hold / repeat command?"}
    DEADMAN e09@-->|"Yes"| MOVE["Drive while lease is valid"]
    DEADMAN e10@-->|"No"| STOP
    ASSIST e11@--> MOVE
    MOVE e12@--> RELEASE["Command expires / STOP"]
    class MODE entry
    class KIND,VALID,DEADMAN decision
    class MANUAL,RANGE,ASSIST core
    class MOVE,RELEASE safe
    class STOP,BLOCK danger
    class e01,e02,e03,e04,e08,e11 flowCyan
    class e05,e09,e12 flowGreen
    class e06,e07,e10 flowRed
    e01@{ animation: fast }
    e02@{ animation: fast }
    e03@{ animation: fast }
    e04@{ animation: fast }
    e05@{ animation: fast }
    e08@{ animation: fast }
    e09@{ animation: fast }
    e11@{ animation: fast }
    e12@{ animation: slow }

    classDef entry fill:#241009,stroke:#FFC83D,stroke-width:2.8px,color:#FFFDF9
    classDef core fill:#1B0D0B,stroke:#FF8A1F,stroke-width:2.4px,color:#FFF3EA
    classDef data fill:#0E2026,stroke:#27D3FF,stroke-width:2.2px,color:#EAFBFF
    classDef decision fill:#34200C,stroke:#FFC83D,stroke-width:2.8px,color:#FFF3D6
    classDef safe fill:#0E2720,stroke:#43E6A0,stroke-width:2.4px,color:#E9FFF5
    classDef danger fill:#32110D,stroke:#FF3B30,stroke-width:2.5px,color:#FFF0EB
    classDef muted fill:#211512,stroke:#C09A8C,stroke-width:1.7px,color:#F4E7DF
    classDef flowCyan stroke:#27D3FF,stroke-width:3.2px,stroke-dasharray:10\,5
    classDef flowCyanSoft stroke:#149DB8,stroke-width:3px,stroke-dasharray:9\,5
    classDef flowOrange stroke:#FF8A1F,stroke-width:3.2px,stroke-dasharray:8\,5
    classDef flowGreen stroke:#43E6A0,stroke-width:3.1px,stroke-dasharray:10\,5
    classDef flowGold stroke:#FFC83D,stroke-width:3.2px,stroke-dasharray:8\,5
    classDef flowRed stroke:#FF3B30,stroke-width:3.2px,stroke-dasharray:7\,5
```

### 7. Pump and suppression interlocks

The pump is OFF at boot, reset, watchdog reset, fault and E-stop. Automatic water discharge remains disabled pending validated fire classification and agent compatibility.

```mermaid
%%{init: {"theme": "base", "themeVariables": {"background": "#080404", "primaryColor": "#241009", "primaryTextColor": "#FFF3EA", "primaryBorderColor": "#FF8A1F", "lineColor": "#27D3FF", "secondaryColor": "#1B0D0B", "tertiaryColor": "#100807", "clusterBkg": "#140706", "clusterBorder": "#FFC83D", "edgeLabelBackground": "#241009", "fontFamily": "Segoe UI, Helvetica Neue, Arial, sans-serif"}, "flowchart": {"curve": "basis", "htmlLabels": true, "nodeSpacing": 46, "rankSpacing": 62}}}%%
flowchart TD
    PUMP(["PUMP_ON / supervised test request"])
    PUMP e01@--> STATE["Check E-stop, critical faults,<br/>state and fresh telemetry"]
    STATE e02@--> CLASS{"Confirmed water-safe<br/>class A evidence available?"}
    CLASS e03@-->|"No / unknown"| BLOCK["BLOCK pump request"]
    CLASS e04@-->|"Yes"| TANK{"Tank, battery and temperature<br/>within limits?"}
    TANK e05@-->|"No"| BLOCK
    TANK e06@-->|"Yes"| PULSE["Allow bounded supervised<br/>pump test only"]
    PULSE e07@--> TIMER["Maximum 8 s run"]
    TIMER e08@--> OFF["Pump OFF + 2 s cooldown"]
    OFF e09@--> VERIFY["1.5 s verification window<br/>pump remains OFF"]
    AUTO["Automatic fire suppression"] e10@--> DISABLED["DISABLED until validated model,<br/>agent compatibility and physical tests"]
    class PUMP,AUTO entry
    class STATE,CLASS,TANK decision
    class PULSE,TIMER,OFF,VERIFY core
    class BLOCK,DISABLED danger
    class e01,e02,e04,e06,e07,e08,e09 flowCyan
    class e03,e05,e10 flowRed
    e01@{ animation: fast }
    e02@{ animation: fast }
    e04@{ animation: fast }
    e06@{ animation: fast }
    e07@{ animation: fast }
    e08@{ animation: fast }
    e09@{ animation: slow }

    classDef entry fill:#241009,stroke:#FFC83D,stroke-width:2.8px,color:#FFFDF9
    classDef core fill:#1B0D0B,stroke:#FF8A1F,stroke-width:2.4px,color:#FFF3EA
    classDef data fill:#0E2026,stroke:#27D3FF,stroke-width:2.2px,color:#EAFBFF
    classDef decision fill:#34200C,stroke:#FFC83D,stroke-width:2.8px,color:#FFF3D6
    classDef safe fill:#0E2720,stroke:#43E6A0,stroke-width:2.4px,color:#E9FFF5
    classDef danger fill:#32110D,stroke:#FF3B30,stroke-width:2.5px,color:#FFF0EB
    classDef muted fill:#211512,stroke:#C09A8C,stroke-width:1.7px,color:#F4E7DF
    classDef flowCyan stroke:#27D3FF,stroke-width:3.2px,stroke-dasharray:10\,5
    classDef flowCyanSoft stroke:#149DB8,stroke-width:3px,stroke-dasharray:9\,5
    classDef flowOrange stroke:#FF8A1F,stroke-width:3.2px,stroke-dasharray:8\,5
    classDef flowGreen stroke:#43E6A0,stroke-width:3.1px,stroke-dasharray:10\,5
    classDef flowGold stroke:#FFC83D,stroke-width:3.2px,stroke-dasharray:8\,5
    classDef flowRed stroke:#FF3B30,stroke-width:3.2px,stroke-dasharray:7\,5
```

### 8. AI provider and advisory boundary

Cloud AI may generate text or a non-authoritative visual advisory; typed commands still pass through the Hub and SafetyGate. There is no validated fire-classification model.

```mermaid
%%{init: {"theme": "base", "themeVariables": {"background": "#080404", "primaryColor": "#241009", "primaryTextColor": "#FFF3EA", "primaryBorderColor": "#FF8A1F", "lineColor": "#27D3FF", "secondaryColor": "#1B0D0B", "tertiaryColor": "#100807", "clusterBkg": "#140706", "clusterBorder": "#FFC83D", "edgeLabelBackground": "#241009", "fontFamily": "Segoe UI, Helvetica Neue, Arial, sans-serif"}, "flowchart": {"curve": "basis", "htmlLabels": true, "nodeSpacing": 46, "rankSpacing": 62}}}%%
flowchart TD
    USER(["Operator asks a question / requests image review"])
    USER e01@--> CONFIG["Read server-side provider config"]
    CONFIG e02@--> PRIMARY["Configured primary provider<br/>Gemini when selected"]
    PRIMARY e03@--> RESP{"Valid bounded provider response?"}
    RESP e04@-->|"No / provider error"| FALLBACK["Try configured fallback<br/>e.g. OpenAI"]
    FALLBACK e05@--> SECOND{"Fallback response valid?"}
    SECOND e06@-->|"No"| ERROR["Return explicit provider error"]
    RESP e07@-->|"Yes"| OUTPUT["Bounded text / image advisory"]
    SECOND e08@-->|"Yes"| OUTPUT
    OUTPUT e09@--> INTENT["Optional intent parsing<br/>untrusted model output"]
    INTENT e10@--> HUB["Typed allowlist → Hub → SafetyGate"]
    VISION["Image result"] e11@--> ADVISORY["Advisory only<br/>not fire-class certification"]
    ADVISORY e12@--> HUMAN["Human review / no automatic actuation"]
    class USER entry
    class CONFIG,PRIMARY,FALLBACK,INTENT core
    class RESP,SECOND decision
    class OUTPUT,HUB data
    class ERROR danger
    class VISION,ADVISORY,HUMAN muted
    class e01,e02,e03,e05,e07,e08,e09,e10 flowCyan
    class e04,e11,e12 flowGold
    class e06 flowRed
    e01@{ animation: fast }
    e02@{ animation: fast }
    e03@{ animation: fast }
    e05@{ animation: fast }
    e07@{ animation: fast }
    e08@{ animation: fast }
    e09@{ animation: fast }
    e10@{ animation: fast }
    e11@{ animation: slow }
    e12@{ animation: slow }

    classDef entry fill:#241009,stroke:#FFC83D,stroke-width:2.8px,color:#FFFDF9
    classDef core fill:#1B0D0B,stroke:#FF8A1F,stroke-width:2.4px,color:#FFF3EA
    classDef data fill:#0E2026,stroke:#27D3FF,stroke-width:2.2px,color:#EAFBFF
    classDef decision fill:#34200C,stroke:#FFC83D,stroke-width:2.8px,color:#FFF3D6
    classDef safe fill:#0E2720,stroke:#43E6A0,stroke-width:2.4px,color:#E9FFF5
    classDef danger fill:#32110D,stroke:#FF3B30,stroke-width:2.5px,color:#FFF0EB
    classDef muted fill:#211512,stroke:#C09A8C,stroke-width:1.7px,color:#F4E7DF
    classDef flowCyan stroke:#27D3FF,stroke-width:3.2px,stroke-dasharray:10\,5
    classDef flowCyanSoft stroke:#149DB8,stroke-width:3px,stroke-dasharray:9\,5
    classDef flowOrange stroke:#FF8A1F,stroke-width:3.2px,stroke-dasharray:8\,5
    classDef flowGreen stroke:#43E6A0,stroke-width:3.1px,stroke-dasharray:10\,5
    classDef flowGold stroke:#FFC83D,stroke-width:3.2px,stroke-dasharray:8\,5
    classDef flowRed stroke:#FF3B30,stroke-width:3.2px,stroke-dasharray:7\,5
```

### 9. Camera, recording and archive lifecycle

The platform supports optional network-camera preview/recording, a local SQLite archive, and optional cloud sync. No physical camera or live cloud tenant was verified.

```mermaid
%%{init: {"theme": "base", "themeVariables": {"background": "#080404", "primaryColor": "#241009", "primaryTextColor": "#FFF3EA", "primaryBorderColor": "#FF8A1F", "lineColor": "#27D3FF", "secondaryColor": "#1B0D0B", "tertiaryColor": "#100807", "clusterBkg": "#140706", "clusterBorder": "#FFC83D", "edgeLabelBackground": "#241009", "fontFamily": "Segoe UI, Helvetica Neue, Arial, sans-serif"}, "flowchart": {"curve": "basis", "htmlLabels": true, "nodeSpacing": 46, "rankSpacing": 62}}}%%
flowchart TD
    SOURCE(["Optional RTSP / HTTP camera source"])
    SOURCE e01@--> FFMPEG["FFmpeg preview / recording gateway"]
    FFMPEG e02@--> FRAME["Authenticated latest-frame endpoint"]
    FFMPEG e03@--> VIDEO["Segmented local MP4 recording"]
    FRAME e04@--> DASH["Dashboard live preview"]
    VIDEO e05@--> ARCHIVE["Media index + local archive"]
    TELE["Firmware telemetry / events"] e06@--> DB["SQLite WAL archive"]
    ARCHIVE e07@--> DB
    DB e08@--> OPS{"Authorized archive action?"}
    OPS e09@-->|"Search / export"| EXPORT["Search and export records"]
    OPS e10@-->|"Confirmed delete"| DELETE["Delete selected data + audit"]
    DB e11@-.-> CLOUD["Optional Supabase sync worker"]
    CLOUD e12@--> REMOTE["Remote object / database storage"]
    class SOURCE entry
    class FFMPEG,FRAME,VIDEO core
    class OPS decision
    class DASH,EXPORT safe
    class ARCHIVE,DB,CLOUD,REMOTE data
    class DELETE danger
    class e01,e02,e03,e04,e05,e06,e07,e08 flowCyan
    class e09,e11,e12 flowCyanSoft
    class e10 flowRed
    e01@{ animation: fast }
    e02@{ animation: fast }
    e03@{ animation: fast }
    e04@{ animation: fast }
    e05@{ animation: fast }
    e06@{ animation: fast }
    e07@{ animation: fast }
    e08@{ animation: fast }
    e09@{ animation: fast }
    e11@{ animation: slow }
    e12@{ animation: slow }

    classDef entry fill:#241009,stroke:#FFC83D,stroke-width:2.8px,color:#FFFDF9
    classDef core fill:#1B0D0B,stroke:#FF8A1F,stroke-width:2.4px,color:#FFF3EA
    classDef data fill:#0E2026,stroke:#27D3FF,stroke-width:2.2px,color:#EAFBFF
    classDef decision fill:#34200C,stroke:#FFC83D,stroke-width:2.8px,color:#FFF3D6
    classDef safe fill:#0E2720,stroke:#43E6A0,stroke-width:2.4px,color:#E9FFF5
    classDef danger fill:#32110D,stroke:#FF3B30,stroke-width:2.5px,color:#FFF0EB
    classDef muted fill:#211512,stroke:#C09A8C,stroke-width:1.7px,color:#F4E7DF
    classDef flowCyan stroke:#27D3FF,stroke-width:3.2px,stroke-dasharray:10\,5
    classDef flowCyanSoft stroke:#149DB8,stroke-width:3px,stroke-dasharray:9\,5
    classDef flowOrange stroke:#FF8A1F,stroke-width:3.2px,stroke-dasharray:8\,5
    classDef flowGreen stroke:#43E6A0,stroke-width:3.1px,stroke-dasharray:10\,5
    classDef flowGold stroke:#FFC83D,stroke-width:3.2px,stroke-dasharray:8\,5
    classDef flowRed stroke:#FF3B30,stroke-width:3.2px,stroke-dasharray:7\,5
```

### 10. Telegram, WhatsApp and MCP command routing

Each optional remote integration uses the shared command Hub; authentication or signature checks are not a replacement for the safety gate.

```mermaid
%%{init: {"theme": "base", "themeVariables": {"background": "#080404", "primaryColor": "#241009", "primaryTextColor": "#FFF3EA", "primaryBorderColor": "#FF8A1F", "lineColor": "#27D3FF", "secondaryColor": "#1B0D0B", "tertiaryColor": "#100807", "clusterBkg": "#140706", "clusterBorder": "#FFC83D", "edgeLabelBackground": "#241009", "fontFamily": "Segoe UI, Helvetica Neue, Arial, sans-serif"}, "flowchart": {"curve": "basis", "htmlLabels": true, "nodeSpacing": 46, "rankSpacing": 62}}}%%
flowchart LR
    TG["Telegram update"] e01@--> TGOK{"Chat allowlisted?"}
    TGOK e02@-->|"Yes"| TGPARSE["Parse supported command"]
    TGOK e03@-->|"No"| DENY1["Ignore / deny"]
    WA["WhatsApp webhook"] e04@--> HMAC{"Signature + sender valid?"}
    HMAC e05@-->|"Yes"| WAPARSE["Validate bounded payload"]
    HMAC e06@-->|"No"| DENY2["Reject webhook"]
    MCP["Authenticated MCP session"] e07@--> MCPSCOPE{"Tool enabled and scoped?"}
    MCPSCOPE e08@-->|"Yes"| MCPTOOL["Schema-validated tool call"]
    MCPSCOPE e09@-->|"No"| DENY3["Reject tool call"]
    TGPARSE e10@--> HUB["Shared Hub + SafetyGate"]
    WAPARSE e11@--> HUB
    MCPTOOL e12@--> HUB
    HUB e13@--> DEVICE["Acknowledged device / simulator link"]
    EVENTS["Sensor / fault / status events"] e14@--> ALERT["Queued alert workers"]
    ALERT e15@--> TGOUT["Telegram notification"]
    ALERT e16@--> WAOUT["WhatsApp notification"]
    class TG,WA,MCP entry
    class TGOK,HMAC,MCPSCOPE decision
    class TGPARSE,WAPARSE,MCPTOOL,HUB core
    class DEVICE,ALERT data
    class TGOUT,WAOUT safe
    class DENY1,DENY2,DENY3 danger
    class e01,e04,e07,e10,e11,e12,e13 flowCyan
    class e14,e15,e16 flowGreen
    class e02,e05,e08 flowOrange
    class e03,e06,e09 flowRed
    e01@{ animation: fast }
    e02@{ animation: fast }
    e04@{ animation: fast }
    e05@{ animation: fast }
    e07@{ animation: fast }
    e08@{ animation: fast }
    e10@{ animation: fast }
    e11@{ animation: fast }
    e12@{ animation: fast }
    e13@{ animation: fast }
    e14@{ animation: slow }
    e15@{ animation: fast }
    e16@{ animation: fast }

    classDef entry fill:#241009,stroke:#FFC83D,stroke-width:2.8px,color:#FFFDF9
    classDef core fill:#1B0D0B,stroke:#FF8A1F,stroke-width:2.4px,color:#FFF3EA
    classDef data fill:#0E2026,stroke:#27D3FF,stroke-width:2.2px,color:#EAFBFF
    classDef decision fill:#34200C,stroke:#FFC83D,stroke-width:2.8px,color:#FFF3D6
    classDef safe fill:#0E2720,stroke:#43E6A0,stroke-width:2.4px,color:#E9FFF5
    classDef danger fill:#32110D,stroke:#FF3B30,stroke-width:2.5px,color:#FFF0EB
    classDef muted fill:#211512,stroke:#C09A8C,stroke-width:1.7px,color:#F4E7DF
    classDef flowCyan stroke:#27D3FF,stroke-width:3.2px,stroke-dasharray:10\,5
    classDef flowCyanSoft stroke:#149DB8,stroke-width:3px,stroke-dasharray:9\,5
    classDef flowOrange stroke:#FF8A1F,stroke-width:3.2px,stroke-dasharray:8\,5
    classDef flowGreen stroke:#43E6A0,stroke-width:3.1px,stroke-dasharray:10\,5
    classDef flowGold stroke:#FFC83D,stroke-width:3.2px,stroke-dasharray:8\,5
    classDef flowRed stroke:#FF3B30,stroke-width:3.2px,stroke-dasharray:7\,5
```

### 11. Voice and audio readiness boundary

Browser speech is a dashboard feature. The firmware audio subsystem is a host-tested foundation only; embedded microphone/speaker transport is not implemented.

```mermaid
%%{init: {"theme": "base", "themeVariables": {"background": "#080404", "primaryColor": "#241009", "primaryTextColor": "#FFF3EA", "primaryBorderColor": "#FF8A1F", "lineColor": "#27D3FF", "secondaryColor": "#1B0D0B", "tertiaryColor": "#100807", "clusterBkg": "#140706", "clusterBorder": "#FFC83D", "edgeLabelBackground": "#241009", "fontFamily": "Segoe UI, Helvetica Neue, Arial, sans-serif"}, "flowchart": {"curve": "basis", "htmlLabels": true, "nodeSpacing": 46, "rankSpacing": 62}}}%%
flowchart TD
    OP(["Operator voice input"])
    OP e01@--> BROWSER["Browser microphone capture"]
    BROWSER e02@--> STT["Configured speech-to-text service"]
    STT e03@--> TEXT["Text transcript + language detection"]
    TEXT e04@--> INTENT["Intent parser / typed command"]
    INTENT e05@--> GATE["Hub + deterministic SafetyGate"]
    OP e06@--> EMBED["Embedded ESP32-S3 audio request"]
    EMBED e07@--> BASE["Host-tested PCM buffer / downmix / VAD foundation"]
    BASE e08@--> BLOCK["No I2S/DMA driver, codec, mic, speaker,<br/>wake word or ESP-IDF audio app"]
    BLOCK e09@--> WAIT["Keep embedded voice path disabled"]
    class OP entry
    class BROWSER,STT,TEXT,INTENT core
    class GATE safe
    class EMBED,BASE data
    class BLOCK,WAIT danger
    class e01,e02,e03,e04,e05 flowCyan
    class e06,e07,e08,e09 flowRed
    e01@{ animation: fast }
    e02@{ animation: fast }
    e03@{ animation: fast }
    e04@{ animation: fast }
    e05@{ animation: fast }

    classDef entry fill:#241009,stroke:#FFC83D,stroke-width:2.8px,color:#FFFDF9
    classDef core fill:#1B0D0B,stroke:#FF8A1F,stroke-width:2.4px,color:#FFF3EA
    classDef data fill:#0E2026,stroke:#27D3FF,stroke-width:2.2px,color:#EAFBFF
    classDef decision fill:#34200C,stroke:#FFC83D,stroke-width:2.8px,color:#FFF3D6
    classDef safe fill:#0E2720,stroke:#43E6A0,stroke-width:2.4px,color:#E9FFF5
    classDef danger fill:#32110D,stroke:#FF3B30,stroke-width:2.5px,color:#FFF0EB
    classDef muted fill:#211512,stroke:#C09A8C,stroke-width:1.7px,color:#F4E7DF
    classDef flowCyan stroke:#27D3FF,stroke-width:3.2px,stroke-dasharray:10\,5
    classDef flowCyanSoft stroke:#149DB8,stroke-width:3px,stroke-dasharray:9\,5
    classDef flowOrange stroke:#FF8A1F,stroke-width:3.2px,stroke-dasharray:8\,5
    classDef flowGreen stroke:#43E6A0,stroke-width:3.1px,stroke-dasharray:10\,5
    classDef flowGold stroke:#FFC83D,stroke-width:3.2px,stroke-dasharray:8\,5
    classDef flowRed stroke:#FF3B30,stroke-width:3.2px,stroke-dasharray:7\,5
```

### 12. Board capability and compile matrix

One firmware codebase targets six validated compile profiles. Compile support is not hardware acceptance.

```mermaid
%%{init: {"theme": "base", "themeVariables": {"background": "#080404", "primaryColor": "#241009", "primaryTextColor": "#FFF3EA", "primaryBorderColor": "#FF8A1F", "lineColor": "#27D3FF", "secondaryColor": "#1B0D0B", "tertiaryColor": "#100807", "clusterBkg": "#140706", "clusterBorder": "#FFC83D", "edgeLabelBackground": "#241009", "fontFamily": "Segoe UI, Helvetica Neue, Arial, sans-serif"}, "flowchart": {"curve": "basis", "htmlLabels": true, "nodeSpacing": 46, "rankSpacing": 62}}}%%
flowchart TD
    SOURCE(["Shared firmware source"])
    SOURCE e01@--> REG["Board detection + capability registry"]
    REG e02@--> PROFILE{"Recognized target?"}
    PROFILE e03@-->|"No"| REJECT["Reject unsupported target"]
    PROFILE e04@-->|"Yes"| ADAPTER["Select board adapter + HAL"]
    ADAPTER e05@--> MATRIX["Compile matrix"]
    MATRIX e06@--> S3["ESP32-S3 · FULL"]
    MATRIX e07@--> ESP["ESP32 · FULL"]
    MATRIX e08@--> GIGA["GIGA R1 WiFi · FULL"]
    MATRIX e09@--> MEGA["Mega 2560 · FULL"]
    MATRIX e10@--> UNO["UNO R3 · COMPACT"]
    MATRIX e11@--> NANO["Nano Classic · COMPACT"]
    S3 e12@--> CI["CI compile pass"]
    ESP e13@--> CI
    GIGA e14@--> CI
    MEGA e15@--> CI
    UNO e16@--> CI
    NANO e17@--> CI
    CI e18@--> LIMIT["Physical pin / power / sensor / actuator<br/>acceptance still required"]
    class SOURCE entry
    class REG,ADAPTER core
    class PROFILE decision
    class MATRIX,S3,ESP,GIGA,MEGA,UNO,NANO data
    class CI safe
    class REJECT,LIMIT danger
    class e01,e02,e04,e05,e06,e07,e08,e09,e10,e11 flowCyan
    class e12,e13,e14,e15,e16,e17 flowGreen
    class e18 flowGold
    class e03 flowRed
    e01@{ animation: fast }
    e02@{ animation: fast }
    e04@{ animation: fast }
    e05@{ animation: fast }
    e06@{ animation: fast }
    e07@{ animation: fast }
    e08@{ animation: fast }
    e09@{ animation: fast }
    e10@{ animation: fast }
    e11@{ animation: fast }
    e12@{ animation: fast }
    e13@{ animation: fast }
    e14@{ animation: fast }
    e15@{ animation: fast }
    e16@{ animation: fast }
    e17@{ animation: fast }
    e18@{ animation: slow }

    classDef entry fill:#241009,stroke:#FFC83D,stroke-width:2.8px,color:#FFFDF9
    classDef core fill:#1B0D0B,stroke:#FF8A1F,stroke-width:2.4px,color:#FFF3EA
    classDef data fill:#0E2026,stroke:#27D3FF,stroke-width:2.2px,color:#EAFBFF
    classDef decision fill:#34200C,stroke:#FFC83D,stroke-width:2.8px,color:#FFF3D6
    classDef safe fill:#0E2720,stroke:#43E6A0,stroke-width:2.4px,color:#E9FFF5
    classDef danger fill:#32110D,stroke:#FF3B30,stroke-width:2.5px,color:#FFF0EB
    classDef muted fill:#211512,stroke:#C09A8C,stroke-width:1.7px,color:#F4E7DF
    classDef flowCyan stroke:#27D3FF,stroke-width:3.2px,stroke-dasharray:10\,5
    classDef flowCyanSoft stroke:#149DB8,stroke-width:3px,stroke-dasharray:9\,5
    classDef flowOrange stroke:#FF8A1F,stroke-width:3.2px,stroke-dasharray:8\,5
    classDef flowGreen stroke:#43E6A0,stroke-width:3.1px,stroke-dasharray:10\,5
    classDef flowGold stroke:#FFC83D,stroke-width:3.2px,stroke-dasharray:8\,5
    classDef flowRed stroke:#FF3B30,stroke-width:3.2px,stroke-dasharray:7\,5
```

### 13. Continuous integration verification

The latest main-branch run completed all eight jobs, including six board compile targets, platform tests, firmware host tests and dashboard JavaScript syntax.

```mermaid
%%{init: {"theme": "base", "themeVariables": {"background": "#080404", "primaryColor": "#241009", "primaryTextColor": "#FFF3EA", "primaryBorderColor": "#FF8A1F", "lineColor": "#27D3FF", "secondaryColor": "#1B0D0B", "tertiaryColor": "#100807", "clusterBkg": "#140706", "clusterBorder": "#FFC83D", "edgeLabelBackground": "#241009", "fontFamily": "Segoe UI, Helvetica Neue, Arial, sans-serif"}, "flowchart": {"curve": "basis", "htmlLabels": true, "nodeSpacing": 46, "rankSpacing": 62}}}%%
flowchart TD
    COMMIT(["Commit / pull request"])
    COMMIT e01@--> PY["Python platform unit + HTTP tests"]
    COMMIT e02@--> FW["Firmware host logic tests"]
    COMMIT e03@--> JS["Dashboard JavaScript syntax"]
    COMMIT e04@--> BOARDS["Arduino compile matrix"]
    BOARDS e05@--> S3["ESP32-S3"]
    BOARDS e06@--> ESP["ESP32"]
    BOARDS e07@--> GIGA["GIGA R1 WiFi"]
    BOARDS e08@--> MEGA["Mega 2560"]
    BOARDS e09@--> UNO["UNO R3"]
    BOARDS e10@--> NANO["Nano Classic"]
    PY e11@--> SUMMARY["8 / 8 jobs green<br/>main run #50712953807"]
    FW e12@--> SUMMARY
    JS e13@--> SUMMARY
    S3 e14@--> SUMMARY
    ESP e15@--> SUMMARY
    GIGA e16@--> SUMMARY
    MEGA e17@--> SUMMARY
    UNO e18@--> SUMMARY
    NANO e19@--> SUMMARY
    SUMMARY e20@--> LIMIT["Software verification only<br/>no physical hardware certification"]
    class COMMIT entry
    class PY,FW,JS,BOARDS,S3,ESP,GIGA,MEGA,UNO,NANO core
    class SUMMARY safe
    class LIMIT danger
    class e01,e02,e03,e04,e05,e06,e07,e08,e09,e10 flowCyan
    class e11,e12,e13,e14,e15,e16,e17,e18,e19 flowGreen
    class e20 flowGold
    e01@{ animation: fast }
    e02@{ animation: fast }
    e03@{ animation: fast }
    e04@{ animation: fast }
    e05@{ animation: fast }
    e06@{ animation: fast }
    e07@{ animation: fast }
    e08@{ animation: fast }
    e09@{ animation: fast }
    e10@{ animation: fast }
    e11@{ animation: fast }
    e12@{ animation: fast }
    e13@{ animation: fast }
    e14@{ animation: fast }
    e15@{ animation: fast }
    e16@{ animation: fast }
    e17@{ animation: fast }
    e18@{ animation: fast }
    e19@{ animation: fast }
    e20@{ animation: slow }

    classDef entry fill:#241009,stroke:#FFC83D,stroke-width:2.8px,color:#FFFDF9
    classDef core fill:#1B0D0B,stroke:#FF8A1F,stroke-width:2.4px,color:#FFF3EA
    classDef data fill:#0E2026,stroke:#27D3FF,stroke-width:2.2px,color:#EAFBFF
    classDef decision fill:#34200C,stroke:#FFC83D,stroke-width:2.8px,color:#FFF3D6
    classDef safe fill:#0E2720,stroke:#43E6A0,stroke-width:2.4px,color:#E9FFF5
    classDef danger fill:#32110D,stroke:#FF3B30,stroke-width:2.5px,color:#FFF0EB
    classDef muted fill:#211512,stroke:#C09A8C,stroke-width:1.7px,color:#F4E7DF
    classDef flowCyan stroke:#27D3FF,stroke-width:3.2px,stroke-dasharray:10\,5
    classDef flowCyanSoft stroke:#149DB8,stroke-width:3px,stroke-dasharray:9\,5
    classDef flowOrange stroke:#FF8A1F,stroke-width:3.2px,stroke-dasharray:8\,5
    classDef flowGreen stroke:#43E6A0,stroke-width:3.1px,stroke-dasharray:10\,5
    classDef flowGold stroke:#FFC83D,stroke-width:3.2px,stroke-dasharray:8\,5
    classDef flowRed stroke:#FF3B30,stroke-width:3.2px,stroke-dasharray:7\,5
```

<p align="center"><img src="assets/headers/ai-vision.svg" alt="AI vision concept" width="100%"></p>

### AI vision and mission artwork

<table align="center"><tr>
  <td align="center"><img src="assets/ai-vision.svg" alt="AI vision concept illustration" width="100%"><sub>Concept/reference art only — not live camera detection or proof of automatic suppression.</sub></td>
  <td align="center"><img src="assets/mission-map.svg" alt="Mission map illustration" width="100%"><sub>Mission UI concept — not a live robot map.</sub></td>
</tr></table>

<p align="center"><img src="assets/car-scene.svg" alt="VYRON-X car scene concept" width="100%"></p>
<p align="center"><sub>Concept/reference art only — not footage of live fire detection or automatic suppression.</sub></p>

## Getting started

<p align="center"><img src="assets/headers/setup.svg" alt="Setup" width="100%"></p>

### 1. Firmware toolchain

1. Install Arduino IDE 2.x or Arduino CLI.
2. Install the required board core for the target: `esp32:esp32` 4.0.0, `arduino:avr` 1.8.8, or `arduino:mbed_giga` 4.6.0.
3. Install `Servo` 1.3.0 for AVR and GIGA targets (ESP32 uses LEDC in this firmware).
4. Open `VYRON_X_Fire_Fighting_Car/VYRON_X_Fire_Fighting_Car.ino`.
5. Select the exact board and compile before connecting actuators.

Board setup: [`BOARD_SETUP.md`](VYRON_X_Fire_Fighting_Car/docs/BOARD_SETUP.md) · [`FIRMWARE_SETUP.md`](VYRON_X_Fire_Fighting_Car/docs/FIRMWARE_SETUP.md) · [`BUILD_GUIDE.md`](VYRON_X_Fire_Fighting_Car/docs/BUILD_GUIDE.md).

### 2. Python dashboard / command platform

The platform uses the Python standard library for its core command service. Optional camera, AI, messaging and cloud features require their relevant external tools / accounts.

```bash
cd platform
python3 -m vyron.server --port 8080
```

For a hardware serial connection (after wiring and safety checks), use the documented serial option:

```bash
python3 -m vyron.server --port 8080 --serial /dev/ttyUSB0
```

Run platform tests:

```bash
cd platform
bash ./run_tests.sh
```

Run firmware host tests:

```bash
bash VYRON_X_Fire_Fighting_Car/tests/host/run_tests.sh
```

### 3. Environment configuration

Copy the root example file and fill only the credentials for integrations you actually enable:

```bash
cp .env.example .env
```

PowerShell:

```powershell
Copy-Item .env.example .env
```

Never commit `.env`. Keep API keys, dashboard tokens, Telegram tokens, WhatsApp credentials, database secrets and Wi-Fi credentials out of source code, screenshots, issue reports and logs. `.env.example` must contain placeholders only. Rotate any credential that has ever been exposed.

### 4. Basic serial console

Serial speed: **115200 baud**.

| Key | Action |
|---|---|
| `w` / `a` / `s` / `d` | Forward / left / back / right (1.2 s command lease) |
| `x` | Stop |
| `e` | Emergency stop |
| `r` | Reset after stop or fault (local checks still apply) |
| `p` | Bounded supervised pump test (1.5 s) |
| `c` | Sensor polarity check |
| `i` | Diagnostics and capability table |
| `m` | Toggle MANUAL / ASSISTED; AUTONOMOUS is refused |
| `t` | Status |
| `v` | Event log |
| `h` | Help |

Bridge commands use `VX_ACK <id> OK|ERR <detail>` responses. Actuator requests require fresh connected telemetry; safe STOP, E-stop and pump-off remain available when the link is stale.

## Safety model

<p align="center"><img src="assets/headers/safety.svg" alt="Safety" width="100%"></p>

Safety priority is:

1. **Physical E-stop:** independent actuator-power removal.
2. **Firmware E-stop latch:** debounced, latched and reset only after the switch is released.
3. **Critical faults:** motor, watchdog, invalid state and pump-related safety faults.
4. **State / telemetry gates:** disconnected or stale telemetry blocks actuation and remote reset.
5. **Typed command allowlist and deterministic SafetyGate:** model or user requests cannot bypass these controls.

Important operating limits:

- Pump relay output is configured first and forced OFF.
- Pump operation is bounded to at most 8 seconds, followed by a 2-second cooldown; the manual test pulse is 1.5 seconds.
- The pump is OFF at boot, reset, watchdog reset, fault and E-stop.
- Low tank, low battery (when configured), excessive controller temperature, unknown fire class or a non-water-safe class blocks the pump request.
- Automatic water discharge is disabled. No validated fire classifier or extinguisher-agent compatibility evidence exists.
- Manual movement commands expire after 1.2 seconds unless refreshed.
- Assisted mode stops when ultrasonic distance is missing, invalid or stale.
- Autonomous movement is refused by both firmware and platform.
- Never drive motors, pumps or relay coils directly from a GPIO.

Read [`SAFETY.md`](VYRON_X_Fire_Fighting_Car/docs/SAFETY.md), [`HARDWARE_REQUIREMENTS.md`](VYRON_X_Fire_Fighting_Car/docs/HARDWARE_REQUIREMENTS.md) and [`WIRING_GUIDE.md`](VYRON_X_Fire_Fighting_Car/docs/WIRING_GUIDE.md) before connecting hardware.

<p align="center"><img src="assets/extinguish-fx.svg" alt="Extinguishing visual effect concept" width="90%"></p>
<p align="center"><sub>Extinguishing visual effect is concept artwork; automatic discharge is not enabled.</sub></p>

## AI, camera, voice and cloud — capability boundaries

<p align="center"><img src="assets/headers/ai-vision.svg" alt="AI vision" width="100%"></p>

| Subsystem | Implemented evidence | Not yet established |
|---|---|---|
| Cloud text AI | OpenAI / Gemini provider clients, bounded response parsing, provider failover paths and mocked regression tests | Live provider credentials, quota / rate behavior and operational monitoring |
| Visual advisory | Optional camera image analysis through configured provider | A trained, evaluated fire/smoke classification model; advisory output must never trigger suppression |
| Camera | RTSP/HTTP preview, FFmpeg recording path and authenticated media endpoints | Physical camera installation and hardware-level verification |
| Archive | Local SQLite WAL, search / export / confirmed delete and media indexing | Tested disaster recovery and live cloud restore |
| Supabase | Optional data/media sync worker | Live project permissions, RLS, credentials, retry, offline recovery and restore test |
| Telegram / WhatsApp | Allowlisted command paths, signature checks and queued alert code | Live provider account delivery and webhook operations |
| Browser speech | Dashboard browser recording / transcription and text intent path | Comprehensive language coverage, live provider behavior and streaming barge-in |
| Embedded audio | Host-tested PCM buffer, downmix, energy VAD and fail-closed session foundation | ESP32-S3 microphone / codec / speaker selection, I2S/DMA driver, wake-word model, transport and physical audio validation |
| Phone calls | SIM800L AT/SMS and incoming-call control foundations | Validated modem audio gateway and outgoing spoken emergency calls; those calls remain disabled |

<p align="center"><img src="assets/telemetry.svg" alt="Telemetry artwork" width="100%"></p>
<p align="center"><sub>Telemetry panel is illustrative. Live readings are shown by the running dashboard, not this static asset.</sub></p>

## Verification

<p align="center"><img src="assets/headers/usage.svg" alt="Verification and usage" width="100%"></p>

### Latest repository CI snapshot

- **Main run:** [#50977374368](https://github.com/shajeduzzamanenan992008inc/VYRON-X-AI-Powered-Fire-Fighting-Car/actions/runs/50977374368) on PR #23 merge `57ba27f` — success; CodeQL Advanced also passed on the same commit.
- Jobs include Python platform tests, firmware host logic tests, dashboard JavaScript syntax and six Arduino board compile targets.
- Local final checks: **383 platform tests**, **305 firmware host checks**, **312 ESP-IDF host checks**, **6/6 Arduino builds** and **ESP-IDF v5.5.1 esp32s3 app build** pass. Bandit and Semgrep report 0 findings; Gitleaks worktree scan is clean.
- **Public pre-release:** [`v0.1.0-experimental`](https://github.com/shajeduzzamanenan992008inc/VYRON-X-AI-Powered-Fire-Fighting-Car/releases/tag/v0.1.0-experimental) is an experimental software prototype. It is **not** production-ready; physical hardware and live services are untested. See `FINAL_RELEASE_READINESS_REPORT.md`.

### What these results do not prove

- They do not verify the electrical wiring, pin polarity, motor stall response, pump flow, servo load, modem RF/audio, camera, codec, battery or physical E-stop.
- They do not prove autonomous driving, fire classification, automatic suppression or life-safety performance.
- They do not verify live AI providers, Supabase/RLS/restore, Telegram, WhatsApp or SIM800L carrier delivery.
- They do not certify deployment security or production readiness.

### Current project readiness assessment

| Measure | Final reported value |
|---|---:|
| Software implementation and automated verification | **96 / 100** |
| Physical hardware acceptance performed | **0%** |
| Live external-service acceptance | **0%** |
| Overall production readiness | **24 / 100 — Not ready** |

These are conservative weighted evidence scores, not a claim that the project is complete. See [`FINAL_PROJECT_COMPLETION_REPORT.md`](FINAL_PROJECT_COMPLETION_REPORT.md), [`FINAL_RELEASE_READINESS_REPORT.md`](FINAL_RELEASE_READINESS_REPORT.md), [`FINAL_BLOCKER_REGISTER.md`](FINAL_BLOCKER_REGISTER.md) and [`PHASE_11_FEATURE_COMPLETION_MATRIX.md`](docs/PHASE_11_FEATURE_COMPLETION_MATRIX.md).

## Roadmap and remaining work

<p align="center"><img src="assets/headers/roadmap.svg" alt="Roadmap" width="100%"></p>

1. **Physical acceptance:** verify exact board revisions, pin maps, supply rails, fuses, E-stop power removal, motor behavior, sensor polarity, servo and pump electrical limits.
2. **Fire perception:** obtain properly licensed model weights and evaluation data; measure precision, recall, F1 and false-positive / false-negative behavior before any safety decision.
3. **Suppression validation:** verify fire class and agent compatibility, flow/current feedback, tank sensing and supervised bench tests. Keep automatic discharge disabled until independently accepted.
4. **Embedded voice:** select ESP32-S3 microphone / codec / speaker hardware and build a real ESP-IDF I2S/DMA/audio transport with authorization and fail-safe behavior.
5. **Live integrations:** test provider credentials, camera, Supabase/RLS, backups, restore, Telegram, WhatsApp and SIM800L in isolated staging environments.
6. **Production hardening:** deployment TLS, device identity, secret rotation, monitoring, recovery and independent security / safety review.

## Asset pack

<p align="center"><img src="assets/headers/features.svg" alt="VYRON-X asset pack" width="100%"></p>

The supplied visual pack is included under `assets/`: animated identity, static fallbacks, concept illustrations, headers, board artwork, social preview, icons, dividers and footer.

### Main visual gallery

<table align="center">
<tr>
<td align="center"><img src="assets/logo-vx.svg" alt="VYRON-X animated emblem" width="180"><br><sub>Animated emblem</sub></td>
<td align="center"><img src="assets/logo.svg" alt="VYRON-X animated logo" width="180"><br><sub>Animated logo</sub></td>
<td align="center"><img src="assets/logo-wordmark.svg" alt="VYRON-X wordmark" width="260"><br><sub>Wordmark</sub></td>
</tr>
<tr>
<td colspan="3" align="center"><img src="assets/intro-boot.svg" alt="VYRON-X boot screen illustration" width="100%"><br><sub>Boot / intro artwork — decorative only</sub></td>
</tr>
<tr>
<td align="center"><img src="assets/ai-vision.svg" alt="AI vision concept" width="100%"><br><sub>Concept/reference art — not live camera detection or proof of automatic suppression</sub></td>
<td align="center"><img src="assets/mission-map.svg" alt="Mission map concept" width="100%"><br><sub>Mission map concept</sub></td>
<td align="center"><img src="assets/telemetry.svg" alt="Telemetry concept" width="100%"><br><sub>Telemetry concept</sub></td>
</tr>
</table>

### Board illustration strip

<p align="center"><img src="assets/hardware-row.svg" alt="Generic maker board illustration strip" width="100%"></p>
<p align="center"><sub>Generic board illustrations only. Verified VYRON-X targets remain the six-board matrix above.</sub></p>

### Complete asset inventory

#### `assets/badges/`

- [`arduino.svg`](assets/badges/arduino.svg)
- [`esp32.svg`](assets/badges/esp32.svg)
- [`esp8266.svg`](assets/badges/esp8266.svg)
- [`microbit.svg`](assets/badges/microbit.svg)
- [`raspberry-pi-pico.svg`](assets/badges/raspberry-pi-pico.svg)
- [`raspberry-pi.svg`](assets/badges/raspberry-pi.svg)
- [`stm32.svg`](assets/badges/stm32.svg)

#### `assets/headers/`

- [`ai-vision.svg`](assets/headers/ai-vision.svg)
- [`arduino.svg`](assets/headers/arduino.svg)
- [`esp32.svg`](assets/headers/esp32.svg)
- [`esp8266.svg`](assets/headers/esp8266.svg)
- [`features.svg`](assets/headers/features.svg)
- [`hardware.svg`](assets/headers/hardware.svg)
- [`how-it-works.svg`](assets/headers/how-it-works.svg)
- [`license.svg`](assets/headers/license.svg)
- [`microbit.svg`](assets/headers/microbit.svg)
- [`raspberry-pi-pico.svg`](assets/headers/raspberry-pi-pico.svg)
- [`raspberry-pi.svg`](assets/headers/raspberry-pi.svg)
- [`roadmap.svg`](assets/headers/roadmap.svg)
- [`safety.svg`](assets/headers/safety.svg)
- [`setup.svg`](assets/headers/setup.svg)
- [`stm32.svg`](assets/headers/stm32.svg)
- [`usage.svg`](assets/headers/usage.svg)
- [`wiring.svg`](assets/headers/wiring.svg)

#### `assets/png/`

- [`arduino.png`](assets/png/arduino.png)
- [`esp32.png`](assets/png/esp32.png)
- [`esp8266.png`](assets/png/esp8266.png)
- [`microbit.png`](assets/png/microbit.png)
- [`raspberry-pi-pico.png`](assets/png/raspberry-pi-pico.png)
- [`raspberry-pi.png`](assets/png/raspberry-pi.png)
- [`stm32.png`](assets/png/stm32.png)

#### Root assets

- [`README-usage.md`](assets/README-usage.md)
- [`ai-vision.png`](assets/ai-vision.png)
- [`ai-vision.svg`](assets/ai-vision.svg)
- [`apple-touch-icon.png`](assets/apple-touch-icon.png)
- [`architecture.svg`](assets/architecture.svg)
- [`badges.svg`](assets/badges.svg)
- [`banner.png`](assets/banner.png)
- [`banner.svg`](assets/banner.svg)
- [`car-scene.png`](assets/car-scene.png)
- [`car-scene.svg`](assets/car-scene.svg)
- [`divider-pulse.svg`](assets/divider-pulse.svg)
- [`divider.svg`](assets/divider.svg)
- [`extinguish-fx.png`](assets/extinguish-fx.png)
- [`extinguish-fx.svg`](assets/extinguish-fx.svg)
- [`favicon-16.png`](assets/favicon-16.png)
- [`favicon-32.png`](assets/favicon-32.png)
- [`favicon-48.png`](assets/favicon-48.png)
- [`favicon.ico`](assets/favicon.ico)
- [`favicon.svg`](assets/favicon.svg)
- [`features.svg`](assets/features.svg)
- [`footer.svg`](assets/footer.svg)
- [`hardware-row.svg`](assets/hardware-row.svg)
- [`icon-192.png`](assets/icon-192.png)
- [`icon-512.png`](assets/icon-512.png)
- [`intro-boot.png`](assets/intro-boot.png)
- [`intro-boot.svg`](assets/intro-boot.svg)
- [`logo-vx.png`](assets/logo-vx.png)
- [`logo-vx.svg`](assets/logo-vx.svg)
- [`logo-wordmark.png`](assets/logo-wordmark.png)
- [`logo-wordmark.svg`](assets/logo-wordmark.svg)
- [`logo.png`](assets/logo.png)
- [`logo.svg`](assets/logo.svg)
- [`mission-map.png`](assets/mission-map.png)
- [`mission-map.svg`](assets/mission-map.svg)
- [`social-preview.png`](assets/social-preview.png)
- [`social-preview.svg`](assets/social-preview.svg)
- [`telemetry.svg`](assets/telemetry.svg)
- [`typing.svg`](assets/typing.svg)

#### `assets/wide/`

- [`arduino.svg`](assets/wide/arduino.svg)
- [`esp32.svg`](assets/wide/esp32.svg)
- [`esp8266.svg`](assets/wide/esp8266.svg)
- [`microbit.svg`](assets/wide/microbit.svg)
- [`raspberry-pi-pico.svg`](assets/wide/raspberry-pi-pico.svg)
- [`raspberry-pi.svg`](assets/wide/raspberry-pi.svg)
- [`stm32.svg`](assets/wide/stm32.svg)

For path guidance and attribution notes, see [`assets/README-usage.md`](assets/README-usage.md). The root manifest [`ASSET-MANIFEST.json`](ASSET-MANIFEST.json) records the bundled asset paths, byte sizes and SHA-256 hashes. The uploaded archive contained 76 files; all are retained in this pack.

## Documentation

- [`platform/README.md`](platform/README.md) — command platform, dashboard, protocols and optional integrations.
- [`VYRON_X_Fire_Fighting_Car/docs/UNIVERSAL_ARCHITECTURE.md`](VYRON_X_Fire_Fighting_Car/docs/UNIVERSAL_ARCHITECTURE.md) — firmware architecture.
- [`VYRON_X_Fire_Fighting_Car/docs/FEATURE_MATRIX.md`](VYRON_X_Fire_Fighting_Car/docs/FEATURE_MATRIX.md) — detailed feature status.
- [`VYRON_X_Fire_Fighting_Car/docs/PIN_MAPPING.md`](VYRON_X_Fire_Fighting_Car/docs/PIN_MAPPING.md) — board pin assignments.
- [`VYRON_X_Fire_Fighting_Car/docs/COMPONENTS.md`](VYRON_X_Fire_Fighting_Car/docs/COMPONENTS.md) — component list.
- [`VYRON_X_Fire_Fighting_Car/docs/TESTING.md`](VYRON_X_Fire_Fighting_Car/docs/TESTING.md) — test and bench procedures.
- [`VYRON_X_Fire_Fighting_Car/docs/TROUBLESHOOTING.md`](VYRON_X_Fire_Fighting_Car/docs/TROUBLESHOOTING.md) — troubleshooting.
- [`docs/THIRD_PARTY_NOTICES.md`](docs/THIRD_PARTY_NOTICES.md) — third-party notices.

## License and attribution

This repository uses the **VYRON-X Public Attribution Non-Commercial License v1.1** (`LicenseRef-VYRON-X-PANC-1.1`). It permits covered use only for a Non-Commercial Purpose under the complete license. Commercial manufacturing, business deployment, monetization, resale and commercial advantage require prior written permission. AI/ML training and model improvement using covered materials require prior written permission. It is source-available and non-commercial; it is **not an OSI-approved Open Source license**.

Read [`LICENSE`](LICENSE) before copying, modifying, building, deploying or redistributing. Third-party libraries, board packages, hardware, external services, credentials, telemetry, recordings and operator data may be governed by their own terms.

## Credits

<div align="center">
  <img src="assets/footer.svg" alt="VYRON-X creator footer artwork" width="100%">
  <p><b>Founder &amp; Builder:</b> Shajeduzzaman Enan</p>
  <p><b>Project:</b> VYRON-X — AI-Powered Fire Fighting Car</p>
  <p><a href="https://github.com/shajeduzzamanenan992008inc/VYRON-X-AI-Powered-Fire-Fighting-Car">GitHub repository</a></p>
  <a href="#readme-top"><b>↑ Back to top</b></a>
</div>

---

<p align="center"><sub>VYRON-X · UNIVERSAL FIRMWARE · AI ADVISORY · SAFETY-FIRST ENGINEERING · HUMAN SUPERVISION</sub></p>
