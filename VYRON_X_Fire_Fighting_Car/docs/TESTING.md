# Testing

## Phase 10 verification

- Platform unit/HTTP suite: **241 passed**.
- Firmware host suite: **295 checks, 0 failures**; logic-only, no physical I/O.
- `node --check platform/web/app.js` and `git diff --check` passed.
- Six-target compile status and memory figures are in `BUILD_REPORT.md`.
- The XiaoZhi-derived C++ MCP sources are excluded from Arduino builds and are
  not covered by the host suite because this repository has no ESP-IDF project
  or MCP transport.
- Current-tree Gitleaks scan: no findings. The history scan's single
  test-fixture match is documented in `../../docs/PHASE_10_SECURITY_AUDIT.md`.
- No live service or physical hardware test is claimed.

## Phase 11 verification

- Platform suite: **245 passed** after two WhatsApp webhook regression cases
  and two AI response-size checks were added.
- Firmware host suite: **295 checks, 0 failures** (unchanged firmware sources).
- `node --check platform/web/app.js`: passed.
- Main-branch GitHub Actions Run #75 attempt 2 passed all 8 jobs, including
  all six board compiles. This validates the Phase 10 merge baseline; run the
  workflow on the Phase 11 PR before claiming CI for Phase 11 changes.
- Gitleaks 8.30.1: current tree clean; full history has one documented
  synthetic test-fixture match. No value is reproduced.
- No physical hardware or live provider tests were performed.

## Host logic tests

```bash
bash VYRON_X_Fire_Fighting_Car/tests/host/run_tests.sh
```

Recorded Phase 2 result: **153 checks, 0 failures** with g++ 13.3.0. In Phase 3,
this suite was attempted but could not run because `g++` is unavailable.

The tests compile the real module sources against a small `Arduino.h` shim
(`tests/host/Arduino.h`). The Mega adapter is forced so the build has a real pin
map. The shim is not a hardware simulator: it supplies stable inputs and a fake
`millis()`.

## Platform tests

```bash
cd platform
python -m unittest discover -s tests -q
```

Phase 3 result: **207 tests passed**. These include real HTTP routing/session
tests and mocked serial/provider integrations; they do not prove physical
hardware or live cloud behavior.

## What is covered

| Area | Checks |
|---|---|
| State machine | allowed and rejected transitions, forced E-stop/fault entry, counters, critical states |
| Event log | ring capacity, overflow, ordering, clear |
| Flame detection | debounce, temporal confirmation, confidence, stuck-signal suspicion, missing pins |
| Gas logic | debounce, one alert per event, cooldown, missing pin |
| Sensor validation | `VYRON_PIN_NONE` inputs stay inactive |
| Pin map | duplicate pin, missing pump, missing E-stop, real map valid |
| Pump safety | low-tank block, fault block, runtime limit, cooldown, verify phase, re-ignition |
| Navigation | forward, obstacle stop, side turn, locked stop |
| E-stop priority | debounce, latch, reset refused while pressed, fault mask |
| GSM | AT handshake, `+CSQ` parse, `+CREG` parse, SMS prompt, Ctrl+Z, OK-only delivery, cooldown, network loss, call cooldown |
| Communication timeout | held command expiry, cancel, speed clamp, stop |
| Config rejection | placeholder SSID/token/phone, invalid number formats |
| Capability registry | Mega reports no Wi-Fi, GSM as optional, camera/GPS unsupported |
| Feature flags | compile flags agree with the registry |

## What is not covered

- Physical actuators, sensors, servo travel, relay polarity and pump current.
- Real GSM network delivery. The test proves the AT handshake and the
  acknowledgement parsing, not that an SMS arrives.
- Wi-Fi dashboard, because it needs an ESP32 and a network.
- GIGA `mbed::PwmOut` servo path and the mbed build at runtime.
- Watchdog reset on hardware.

## Adding tests

Add pure logic to `tests/host/test_main.cpp`. Keep module source free of
platform headers so it can be compiled on the host. A module that needs a pin
must go through `src/hal/`, which is what the shim replaces.

## Board builds

Each board is its own check:

```bash
arduino-cli compile --fqbn <fqbn> VYRON_X_Fire_Fighting_Car
```

Exact results and memory figures: `BUILD_REPORT.md`.
The six recorded builds predate the Phase 3 serial ACK-cache changes and were
not reproduced because `arduino-cli` and C/C++ toolchains are unavailable.

## Safety rule for actuator tests

Never run a pump or drive test unsupervised. Use a bench supply with a current
limit, leave the pump disconnected for the first power-up, and keep the physical
E-stop in reach.
