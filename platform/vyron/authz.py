"""Role-based authorization for VYRON-X dashboard and transports.

The server enforces these permissions on every protected route. The browser
uses the returned role only to hide controls it cannot use; it is never the
authority. Firmware safety remains the final authority for actuator commands.

Roles:
  admin     - full dashboard, settings, secret management, destructive actions
  operator  - vehicle control, camera, vision confirmation, calls, messaging
  emergency - read-only plus stop/estop/pump-off only
  observer  - read-only

Tokens are configured with VYRON_DASHBOARD_TOKEN (admin) and optional
VYRON_OPERATOR_TOKEN, VYRON_OBSERVER_TOKEN and VYRON_EMERGENCY_TOKEN. Tokens
must be distinct, non-placeholder values.
"""

from __future__ import annotations

import hmac
import os

from .protocol import CommandType, ALWAYS_SAFE_TYPES

ROLES = ("admin", "operator", "observer", "emergency")
PLACEHOLDER_PREFIX = "CHANGE_ME"
MIN_SECONDARY_TOKEN_LENGTH = 8

ROLE_ENV = {
    "operator": "VYRON_OPERATOR_TOKEN",
    "observer": "VYRON_OBSERVER_TOKEN",
    "emergency": "VYRON_EMERGENCY_TOKEN",
}

PERMISSIONS: dict[str, frozenset[str]] = {
    "state.read": frozenset(ROLES),
    "archive.read": frozenset(ROLES),
    "session.read": frozenset(ROLES),
    "settings.read": frozenset({"admin"}),
    "settings.write": frozenset({"admin"}),
    "auth.audit.read": frozenset({"admin"}),
    "archive.export": frozenset({"admin"}),
    "archive.delete": frozenset({"admin"}),
    "media.delete": frozenset({"admin"}),
    "device.simulate": frozenset({"admin"}),
    "mcp": frozenset({"admin", "operator"}),
    "command.general": frozenset({"admin", "operator"}),
    "command.safe": frozenset({"admin", "operator", "emergency"}),
    "call.control": frozenset({"admin", "operator"}),
    "camera.control": frozenset({"admin", "operator"}),
    "vision.confirm": frozenset({"admin", "operator"}),
    "telegram.photo": frozenset({"admin", "operator"}),
    "voice.command": frozenset({"admin", "operator"}),
}

# The emergency role may only reduce risk, never move or spray.
EMERGENCY_COMMANDS = frozenset(ALWAYS_SAFE_TYPES)
READ_ONLY_PERMISSIONS = ("state.read", "archive.read", "session.read")


class AuthConfigError(ValueError):
    pass


def can(role: str | None, permission: str) -> bool:
    allowed = PERMISSIONS.get(permission)
    return bool(role and allowed and role in allowed)


def valid_role(role: str | None) -> bool:
    return role in ROLES


def command_allowed(role: str | None, command_type: CommandType | None) -> bool:
    """Return True only when this role may submit this exact command type."""
    if not valid_role(role) or command_type is None:
        return False
    if role == "observer":
        return False
    if role == "emergency":
        return command_type in EMERGENCY_COMMANDS
    return can(role, "command.general")


def role_permissions(role: str) -> list[str]:
    return sorted(name for name, allowed in PERMISSIONS.items() if role in allowed)


def allowed_commands(role: str | None) -> list[str]:
    return [
        command.value for command in CommandType
        if command_allowed(role, command)
    ]


def load_role_tokens(primary: str, env=None) -> dict[str, str]:
    """Build a token -> role map from the admin token and optional role tokens."""
    env = os.environ if env is None else env
    primary = str(primary or "").strip()
    if not primary:
        raise AuthConfigError("VYRON_DASHBOARD_TOKEN is not set")
    if primary.startswith(PLACEHOLDER_PREFIX):
        raise AuthConfigError("VYRON_DASHBOARD_TOKEN is still a placeholder")
    tokens = {"admin": primary}
    for role, name in ROLE_ENV.items():
        value = str(env.get(name) or "").strip()
        if not value:
            continue
        if value.startswith(PLACEHOLDER_PREFIX):
            raise AuthConfigError("%s is still a placeholder" % name)
        if len(value) < MIN_SECONDARY_TOKEN_LENGTH:
            raise AuthConfigError("%s is too short" % name)
        if any(hmac.compare_digest(value.encode(), other.encode())
               for other in tokens.values()):
            raise AuthConfigError("%s must not reuse another dashboard token" % name)
        tokens[role] = value
    return tokens


def match_role(supplied: str, token_roles: dict[str, str]) -> str | None:
    """Constant-time token comparison. Returns the matching role or None."""
    candidate = str(supplied or "")
    if not candidate:
        return None
    matched = None
    for role, expected in token_roles.items():
        if hmac.compare_digest(candidate.encode(), expected.encode()):
            matched = role
    return matched
