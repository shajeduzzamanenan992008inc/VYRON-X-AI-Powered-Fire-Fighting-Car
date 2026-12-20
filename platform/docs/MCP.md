# VYRON-X MCP adapter

The dashboard exposes an authenticated MCP server using protocol version
`2024-11-05` and the legacy HTTP+SSE transport. This is an adapter to existing
VYRON-X services; it is not the XiaoZhi firmware, WebSocket protocol, audio
transport or a substitute for the deterministic safety controller.

## Transport and authentication

The server uses a short-lived dashboard session:

1. Bootstrap `POST /api/session` with JSON `{}`, the configured
   `X-VYRON-Token`, and the same-origin `Origin`. The response sets an
   HttpOnly session cookie and returns a CSRF token.
2. Open `GET /api/mcp` with `Accept: text/event-stream`, the session cookie,
   and the matching `Origin`. The stream advertises the POST endpoint using an
   `endpoint` event.
3. Send MCP JSON-RPC requests to that endpoint with the session cookie,
   `Origin`, `Content-Type: application/json`, and `X-VYRON-CSRF`. HTTP 202
   acknowledges receipt; JSON-RPC responses arrive on the SSE stream as
   `message` events. Notifications receive no response event.

Sessions expire after 30 minutes. POST requests require a valid session and
CSRF/origin checks. The unauthenticated actuator-control endpoint does not
exist. Deploy remotely only behind correctly configured HTTPS.

## Implemented tools

Only services with an implementation are registered:

| Tool | Access | Behavior |
|---|---|---|
| `vehicle.get_status` | Read-only | Returns the current Hub snapshot, including telemetry and safety state |
| `vehicle.get_health` | Read-only | Returns connection, state, critical-fault and uptime telemetry |
| `sensors.get_all` | Read-only | Returns current flame, gas, fire class, battery, tank, distance and temperature data with validity flags |
| `sensors.get_flame_status` | Read-only | Returns flame input values and the sensor-suspect fault flag |
| `sensors.get_distance` | Read-only | Returns ultrasonic distance with its validity flag |
| `sensors.get_battery_status` | Read-only | Returns battery voltage, validity and the firmware low-battery fault |
| `vehicle.submit_command` | Control | Validates a typed command and unique `command_id`; submits through Hub and SafetyGate |
| `vehicle.voice_query` | Read-only | Uses the configured text assistant; cannot authorize or issue hardware commands |
| `vehicle.camera_status` | Read-only | Reports safe camera status fields; omits source URL and credentials |

The sensor tools expose existing `Telemetry` values; they preserve the
firmware-reported validity flags and do not infer that an invalid reading is
safe. Tools unavailable in the current platform are not fabricated. Tools
publish strict input and output schemas. Successful calls with output
schemas return structured content as well as readable text. Control requests
are rate-limited per dashboard session, command IDs are replay-protected, and
the bounded audit view records tool outcomes. Safe STOP/E-stop/pump-off
requests retain the platform's existing safety policy; no MCP request bypasses
the Hub or SafetyGate. Read-only calls are limited to 120 per minute per tool
and dashboard session, text voice queries to 10 per minute, and non-safe
control requests to 30 per minute. Safe STOP/E-stop/pump-off commands retain
their existing rate-limit bypass. Autonomous movement and automatic water
discharge remain disabled.

The voice-query tool is registered only when a voice service is configured;
camera status is registered only when a camera service exists. Unsupported
sensor, actuator, recording, and diagnostics tools are deliberately not
advertised as placeholders.

## Compatibility and tests

The adapter implements MCP `initialize`, `notifications/initialized`, `ping`,
`tools/list`, and `tools/call`. An official Python MCP SDK client was used to
verify an authenticated SSE round trip through initialization, tool discovery,
and a structured `vehicle.get_status` call. Repository tests cover the
transport lifecycle, response events, session/CSRF boundaries, schemas,
replay, rate limits and SafetyGate behavior:

```powershell
python -m unittest tests.test_mcp tests.test_server_http
```

The dashboard's ordinary telemetry SSE endpoint is separate from the MCP
stream. MCP currently supports the `2024-11-05` legacy SSE transport; the
Streamable HTTP transport and newer protocol versions are not claimed.
