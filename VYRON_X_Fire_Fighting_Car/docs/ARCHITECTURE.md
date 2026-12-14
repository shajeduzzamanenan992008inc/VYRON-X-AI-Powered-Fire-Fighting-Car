# Architecture

The current, universal architecture is described in
[UNIVERSAL_ARCHITECTURE.md](UNIVERSAL_ARCHITECTURE.md). This page keeps the
state machine reference.

## State machine

Fourteen states, one validated transition table. Only `EmergencyStop` and
`Fault` can be entered with `force()` from any state.

```
Boot -> HardwareSelfTest -> SystemReady -> Idle
Idle -> Navigation | FireSuspected
Navigation -> Idle | ObstacleDetected | FireSuspected
ObstacleDetected -> Navigation | Idle | FireSuspected
FireSuspected -> FireConfirmed | Navigation | Idle
FireConfirmed -> AlertNotification
AlertNotification -> SuppressionReady | Idle
SuppressionReady -> SuppressionActive | Idle
SuppressionActive -> SuppressionVerification
SuppressionVerification -> Idle | FireConfirmed
Fault -> Idle | HardwareSelfTest
EmergencyStop -> HardwareSelfTest
```

A transition that is not in the table is rejected and counted. The counters are
printed with `t`.

## Fire path

1. `FlameSensors` debounces each channel and confirms a fire after 600 ms or
   when two channels agree.
2. `FireSuspected` stops the motors.
3. `FireConfirmed` sends the alert, then `SuppressionReady` waits for the pump
   cooldown.
4. `SuppressionActive` runs the pump with an 8 s limit. When the flame clears,
   the pump stops and `SuppressionVerification` watches for 1.5 s.
5. Re-ignition starts a new `FireConfirmed` cycle, never a silent pump restart.

## Modules

| Module | Responsibility |
|---|---|
| `core/StateMachine` | validated transitions, counters |
| `core/EventLog` | bounded ring buffer, flash-backed names on AVR |
| `core/HeldCommand` | expiring manual command (communication timeout) |
| `core/Watchdog` | ESP32 task WDT, AVR WDT |
| `sensors/FlameSensors` | debounce, confirmation, stuck detection |
| `sensors/GasSensor` | separate gas alarm, never starts the pump |
| `sensors/OptionalSensors` | battery, tank, ultrasonic, temperature |
| `motors/MotorDriver` | direction, brake, optional PWM |
| `navigation/Navigator` | command from sensors, obstacle stop |
| `fire_system/SuppressionController` | pump phases and limits |
| `servo/NozzleServo` | nozzle sweep through the HAL |
| `gsm/GsmModule` | non-blocking SIM800L state machine |
| `connectivity/WifiDashboard` | token HTTP dashboard (ESP32 only) |
| `safety/SafetyManager` | E-stop latch and fault register |
| `diagnostics/Diagnostics` | startup self-test |
| `telemetry/Telemetry` | periodic status and event dump |
