# Phase 10 Security Audit

## Scope and evidence

This is a repository/source review, not a penetration test or production
certification. It covers the Phase 10 branch, active Python command path,
Arduino firmware, the newly added XiaoZhi-derived source, environment
configuration, Git history and the latest GitHub Actions run. Physical devices,
live services and deployment endpoints were unavailable.

## Verified controls

- The project `.env` file is absent and ignored by Git. `.env.example` contains
  placeholders and documents that device credentials are provisioned
  separately.
- Gitleaks 8.30.1 scanned the current working tree: **no findings**.
- Gitleaks scanned 85 Git commits: one `generic-api-key` rule match at
  `platform/tests/test_hub.py:238` in commit
  `b87ae210b8750bc55212627bc5a477c78395c79df456fc9022213fa1e38ab621`.
  The Phase 9 report identifies it as a synthetic test-token fixture. The
  value is not reproduced here. No current-tree match was found.
- Platform commands use an authenticated session cookie, CSRF/origin checks
  and a session-bound MCP SSE stream. MCP actuator requests pass through Hub
  and deterministic SafetyGate. The platform suite covers authorization,
  replay rejection, rate limiting, malformed payloads and safe stops.
- Firmware retains a physical E-stop latch, actuator limits, communication
  freshness checks, safe startup/shutdown and explicit refusal of autonomous
  mode. These controls are not substitutes for a physical power-removing
  interlock.
- The XiaoZhi-derived files are marked as third-party MIT material in
  [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md); VYRON-X's
  non-commercial license does not override those terms.

## Phase 10 source hardening

The embedded MCP code had no trusted user identity check: its `user_only`
annotation hid tools from ordinary discovery but did not authorize a call.
The source now defaults user authorization to false, requires a trusted
transport-supplied authorization flag for user-only tool discovery/calls,
rejects undeclared arguments, advertises `additionalProperties: false`, caps
string-form requests at 8 KiB, validates legacy vision URL/token inputs and no
longer logs full firmware-upgrade or image-upload URLs.

These are source-level hardening changes only. The files are excluded from
Arduino builds and cannot be compiled or integration-tested as embedded MCP
because this repository has no XiaoZhi application, ESP-IDF project or
transport. No active firmware MCP service is claimed.

## Residual risks and required gates

1. **Embedded MCP is not production-ready.** The public pre-parsed `cJSON`
   overload bypasses the string-input size check; any future transport using
   it must enforce a byte limit before parsing. Its `user_authorized` value
   must come exclusively from authenticated server-side transport state and
   must never be copied from MCP request metadata.
2. **Remote fetches and firmware upgrades need a separate review before
   integration.** The source includes image/snapshot URL fetches and a
   firmware-upgrade URL callback. A signed firmware manifest, host/scheme
   policy, response-size limits, authorization tests and error/log redaction
   are required before enabling those tools.
3. **Embedded API-key storage is not verified.** Tavily/Firecrawl keys are
   written to NVS; the repository has no ESP-IDF project or configured NVS
   encryption evidence. Do not configure production secrets through this
   source path until encrypted provisioning and erase behavior are verified.
4. **Transport confidentiality is deployment-dependent.** The ESP32 firmware
   dashboard has no TLS and must stay on a trusted isolated WLAN. The Python
   dashboard requires HTTPS at any remote reverse proxy; no deployed TLS
   configuration was inspected.
5. **External credentials and services were unavailable.** Supabase RLS,
   backup/restore, Telegram/WhatsApp live delivery, AI provider behavior and
   modem/network behavior are not live-verified.
6. **Physical safety is not established by code review.** E-stop power
   removal, sensor calibration, motor limits, pump dry-run/overcurrent
   behavior, wiring, fuse ratings and actuator fail-safe behavior need
   controlled physical acceptance.

## CI

The latest run on authoritative `main`,
[50663174919](https://github.com/shajeduzzamanenan992008inc/VYRON-X-AI-Powered-Fire-Fighting-Car/actions/runs/50663174919),
has no runner assignment or step logs. GitHub annotations explicitly report
that every job was not started because recent account payments failed or the
spending limit needs to be increased. This is an administrative admission
block, not evidence that the checked-in tests passed or failed.

## Security disposition

No current-tree credential pattern was detected. One historical match remains
documented as a synthetic test fixture and is not suppressed. The active
Python platform has automated authorization and safety coverage; the
embedded XiaoZhi-derived code remains quarantined and **must not be treated as
an authenticated, safe or production-capable service** until its missing
transport, ESP-IDF build and residual-risk gates are resolved.
