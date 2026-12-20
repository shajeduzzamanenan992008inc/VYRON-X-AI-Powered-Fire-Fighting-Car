# Roadmap

No item below is described as implemented unless the code exists and builds.
Hardware-dependent items are marked optional.

## Implemented (this version)

- Universal firmware with six board adapters: ESP32-S3, ESP32, GIGA R1 WiFi,
  Mega 2560, UNO R3 and Nano Classic (all six freshly compiled in Phase 9).
- Hardware abstraction layer; shared logic contains no board API calls.
- Compile-time board detection with explicit rejection of unknown targets.
- Capability registry printed at boot and checked by tests.
- COMPACT profile for the 2 KB AVR boards (no GSM, dashboard or telemetry).
- 14-state machine with a transition table and rejection counter.
- Debounced flame detection with temporal confirmation and confidence.
- Independent gas alarm with SMS cooldown.
- Motor navigation, manual override, obstacle stop (where hardware exists).
- Suppression controller: runtime limit, cooldown, tank interlock,
  clear verification.
- Servo nozzle sweep (LEDC on ESP32, Servo library on AVR, mbed PWM on GIGA).
- Non-blocking SIM800L AT state machine with retries and cooldown.
- ESP32 and ESP32-S3 token-protected local dashboard.
- Hardware watchdog on ESP32 and AVR; the GIGA has none yet.
- Startup self-test D01–D13, including pin map validation.
- Event log and periodic serial telemetry (FULL profile only).
- Expiring manual commands (1.2 s communication timeout).
- Host unit tests (295 checks; host/simulator only).
- Host-tested, bounded PCM audio/VAD/session foundation; no board driver or
  physical audio path.
- Authenticated MCP adapter in the platform, with commands still gated by Hub
  and SafetyGate; no embedded XiaoZhi firmware or audio transport.
- Compact-board diagnostic memory reduction and SIM800L ring-timeout
  regression fix, covered by host tests.
- Full documentation set and measured build report.

## Optional hardware, supported when fitted

| Feature | Flag | Notes |
|---|---|---|
| Ultrasonic obstacle stop | `VYRON_HAS_ULTRASONIC` | One sensor, no mapping |
| Tank float switch | `VYRON_HAS_TANK_SENSOR` | Blocks the pump |
| Battery voltage | `VYRON_HAS_BATTERY_SENSE` | Divider required |
| Analog temperature | `VYRON_HAS_ANALOG_TEMP` | Code path exists but no sensor verified; keep off |

## Planned (not implemented)

| Item | Why it is not here |
|---|---|
| OLED/TFT display | No display hardware confirmed |
| Pump current/flow feedback | Requires a sensor and ADC wiring |
| Motor encoder feedback | Requires encoders; driver has none |
| Wi-Fi OTA update with signature check | Needs a secure boot/rollback design; unsafe to ship half-done |
| BLE manual control | Dashboard covers supervised control; BLE adds a second attack surface |
| Validated fire detection / automatic suppression | No model, evaluation set, confirmed camera hardware or independent classification safety checks |
| Multi-sensor fusion / mapping | Requires range sensors and a map layer |
| Fire-type classification | Requires calibrated sensors and a validated model |

## Engineering next steps

1. Verify every pin and polarity on the real harness; update the board adapter.
2. Measure the pump's real stall current and set the fuse and relay rating.
3. Decide whether 8 s of pump runtime is correct for the actual pump.
4. Add pump current feedback and use `FAULT_PUMP_OVERRUN` for a real fault.
5. Run the bench procedure in `TESTING.md` before any water test.
6. Keep the physical E-stop in series with actuator power; never remove it.
7. Consider a smaller power board layout with separated logic and motor
   grounds, then re-measure resets under load.

## Labels used in this project

- **Implemented**: code exists, builds, and has logic tests.
- **Optional**: implemented but needs extra hardware and a feature flag.
- **Planned**: design only; not written; never claimed in the README as done.


## Safety gates added in the integration-hardening pass

- Automatic drive remains disabled until an explicit operator-selected
  navigation mode, perception source and device-side command lease exist.
- Automatic water discharge remains disabled until validated fire
  classification and extinguishing-agent compatibility are supplied.
- Ultrasonic readings are invalidated when the last successful echo ages
  beyond the configured freshness window.
- These restrictions must not be removed merely to make a demonstration
  appear autonomous.

## Phase 9 evidence and blocked work

The six firmware targets compile with the Phase 9 toolchain; 295 host checks
and 241 platform tests pass. These results establish compile and software-test
evidence only. No physical board, camera, codec, modem, pump or vehicle was
available. Autonomous motion and automatic water discharge remain disabled.

Remaining work is dependency ordered: identify the exact target board and
peripherals/pinouts; validate electrical and fail-safe behavior on a bench;
select licensed fire-model assets and an evaluation dataset before enabling
classification; then integrate only provider and cloud paths with available
credentials and end-to-end tests. Hardware-specific audio, call routing,
perception and actuator automation must remain unenabled until their physical
interfaces and safety tests are verified. See the Phase 9 engineering report
for the full evidence matrix and blockers.
