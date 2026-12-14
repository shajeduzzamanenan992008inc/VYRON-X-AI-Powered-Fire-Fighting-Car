# Testing

## Host logic tests

```bash
bash VYRON_X_Fire_Fighting_Car/tests/host/run_tests.sh
```

Result in this phase: **153 checks, 0 failures** with g++ 13.3.0.

The tests compile the real module sources against a small `Arduino.h` shim
(`tests/host/Arduino.h`). The Mega adapter is forced so the build has a real pin
map. The shim is not a hardware simulator: it supplies stable inputs and a fake
`millis()`.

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

## Safety rule for actuator tests

Never run a pump or drive test unsupervised. Use a bench supply with a current
limit, leave the pump disconnected for the first power-up, and keep the physical
E-stop in reach.
