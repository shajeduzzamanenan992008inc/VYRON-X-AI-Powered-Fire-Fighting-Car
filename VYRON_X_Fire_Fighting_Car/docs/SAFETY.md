# Safety

VYRON-X is an experimental prototype. Software limits are one layer. Fuses,
rated drivers, a physical emergency stop and a human operator are the others.

## Safety chain, highest priority first

1. **Physical E-stop** — removes actuator power independently of firmware.
2. **Firmware E-stop latch** — debounced, latched, clears only with an explicit
   reset while the switch is released.
3. **Critical faults** — motor, watchdog, invalid state, pump overrun. They
   force `FAULT` and remove all actuator output.
4. **Normal state machine** — pump only in `SUPPRESSION_ACTIVE`, motors only in
   `NAVIGATION` / `OBSTACLE_DETECTED` / manual hold.
5. **Tuning limits** — pump runtime, cooldown, verify window, sensor debounce.

A remote command can never override 1–3. Dashboard and serial commands are
refused while an E-stop or critical fault is latched.

The Python platform also rejects actuation and reset when serial telemetry is
disconnected or stale. STOP, E-stop and pump-off remain allowed. A serial
write is not treated as success: the matching firmware request ID must be
acknowledged. Only idempotent STOP/E-stop/pump-off requests are retried, with
the same ID; firmware rejects conflicting reuse and reapplies the requested
safe output for a matching recent ID.

## Safe boot and reset

- The pump relay is the **first** output configured, and it is driven to OFF
  before anything else.
- Motor outputs are set to brake (both inputs HIGH) during `setup()`.
- No actuator runs until the self-test passes.
- A reset with the E-stop still pressed is refused.

## Pump limits

| Limit | Value | Behaviour |
|---|---|---|
| Maximum run | 8 000 ms | normal stop, enters cooldown, `overrun()` is set |
| Cooldown | 2 000 ms | restart refused during cooldown |
| Verify window | 1 500 ms | pump OFF, flame watched for re-ignition |
| Test pulse | 1 500 ms | manual `p` command only |

The pump is OFF in every suppression phase except `SPRAYING`. A low tank blocks
suppression and raises `FAULT_TANK_LOW`. `FAULT_PUMP_OVERRUN` is reserved for
future current/flow feedback; the runtime limit is an expected stop, not a
latched fault.

## Communication timeout

Manual motor commands from the console and the dashboard expire after
1 200 ms unless repeated. A lost link cannot leave the car driving.
In ASSISTED mode, missing or invalid ultrasonic data causes a STOP; autonomous
mode remains disabled. The platform telemetry gate is an additional interlock,
not a replacement for firmware checks or the physical E-stop.

## Fault register

| Bit | Name | Critical |
|---|---|---|
| 0 | ESTOP | yes |
| 1 | FLAME_SENSOR | no |
| 2 | GAS_SENSOR | no |
| 3 | GSM | no |
| 4 | PUMP_OVERRUN | yes (reserved) |
| 5 | TANK_LOW | no |
| 6 | BATTERY_LOW | no |
| 7 | SERVO | no |
| 8 | MOTOR | yes |
| 9 | WATCHDOG | yes |
| 10 | INVALID_STATE | yes |
| 11 | OBSTACLE_STUCK | no |
| 12 | SENSOR_SUSPECT | no |

Critical faults force `FAULT`. Non-critical faults are shown but do not stop a
valid suppression run, except the tank interlock.

## Recovery

1. Remove the cause (release E-stop, clear the obstacle, fix wiring).
2. Send `r` (or press reset).
3. The self-test runs again. A failure keeps the system in `FAULT`.

There is no automatic recovery and no remote reset of a critical fault.

## Board-specific safety differences

| Board | Watchdog | Notes |
|---|---|---|
| ESP32-S3 / ESP32 | task WDT | configured at 8 s |
| Mega / UNO / Nano | AVR WDT | 8 s prescaler |
| GIGA R1 | none in this build | reported as `UNSUPPORTED` |

The COMPACT profile keeps every safety function. It removes the modem and the
dashboard, so a fire on UNO/Nano produces a local alarm only.

## Never do this

- Never test on a real uncontrolled fire.
- Never use water on live electrical equipment or flammable-liquid fires.
- Never connect a pump, motor or relay coil directly to a GPIO.
- Never power a SIM800L from the board's 3.3 V or 5 V pin.
- Never disable the physical E-stop to make a test easier.
- Never leave a pump running without a supervisor and a fuse.


## Prototype operating restrictions (current source state)

- Automatic vehicle movement is disabled. Motors move only while a fresh,
  expiring operator command is active.
- Automatic water discharge is disabled because the fitted flame sensors do
  not classify fire type or validate that water is an appropriate agent.
- Fresh connected telemetry is required before actuation or remote reset.
  Stale/disconnected telemetry is not considered safe evidence.
- The local pump test is a short, supervised electrical/flow test only; it is
  not a fire-response mode.
- SIM800L call initiation must not be treated as delivery of spoken AI. The
  modem audio path and real-time speech gateway are not implemented.
