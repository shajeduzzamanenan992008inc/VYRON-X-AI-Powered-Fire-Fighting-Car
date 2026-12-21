# Phase 10 Dependency Map

## Runtime paths

```text
Dashboard / Telegram / WhatsApp / platform MCP / text voice query
                              |
                              v
                 Python platform HTTP services
                              |
                     Hub + SafetyGate
                              |
                    acknowledged serial link
                              |
                              v
       Arduino sketch -> CommandGate -> state/safety controllers
                              |
                 board adapter + HAL + GPIO/UART
                 /            |              \
             sensors       motors          pump/servo
```

The platform side also connects optional camera preview/recording, AI provider,
SQLite archive/export and a background Supabase synchronization worker.
Telegram and WhatsApp use platform service adapters and configured secrets;
their commands do not bypass Hub/SafetyGate. SIM800L is a firmware UART/AT
state machine and is not an AI audio gateway.

The platform MCP service is implemented in Python and uses the existing
authenticated session and Hub/SafetyGate command path. The XiaoZhi-derived C++
MCP files under `VYRON_X_Fire_Fighting_Car/src/mcp` depend on XiaoZhi
`Application`, `Board`, display, settings, network and ESP-IDF APIs. They have
no callers in the Arduino sketch and no ESP-IDF project in this repository.
They are excluded from Arduino builds and are not an operational integration.

## Build and external dependencies

| Component | Required dependency | Current availability / boundary |
|---|---|---|
| Arduino firmware | Arduino CLI, ESP32 4.0.0, Arduino AVR 1.8.8, Arduino mbed GIGA 4.6.0; Servo 1.3.0 where used | Installed locally for compile verification; no physical boards |
| Firmware host tests | C++11-compatible `g++` | Available locally; host logic only |
| Python platform | Python standard library | No pip dependency manifest or runtime package installation required |
| Dashboard | Browser JavaScript/CSS/HTML; Node.js for syntax validation | Node syntax check available; no live browser/device acceptance |
| Optional camera/media | Network camera URL, FFmpeg and operator permission | No camera or media hardware; preview/recording does not detect fires |
| Cloud archive | SQLite locally; optional Supabase project, key and policies | Local logic tested; no configured live project |
| AI and messaging | Provider API credentials, Telegram bot, official WhatsApp API/webhook | No live credentials/services verified |
| SIM800L | Modem, antenna, SIM, carrier service and separate power supply | Host simulation only; no modem or verified audio route |
| Embedded XiaoZhi MCP | ESP-IDF v6.0.1+, XiaoZhi application/board framework and compatible board components | Source references only; no `idf_component.yml`, `CMakeLists.txt`, `sdkconfig` or ESP-IDF application integration |
| Fire vision | Licensed model weights, versioned dataset and evaluation harness | No model weights/dataset present |
| GitHub Actions | Account with Actions spending enabled | Latest run blocked before runner assignment by billing/spending admission |

## Safety and authorization boundaries

- All platform actuator commands must enter through Hub and deterministic
  SafetyGate; AI/voice text interpretation is not physical authority.
- Firmware validates serial bridge commands and retains E-stop, actuator
  bounds, fault latching and communication freshness checks.
- Autonomous motion and automatic water discharge remain unavailable.
- Embedded MCP `user_only` is a visibility annotation, not an identity source.
  Phase 10 changes require a trusted transport authorization flag and default
  to denial. No transport exists to set that flag today.
- Embedded MCP API keys are stored in NVS by the source implementation; NVS
  encryption is not configured or verified in this repository. Do not treat
  this path as production secret storage.
- HTTPS is required for remote dashboard/cloud deployment; the embedded ESP32
  dashboard does not provide TLS and is limited to a trusted isolated WLAN.

## Verification dependencies and remaining gates

- Phase 10 platform tests passed (241), firmware host tests passed (295
  checks), dashboard JavaScript syntax passed, and all six documented board
  FQBNs compiled sequentially. Results are compile/host evidence only.
- At Phase 10 report time, the latest GitHub Actions attempt was blocked before
  runner startup by account billing/spending admission. The later Run #75
  attempt 2 on the Phase 10 merge commit completed successfully across all
  eight jobs; see `PHASE_11_INITIAL_AUDIT.md` for current reconciliation.
- Perform hardware acceptance only after the exact board, sensor/actuator
  models, pinout, power ratings and physical emergency-stop circuit are
  recorded.
- Test live cloud/AI/messaging/modem paths only with separately provisioned
  test credentials and redacted logs.
