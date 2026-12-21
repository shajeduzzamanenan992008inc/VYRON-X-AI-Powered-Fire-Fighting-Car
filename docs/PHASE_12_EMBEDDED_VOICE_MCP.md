# Phase 12 Embedded Voice and MCP

## Status summary

| Area | Status | Evidence |
|---|---|---|
| Hardware-independent audio core | COMPLETE (host tests) | `firmware/esp-idf/components/vyron_core` — 312 checks, 0 failures |
| Embedded MCP bridge core (auth, sessions, tools, replay, rate limits, SafetyGate) | COMPLETE (host tests) | Same host suite; parity tested against Python MCP |
| I2S driver / UART firmware bridge / HTTPS MCP adapters | PARTIAL — code present, ESP-IDF build NOT VERIFIED | `firmware/esp-idf/components/vyron_esp` |
| Physical microphone capture / speaker playback | NOT VERIFIED | No board or codec hardware in this workspace |
| Wake word, Opus encode/decode, voice streaming | NOT IMPLEMENTED | Interfaces only; capture task stops at VAD |
| Arduino firmware path | Unchanged and isolated | `firmware/esp-idf` is never included by the Arduino sketch |

## Architecture

```
Microphone (I2S) -> vyron_core audio (ring buffer, chunker, VAD, session)
                                  |
Voice board MCP clients --HTTPS(TLS1.2+)--> HttpsMcpServer -> McpBridge
                                  |                               |
                                  |                  embedded SafetyGate mirror
                                  |                               |
                                  +--> CommandSink -----> SerialBridgeSink
                                                                  |
                                                        UART !<id> commands
                                                                  |
                                              Arduino firmware CommandGate/SafetyManager
                                                                  |
                                                        final physical authority
```

- The ESP32-S3 device runs an authenticated MCP **server** (`POST /mcp`, JSON-RPC
  2.0, protocol `2024-11-05`) over TLS using `esp_https_server`.
- The Python platform MCP remains the authoritative network-facing server. The
  embedded bridge implements the shared tool subset and the same safety rules;
  parity is checked by `platform/tests/test_phase12_mcp_parity.py`.
- Commands are forwarded only after the embedded SafetyGate allows them. The
  Arduino firmware then re-validates and owns the final physical decision.
- Telemetry freshness: `SerialBridgeSink` marks telemetry disconnected when no
  `T=` line arrived within 5 s; the SafetyGate then refuses all actuation
  except safe stops.

## Hardware selection (criteria, not invented wiring)

No exact board, codec or pin assignment is claimed. Choose hardware and enter
the real pins in `idf.py menuconfig` (`VYRON_*` Kconfig options). The profile
refuses to start while any required pin stays at `-1`.

| Signal group | Requirement | Example compatible parts (selection criteria, not verified) |
|---|---|---|
| Microphone input | I2S digital MEMS or codec ADC input, 16 kHz mono, 16-bit | I2S MEMS microphone such as INMP441/ICS-43434 class, or codec with ADC input (e.g. ES8311) |
| Speaker output | I2S amplifier or codec DAC, 16 kHz, 16-bit | I2S amplifier such as MAX98357A class, or codec + amplifier |
| I2S controllers | Separate RX and TX controllers (the driver refuses the same port) | ESP32-S3 has two I2S controllers |
| UART bridge | 3.3 V TTL UART TX/RX to the VYRON-X firmware board, common ground | Existing firmware serial bridge at 115200 baud |
| Power | Stable 3.3 V rail for codec/mic; amplifier supply sized for speaker; common ground | Measure with scope before connecting actuators |

### Wiring specification (signal-level)

