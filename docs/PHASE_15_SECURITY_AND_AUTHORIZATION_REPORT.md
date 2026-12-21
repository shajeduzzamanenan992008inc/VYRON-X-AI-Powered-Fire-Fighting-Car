# VYRON-X Phase 15 — Security and Authorization Report

## Architecture

- Roles: admin, operator, observer, emergency.
- Permissions are enforced server-side on every protected route.
- The browser receives role and permission lists only for UI display.
- Firmware safety remains the final authority for actuator commands.

## Protected actions

- `settings.write`: admin only.
- `archive.delete`, `archive.export`: admin only.
- `device.simulate`: admin only.
- `mcp`, `command.general`, `camera.control`, `vision.confirm`, `telegram.photo`,
  `call.control`, `voice.command`: admin/operator.
- `command.safe`: admin/operator/emergency.
- Observer has read-only access.

## Audit records

- `auth.event` records login success/failure, logout, permission denial and
  session revocation.
- Secret values, tokens and CSRF tokens are never stored in audit records.
- Auth event tests verify tokens do not appear in serialized responses.

## Session invalidation

- `DashboardSessions.revoke_all()` is called when a secret changes.
- Settings save returns `session_invalidated: true` when the secret epoch changes.

## Tests

- `tests/test_phase15_authz.py`: 10 tests, 0 failures.
- Security negative tests prove observer and emergency roles cannot issue
  unauthorized commands.
