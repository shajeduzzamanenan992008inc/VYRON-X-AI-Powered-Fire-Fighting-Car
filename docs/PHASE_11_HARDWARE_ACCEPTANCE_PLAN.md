# Phase 11 Hardware Acceptance Plan

## Status

No physical acceptance tests were performed in Phase 11. Run #75's six board
jobs establish compilation only. Do not enable autonomous motion or automatic
water discharge based on these results.

## Required equipment and records

For each exact board revision, record the board SKU/revision, firmware commit,
schematic and wiring revision, sensor/actuator part numbers, supply ratings,
fuse and driver ratings, measurement equipment and calibration dates. Use a
supervised engineering bench, current-limited supplies and an independent
physical E-stop that removes actuator power. Keep motor and pump power
disconnected until the relevant test stage.

## Safe procedure for each target

Run this sequence separately on ESP32-S3, classic ESP32, Arduino GIGA R1 WiFi,
Mega 2560, UNO R3 and Nano Classic:

1. **Inspection and power:** verify pin mapping against the exact board
   revision, logic voltage, isolation, fusing, shared-ground requirements,
   modem/pump supply separation and absence of shorts. Confirm idle current
   before peripherals are attached.
2. **Safe boot:** with actuators disconnected, power-cycle and reset the board.
   Measure motor, relay/pump and servo outputs; each must remain in the
   documented safe state. Verify telemetry reports the real board capability
   profile, not simulation.
3. **Emergency stop:** assert the physical switch and independently measure
   that actuator power is removed without relying on software. Confirm latch,
   reset refusal while asserted and explicit recovery after release. Record
   time-to-power-removal.
4. **Inputs:** verify sensor polarity and scaling with safe electrical
   references. Disconnect/open/short each input as applicable and check
   invalid/stale data is surfaced and dependent operations fail safe.
5. **Communication:** test serial framing, acknowledgement correlation,
   stale-command rejection, duplicate IDs, disconnect and reconnect. Remove
   the network/serial path while moving only a raised-wheel, low-energy bench
   setup; verify bounded stop behavior.
6. **Motors:** with wheels raised, pump disconnected, and a current-limited
   supply, test each direction at low speed. Measure PWM, motor current,
   driver temperature, stop latency, command expiry, fault latch and stall
   handling. No autonomy.
7. **Servo/nozzle:** test bounded angles unloaded. Measure travel, current and
   heating; verify unsupported PWM capabilities are not reported as full
   speed or operational.
8. **Pump:** only after independent electrical review, test a compatible
   clean fluid on a restrained bench with the vehicle immobilized. Measure
   inrush/steady current, flow, leakage and driver temperature. Verify manual
   duration, cooldown, tank/dry-run interlocks and E-stop. Automatic discharge
   remains disabled.
9. **Watchdog and power loss:** inject controlled firmware hang/reset and
   brownout tests with actuators disconnected first. Confirm safe outputs
   before repeating at the supervised actuator bench.
10. **Optional peripherals:** separately verify camera disconnect/reconnect,
    I2S input/output only after exact supported hardware/pins are selected,
    and SIM800L registration/SMS only with a provisioned test SIM. Do not
    place emergency calls.
11. **Acceptance record:** attach logs and measurements, list failures,
    corrective commit, retest result and reviewer sign-off. An unmeasured
    item stays `NOT VERIFIED`.

## Platform-specific checks

| Board | Additional check |
|---|---|
| ESP32-S3 | Confirm exact module flash/PSRAM, pin strapping, 3.3 V limits, default application partition fit, Wi-Fi coexistence and GPIO/pin mux. No audio capability until codec, mic, speaker and pins are selected. |
| ESP32 | Verify the exact classic module and input-only GPIO behavior; validate sensor pull-ups and pin strapping against its own adapter. |
| GIGA R1 WiFi | Verify mbed PWM servo behavior and full-speed motor limitation; Wi-Fi is not claimed by this firmware build; watchdog is unsupported. |
| Mega 2560 | Measure SoftwareSerial GSM reliability at configured baud and remaining SRAM/stack under the deepest diagnostic/SMS path. |
| UNO R3 | Confirm compact profile, no GSM/dashboard, low static RAM margin (366 B reported at baseline), PWM limitations and stack margin under worst-case command/telemetry load. |
| Nano Classic | Confirm compact profile, no GSM/dashboard, low static RAM margin (354 B reported at baseline), PWM limitations and stack margin under worst-case command/telemetry load. |

## Stop conditions

Immediately disconnect actuator power for unexpected motion, reset loops,
overcurrent, excessive heating, sensor disagreement, E-stop failure, stale
commands causing actuation, smoke/fluid leak, or any mismatch between reported
capability and tested hardware. Do not proceed to real fire tests. The system
is a prototype, not a certified firefighting appliance.
