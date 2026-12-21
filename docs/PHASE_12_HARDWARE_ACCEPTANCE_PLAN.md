# Phase 12 Hardware Acceptance Plan

Physical acceptance performed in Phase 12: **0%**. No board, sensor, motor,
pump, servo, camera, audio hardware or SIM800L modem was available in the
workspace. Compilation and host tests are software evidence only.

## Six Arduino boards

Targets with CI compile jobs:

| Board | FQBN | Software evidence | Physical acceptance |
|---|---|---|---|
| ESP32-S3 | `esp32:esp32:esp32s3` | CI compile | NOT VERIFIED |
| ESP32 | `esp32:esp32:esp32` | CI compile | NOT VERIFIED |
| Arduino GIGA R1 WiFi | `arduino:mbed_giga:giga` | CI compile | NOT VERIFIED |
| Arduino Mega 2560 | `arduino:avr:mega` | CI compile | NOT VERIFIED |
| Arduino UNO R3 | `arduino:avr:uno` | CI compile (RAM margin is very small — check BUILD_REPORT.md) | NOT VERIFIED |
| Arduino Nano Classic | `arduino:avr:nano` | CI compile (very small RAM margin) | NOT VERIFIED |

For each board record: exact board revision, core version, binary size, free
RAM, stack high-water mark, GPIO voltage levels, sensor calibration, and a
supervised motor/pump/servo test with the physical E-stop within reach.

## Deterministic safety acceptance (performed with vehicle on blocks)

1. Physical E-stop pressed during motion: motors stop immediately, pump off,
   latch survives reset attempts while switch pressed.
2. E-stop released, reset accepted, diagnostics report no faults.
3. Motor command timeout: stop sending motion; motors stop within the hold
   window (1200 ms configured in simulation; verify firmware constant).
4. Stale telemetry: disconnect the controller link; actuation commands are
   refused, stop commands still accepted.
5. Pump interlocks: unknown/class B/C/D/K fire class refused; low tank,
   battery below 10.5 V, over-temperature (70 °C), pump overrun and cooldown
   all block or stop the pump.
6. Nozzle range: angles outside 50..110 rejected; set at both bounds and mid
   point under supervision.
7. Watchdog reset: force a hang, confirm reset and safe boot state with
   actuators off.
8. Power loss: remove main power during motion/pump; on restore, state must
   be BOOT/self-test with actuators off and no automatic resume.
9. Autonomous mode and automatic discharge: confirm both are still refused.
10. AI/MCP/dashboard/Telegram/WhatsApp cannot bypass the above (host tests
    exist; repeat one remote path per transport on hardware).

## ESP-IDF voice/MCP board acceptance

Prerequisite: ESP-IDF build succeeds on a real toolchain (NOT VERIFIED in
Phase 12).

1. Configure board profile pins from the schematic; confirm the app refuses
   to start audio with `-1` pins.
2. I2S loopback/tone test: speaker outputs a known tone at the configured
   rate without DMA underrun.
3. Microphone level test: capture speech, verify RMS/VAD behaviour and ring
   buffer overflow counter remains 0 for a 60 s capture.
4. UART bridge: send one `motion.stop`, one `nozzle.set` and one `pump.on`
   through MCP; confirm `VX_ACK` correlation and that firmware refuses the
   pump while fire class is unknown.
5. Telemetry freshness: stop firmware telemetry for >5 s; confirm embedded
   gate refuses actuation and reports `connected=false`.
6. HTTPS MCP: connect a client over TLS, confirm unauthorized token rejected,
   session expiry after 30 min idle, replay of a command id refused, rate
   limit rejected on the 31st control call per minute.
7. Wake word and voice streaming: not implemented; acceptance is blocked
   until codec/wake-word/transport are added.

## Camera and fire/smoke detector acceptance

Only after licensed weights and a licensed evaluation dataset exist:

1. Run `platform/tools/evaluate_vision.py` on the held-out test manifest and
   record precision, recall, F1, FPR, FNR per environment/lighting subgroup.
2. Live camera acceptance on the actual camera and mount; record misses and
   false alarms for flame, smoke, steam/dust, glare and bright lights.
3. Confirm advisory-only enforcement: no actuator changes on any advisory
   event.
4. Independent safety review before any safety use.

## SIM800L / telephony acceptance

1. Modem registration, signal quality and measured supply voltage under call
   current.
2. Incoming call caller-ID parsing, allowlist authorization, PIN flow, ring/
   answer/hangup timeouts.
3. SMS send/receive and firmware alert state machine; confirm cooldown.
4. DTMF: firmware parses `+DTMF:` events; platform command parsing via DTMF
   is NOT IMPLEMENTED — do not claim keypad command control.
5. Audio gateway: modem audio path to ESP32-S3 speaker/microphone is not
   built; automatic emergency spoken calls remain disabled until a validated
   gateway passes supervised test calls.

## Live external services acceptance

Separately provisioned staging accounts are required for:
OpenAI/Gemini providers, Supabase project + RLS + backup/restore, Telegram
bot, WhatsApp webhook (signature + delivery), dashboard TLS proxy. Redacted
logs and recorded responses are required evidence; none were performed in
Phase 12.