| Source signal | Destination | Notes |
|---|---|---|
| Mic BCLK (GPIO from Kconfig) | Microphone/codec BCLK/SCK | Short trace |
| Mic WS/LRCLK | Microphone/codec WS/LRCLK | Frame clock |
| Mic SDIN | Microphone/codec data out | ESP32 input |
| Speaker BCLK / WS / DOUT | Amplifier/codec BCLK / LRC / DIN | ESP32 output |
| UART TX GPIO | Firmware UART RX | 3.3 V TTL, common ground |
| UART RX GPIO | Firmware UART TX | 3.3 V TTL |

Pin numbers must be copied from the selected ESP32-S3 board schematic. None
are pre-filled in the repository.

## Firmware serial command mapping

The existing firmware bridge accepts (`VYRON_X_Fire_Fighting_Car.ino`):

| MCP command | Firmware line |
|---|---|
| `motion.forward/backward/left/right` | `!<id> DRIVE FORWARD|BACKWARD|LEFT|RIGHT <speed>` |
| `motion.stop` | `!<id> STOP` |
| `safety.estop` / `safety.reset` | `!<id> ESTOP` / `!<id> RESET` |
| `pump.on` / `pump.off` | `!<id> PUMP_ON` / `!<id> PUMP_OFF` |
| `nozzle.set` | `!<id> NOZZLE_SET <angle>` |
| `mode.set` | `!<id> MODE MANUAL|ASSISTED|AUTONOMOUS` |
| `system.diagnostics` | `!<id> DIAGNOSTICS` |

Each command waits for `VX_ACK <id> OK|ERR <detail>`; a 1.5 s timeout reports
`ACK_TIMEOUT` without claiming success.

## MCP protocol contract

`firmware/esp-idf/mcp_contract.json` defines:

- Protocol version `2024-11-05` (same as `platform/vyron/mcp.py`).
- Shared tools: `vehicle.get_status`, `vehicle.get_health`, `sensors.get_all`,
  `vehicle.submit_command`.
- All 12 command types and argument limits (speed 0..100 default 60, nozzle
  50..110, modes manual/assisted/autonomous, pump class A, battery 10.5 V,
  temperature 70 °C).
- Session TTL 1800 s, rate limits (control 30/min, read 120/min, voice
  10/min), replay cache 8192.

Transport decoding rule: nested `vehicle.submit_command` `args` values are
flattened to `args.speed`, `args.angle`, `args.mode` before calling the core.

## Build instructions

### Host tests (verified in Phase 12)

```bash
bash firmware/esp-idf/host_tests/run_tests.sh
# Expected: 312 checks, 0 failure(s)
```

### ESP-IDF build (procedure; NOT executed in Phase 12)

```bash
# Requires ESP-IDF 5.x on the build machine.
cd firmware/esp-idf
idf.py set-target esp32s3
idf.py menuconfig   # VYRON_* pins, codec, Wi-Fi, device token, TLS cert/key
idf.py build
idf.py flash monitor
```

The build was not executed because ESP-IDF is not installed in the Phase 12
workspace. CI compiles only the Arduino targets and runs the ESP-IDF core host
tests.

### Arduino build (unchanged)

```bash
arduino-cli compile --fqbn esp32:esp32:esp32s3 VYRON_X_Fire_Fighting_Car
```

The Arduino sketch does not reference `firmware/esp-idf`; the parity test
enforces this isolation.

## Licensing and attribution

Reference architecture ideas come from the XiaoZhi ESP32 project archive
provided by the user (MIT). No XiaoZhi source files were copied in Phase 12;
existing notices in `docs/THIRD_PARTY_NOTICES.md` are retained.

## Remaining work and acceptance

1. Build and flash the ESP-IDF app with a real toolchain and record the binary
   size and warnings.
2. Configure a concrete board profile from its schematic and verify I2S clocks,
   DMA underrun counts, loopback tone and microphone levels on hardware.
3. Add wake word and codec implementations (e.g. ESP-SR wake word + Opus) and
   a TLS streaming transport to a speech/AI backend; only then route voice
   intents into `McpBridge`.
4. Run `docs/PHASE_12_HARDWARE_ACCEPTANCE_PLAN.md` audio acceptance.
