# VYRON-X AI command platform

A real control layer above the firmware: one typed command protocol, one
independent safety gate, a web dashboard and a Telegram bot. Python 3.10+,
standard library only. No install step.

![Dashboard](docs/dashboard.png)

*The screenshot is the simulator: the header says `SIMULATION`, and the panel
labelled "not hardware" exists only in simulation.*

## What is real and what is not

| Part | State |
| --- | --- |
| Command protocol (allowlist, argument validation, typed acks) | Implemented, tested |
| Safety gate (E-stop priority, pump interlocks, fault blocking) | Implemented, tested |
| Web dashboard (state tiles, joystick, E-stop, command feedback, event log) | Implemented, verified in a browser against the simulator |
| Telegram bot (long polling, chat allowlist, same command path) | Implemented and unit-tested; **never run against Telegram** because no bot token was provided |
| Serial link to the firmware (`--serial`) | Implemented against the firmware's existing console keys and `T=...` telemetry line; **never run on a real board** |
| Camera streaming, video recording, AI vision models, cloud storage, database | **Not built.** No camera hardware and no trained model exist here, so nothing is faked |
| Autonomous navigation from AI perception | **Not built.** The firmware has a deterministic navigator; the platform has no autonomous mode beyond a stored label |

## Run it

```bash
cd platform
export VYRON_DASHBOARD_TOKEN="$(python3 -c 'import secrets;print(secrets.token_urlsafe(24))')"
python3 -m vyron.server --port 8080          # simulator
# or: python3 -m vyron.server --port 8080 --serial /dev/ttyUSB0
```

Open `http://127.0.0.1:8080`, paste the token, press Connect. The server
refuses to start with an empty token or one starting with `CHANGE_ME`, the
same rule the firmware uses for its own dashboard.

Telegram:

```bash
export VYRON_TELEGRAM_TOKEN="123456:bot-token-from-BotFather"
export VYRON_TELEGRAM_CHAT_IDS="11111111,22222222"   # operator chat ids
python3 -m vyron.telegram_bot
```

A chat id that is not listed is refused for every command, including
`/estop`: an unauthorised stop request is a denial-of-service risk. The
physical emergency stop stays the primary stop.

## Safety model

Priority, highest first:

1. Physical E-stop (firmware, latched)
2. Device faults reported in telemetry
3. `SafetyGate` in this platform
4. Operator commands (web, Telegram, serial)

Rules that the tests pin down:

- `safety.estop` is accepted in every state; `motion.stop` and `pump.off` too.
- A latched E-stop blocks motion, pump, nozzle and mode. Reset needs the
  physical switch released.
- The pump is allowed only for a confirmed class A fire. An unknown fire class
  is never treated as water-safe. A low tank, a battery below 10.5 V, a
  controller above 70 °C or a running pump also block it.
- Every motion command expires. The simulator stops motion after 1200 ms
  (`cfg::MANUAL_HOLD_MS`); the firmware enforces its own timeout.
- Losing the page sends a stop and a dead-man request. Only the session that
  started the motion can release it that way.

## Protocol

`POST /api/command`, header `X-VYRON-Token`, body:

```json
{"type": "motion.forward", "args": {"speed": 45}, "source": "web-ab12"}
```

Commands: `motion.forward|backward|left|right|stop`, `safety.estop`,
`safety.reset`, `pump.on`, `pump.off`, `nozzle.set {angle: 50..110}`,
`mode.set {mode: manual|assisted|autonomous}`, `system.diagnostics`.

Anything else, any extra argument and any out-of-range value is rejected with
`UNKNOWN_COMMAND`, `MALFORMED` or `OUT_OF_RANGE`. Every answer contains
`accepted`, `reason`, `detail`, `command_id`, `state`, `safety` and `device`.

Endpoints: `GET /api/state`, `GET /api/events` (SSE), `GET /api/eventlog`,
`GET /api/health`, `POST /api/command`, `POST /api/sim` (simulation only),
`POST /api/deadman`.

## Tests

```bash
./run_tests.sh      # 78 tests, standard library unittest
```

The HTTP tests start a real `DashboardServer` on an ephemeral port and use
`http.client`, so routing, auth and the command path are exercised, not mocked.

## Files

```
platform/
  vyron/protocol.py       allowlist, validation, ack
  vyron/safety.py         deterministic interlocks
  vyron/device.py         Telemetry, DeviceLink, SimulatedDevice, telemetry parser
  vyron/hub.py            gate -> device -> ack -> event log
  vyron/server.py         HTTP + SSE dashboard
  vyron/console_link.py   serial link to the firmware
  vyron/telegram_bot.py   long polling bot
  web/                    dashboard (HTML, CSS, JS)
  tests/                  unittest suite
```

## Limits

- The platform adds no new hardware capability. It cannot move a vehicle it
  cannot reach.
- The serial link maps only to the console keys the firmware has today. Pump
  off, nozzle and mode return `NOT_IMPLEMENTED` on that link because the
  firmware has no such commands yet.
- No credentials are stored in this repository. Set them as environment
  variables or project secrets.
