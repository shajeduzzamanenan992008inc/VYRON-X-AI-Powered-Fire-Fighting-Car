"""Authenticated MCP 2024-11-05 tools backed by existing VYRON-X services."""

from __future__ import annotations

import hashlib
import json
import math
import re
import threading
import time
from collections import OrderedDict, deque

from .protocol import ALWAYS_SAFE_TYPES, CommandType

PROTOCOL_VERSION = "2024-11-05"
SESSION_TTL_SECONDS = 30 * 60
REPLAY_CACHE_LIMIT = 8192
LIFECYCLE_CACHE_LIMIT = 1024
CONTROL_WINDOW_SECONDS = 60
CONTROL_CALLS_PER_WINDOW = 30
READ_CALLS_PER_WINDOW = 120
VOICE_QUERY_CALLS_PER_WINDOW = 10
COMMAND_ID_PATTERN = r"^[A-Za-z0-9._:-]{1,64}$"
_COMMAND_ID = re.compile(COMMAND_ID_PATTERN)

_EMPTY_SCHEMA = {"type": "object", "properties": {}, "additionalProperties": False}
_OBJECT_SCHEMA = {"type": "object"}

_MOTION_TYPES = {
    CommandType.MOTION_FORWARD,
    CommandType.MOTION_BACKWARD,
    CommandType.MOTION_LEFT,
    CommandType.MOTION_RIGHT,
}
_COMMAND_ARGS = {
    command_type: ({"speed": {"type": "integer", "minimum": 0, "maximum": 100}}, ())
    for command_type in _MOTION_TYPES
}
_COMMAND_ARGS.update({
    CommandType.NOZZLE_SET: (
        {"angle": {"type": "integer", "minimum": 50, "maximum": 110}},
        ("angle",),
    ),
    CommandType.MODE_SET: (
        {"mode": {"type": "string", "enum": ["manual", "assisted", "autonomous"]}},
        ("mode",),
    ),
})


def _command_schema() -> dict:
    alternatives = []
    for command_type in CommandType:
        properties = {
            "command_id": {
                "type": "string",
                "minLength": 1,
                "maxLength": 64,
                "pattern": COMMAND_ID_PATTERN,
            },
            "type": {"const": command_type.value},
        }
        required = ["command_id", "type"]
        argument_properties, argument_required = _COMMAND_ARGS.get(command_type, ({}, ()))
        properties["args"] = {
            "type": "object",
            "properties": argument_properties,
            "additionalProperties": False,
        }
        if argument_required:
            properties["args"]["required"] = list(argument_required)
            required.append("args")
        alternatives.append({
            "type": "object",
            "properties": properties,
            "required": required,
            "additionalProperties": False,
        })
    return {"type": "object", "oneOf": alternatives}


_ACK_OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "command_id": {"type": "string"},
        "accepted": {"type": "boolean"},
        "reason": {"type": "string"},
        "detail": {"type": "string"},
        "source": {"type": "string"},
        "state": {"type": "string"},
        "safety": _OBJECT_SCHEMA,
        "device": _OBJECT_SCHEMA,
        "at_ms": {"type": "integer"},
    },
    "required": [
        "command_id", "accepted", "reason", "detail", "source", "state",
        "safety", "device", "at_ms",
    ],
    "additionalProperties": False,
}

_HEALTH_OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "state": {"type": "string"},
        "connected": {"type": "boolean"},
        "critical": {"type": "boolean"},
        "fault_names": {"type": "array", "items": {"type": "string"}},
        "uptime_ms": {"type": "integer"},
    },
    "required": ["state", "connected", "critical", "fault_names", "uptime_ms"],
    "additionalProperties": False,
}

_TOOLS = (
    {
        "name": "vehicle.get_status",
        "description": "Read the current VYRON-X telemetry and safety state.",
        "inputSchema": _EMPTY_SCHEMA,
        "outputSchema": {
            "type": "object",
            "properties": {
                "revision": {"type": "integer"},
                "server_ms": {"type": "integer"},
                "telemetry": _OBJECT_SCHEMA,
                "safety": _OBJECT_SCHEMA,
                "device_link": {"type": "string"},
                "last_event_seq": {"type": "integer"},
            },
            "required": [
                "revision", "server_ms", "telemetry", "safety",
                "device_link", "last_event_seq",
            ],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True, "destructiveHint": False},
        "_meta": {"vyron-x/authorization": "authenticated-dashboard-session"},
    },
    {
        "name": "vehicle.get_health",
        "description": "Read connection, state, critical-fault and uptime telemetry.",
        "inputSchema": _EMPTY_SCHEMA,
        "outputSchema": _HEALTH_OUTPUT_SCHEMA,
        "annotations": {"readOnlyHint": True, "destructiveHint": False},
        "_meta": {"vyron-x/authorization": "authenticated-dashboard-session"},
    },
    {
        "name": "sensors.get_all",
        "description": "Read current sensor telemetry and the firmware validity flags.",
        "inputSchema": _EMPTY_SCHEMA,
        "outputSchema": {
            "type": "object",
            "properties": {
                "flame": {
                    "type": "array", "items": {"type": "boolean"},
                    "minItems": 3, "maxItems": 3,
                },
                "gas": {"type": "boolean"},
                "fire_class": {"type": "string"},
                "battery_v": {"type": "number"},
                "battery_valid": {"type": "boolean"},
                "tank_valid": {"type": "boolean"},
                "tank_low": {"type": "boolean"},
                "distance_cm": {"type": "integer"},
                "distance_valid": {"type": "boolean"},
                "temperature_c": {"type": "number"},
                "connected": {"type": "boolean"},
                "simulated": {"type": "boolean"},
            },
            "required": [
                "flame", "gas", "fire_class", "battery_v", "battery_valid",
                "tank_valid", "tank_low", "distance_cm", "distance_valid",
                "temperature_c", "connected", "simulated",
            ],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True, "destructiveHint": False},
        "_meta": {"vyron-x/authorization": "authenticated-dashboard-session"},
    },
    {
        "name": "sensors.get_flame_status",
        "description": "Read the three flame input values and sensor-suspect fault state.",
        "inputSchema": _EMPTY_SCHEMA,
        "outputSchema": {
            "type": "object",
            "properties": {
                "sensors": {
                    "type": "array", "items": {"type": "boolean"},
                    "minItems": 3, "maxItems": 3,
                },
                "detected": {"type": "boolean"},
                "fault_suspected": {"type": "boolean"},
                "connected": {"type": "boolean"},
            },
            "required": ["sensors", "detected", "fault_suspected", "connected"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True, "destructiveHint": False},
        "_meta": {"vyron-x/authorization": "authenticated-dashboard-session"},
    },
    {
        "name": "sensors.get_distance",
        "description": "Read ultrasonic distance and its telemetry validity flag.",
        "inputSchema": _EMPTY_SCHEMA,
        "outputSchema": {
            "type": "object",
            "properties": {
                "distance_cm": {"type": "integer"},
                "valid": {"type": "boolean"},
                "connected": {"type": "boolean"},
            },
            "required": ["distance_cm", "valid", "connected"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True, "destructiveHint": False},
        "_meta": {"vyron-x/authorization": "authenticated-dashboard-session"},
    },
    {
        "name": "sensors.get_battery_status",
        "description": "Read battery voltage, validity and the firmware low-battery fault.",
        "inputSchema": _EMPTY_SCHEMA,
        "outputSchema": {
            "type": "object",
            "properties": {
                "battery_v": {"type": "number"},
                "valid": {"type": "boolean"},
                "low_fault": {"type": "boolean"},
                "connected": {"type": "boolean"},
            },
            "required": ["battery_v", "valid", "low_fault", "connected"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True, "destructiveHint": False},
        "_meta": {"vyron-x/authorization": "authenticated-dashboard-session"},
    },
    {
        "name": "vehicle.submit_command",
        "description": (
            "Submit one typed vehicle command. A unique command_id is required; "
            "Hub validation and the deterministic SafetyGate remain authoritative."
        ),
        "inputSchema": _command_schema(),
        "outputSchema": _ACK_OUTPUT_SCHEMA,
        "annotations": {
            "readOnlyHint": False,
            "destructiveHint": True,
            "idempotentHint": False,
        },
        "_meta": {
            "vyron-x/authorization": "authenticated-dashboard-session+CSRF",
            "vyron-x/safety": "Hub/SafetyGate-required",
            "vyron-x/rateLimit": "%d control requests per minute" % CONTROL_CALLS_PER_WINDOW,
        },
    },
    {
        "name": "vehicle.voice_query",
        "description": (
            "Ask the existing voice assistant a text question. This tool cannot "
            "authenticate or execute vehicle commands."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {"text": {"type": "string", "minLength": 1, "maxLength": 4000}},
            "required": ["text"],
            "additionalProperties": False,
        },
        "outputSchema": {
            "type": "object",
            "properties": {
                "reply": {"type": "string"},
                "language": {"type": "string"},
            },
            "required": ["reply", "language"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True, "destructiveHint": False},
        "_meta": {"vyron-x/authorization": "authenticated-dashboard-session"},
    },
    {
        "name": "vehicle.camera_status",
        "description": "Read optional camera preview and recording status.",
        "inputSchema": _EMPTY_SCHEMA,
        "outputSchema": _OBJECT_SCHEMA,
        "annotations": {"readOnlyHint": True, "destructiveHint": False},
        "_meta": {"vyron-x/authorization": "authenticated-dashboard-session"},
    },
)


def _reject_json_constant(value: str):
    raise ValueError("invalid JSON constant: " + value)


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON object key")
        result[key] = value
    return result


class McpService:
    """Bounded MCP endpoint state; control authority remains in Hub/SafetyGate."""

    def __init__(self, hub, voice_service=None, camera=None, clock=None):
        self.hub = hub
        self.voice_service = voice_service
        self.camera = camera
        self._clock = clock or time.monotonic
        self._lock = threading.RLock()
        self._lifecycle: dict[str, tuple[str, float]] = {}
        self._request_ids: OrderedDict[tuple[str, str], float] = OrderedDict()
        self._command_ids: OrderedDict[tuple[str, str], float] = OrderedDict()
        self._control_calls: dict[str, deque[float]] = {}
        self._tool_calls: dict[tuple[str, str], deque[float]] = {}
        self._audit = deque(maxlen=256)

    def handle(self, body: bytes, session_id: str = "test-session") -> dict | None:
        if not isinstance(session_id, str) or not session_id or len(session_id) > 128:
            return self._error(None, -32600, "Invalid session")
        try:
            request = json.loads(
                body.decode("utf-8"),
                parse_constant=_reject_json_constant,
                object_pairs_hook=_unique_object,
            )
        except (UnicodeDecodeError, ValueError):
            return self._error(None, -32700, "Parse error")

        if not isinstance(request, dict):
            return self._error(None, -32600, "Invalid Request")
        if (set(request) - {"jsonrpc", "id", "method", "params"} or
                request.get("jsonrpc") != "2.0" or
                not isinstance(request.get("method"), str)):
            return self._error(request.get("id"), -32600, "Invalid Request")

        method = request["method"]
        request_id = request.get("id")
        if "id" in request and not self._valid_id(request_id):
            return self._error(None, -32600, "Invalid request ID")
        params = request.get("params", {})
        if not isinstance(params, dict):
            return self._error(request_id, -32602, "Invalid params")

        if "id" not in request:
            if method == "notifications/initialized":
                self._mark_initialized(session_id)
            return None
        if method.startswith("notifications/"):
            return self._error(request_id, -32600, "Notifications must not include an id")

        request_reservation = self._reserve_request(session_id, request_id)
        if request_reservation == "duplicate":
            return self._error(request_id, -32600, "Duplicate request id")
        if request_reservation == "full":
            return self._error(request_id, -32000, "Request replay cache is full")

        if method == "initialize":
            return self._initialize(session_id, request_id, params)
        if method == "ping":
            return self._result(request_id, {})
        if not self._is_initialized(session_id):
            return self._error(request_id, -32002, "Server not initialized")
        if method == "tools/list":
            if set(params) - {"cursor", "_meta"} or params.get("cursor") not in (None, ""):
                return self._error(request_id, -32602, "Invalid cursor")
            return self._result(request_id, {"tools": self._registered_tools()})
        if method == "tools/call":
            return self._call_tool(session_id, request_id, params)
        return self._error(request_id, -32601, "Method not found")

    def _initialize(self, session_id: str, request_id, params: dict) -> dict:
        requested_version = params.get("protocolVersion")
        capabilities = params.get("capabilities")
        client_info = params.get("clientInfo")
        if (not isinstance(requested_version, str) or
                not isinstance(capabilities, dict) or
                not isinstance(client_info, dict) or
                not isinstance(client_info.get("name"), str) or
                not isinstance(client_info.get("version"), str)):
            return self._error(request_id, -32602, "Invalid initialize parameters")

        with self._lock:
            self._prune_locked()
            if (session_id not in self._lifecycle and
                    len(self._lifecycle) >= LIFECYCLE_CACHE_LIMIT):
                return self._error(request_id, -32000, "MCP session capacity reached")
            self._lifecycle[session_id] = (
                "initializing", self._clock() + SESSION_TTL_SECONDS
            )
        return self._result(request_id, {
            "protocolVersion": PROTOCOL_VERSION,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": "vyron-x", "version": "0.2"},
        })

    @staticmethod
    def _valid_id(value) -> bool:
        if isinstance(value, bool):
            return False
        if isinstance(value, str):
            return bool(value) and len(value) <= 128
        if isinstance(value, int):
            return True
        return isinstance(value, float) and math.isfinite(value)

    @staticmethod
    def _request_key(request_id) -> str:
        return "%s:%s" % (type(request_id).__name__, request_id)

    @staticmethod
    def _result(request_id, result: dict) -> dict:
        return {"jsonrpc": "2.0", "id": request_id, "result": result}

    @staticmethod
    def _error(request_id, code: int, message: str) -> dict:
        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "error": {"code": code, "message": message},
        }

    @staticmethod
    def _tool_result(request_id, value, is_error: bool = False) -> dict:
        text = value if isinstance(value, str) else json.dumps(
            value, ensure_ascii=False, separators=(",", ":"), allow_nan=False
        )
        result = {
            "content": [{"type": "text", "text": text}],
            "isError": is_error,
        }
        if not is_error and isinstance(value, dict):
            result["structuredContent"] = value
        return McpService._result(request_id, result)

    def _prune_locked(self) -> None:
        now = self._clock()
        self._lifecycle = {
            session: state for session, state in self._lifecycle.items()
            if state[1] > now
        }
        for cache in (self._request_ids, self._command_ids):
            while cache:
                _, expires = next(iter(cache.items()))
                if expires > now:
                    break
                cache.popitem(last=False)
        for session, calls in list(self._control_calls.items()):
            while calls and calls[0] <= now - CONTROL_WINDOW_SECONDS:
                calls.popleft()
            if not calls:
                self._control_calls.pop(session, None)
        for key, calls in list(self._tool_calls.items()):
            while calls and calls[0] <= now - CONTROL_WINDOW_SECONDS:
                calls.popleft()
            if not calls:
                self._tool_calls.pop(key, None)

    def _reserve_request(self, session_id: str, request_id) -> str | None:
        key = (session_id, self._request_key(request_id))
        with self._lock:
            self._prune_locked()
            if key in self._request_ids:
                return "duplicate"
            if len(self._request_ids) >= REPLAY_CACHE_LIMIT:
                return "full"
            self._request_ids[key] = self._clock() + SESSION_TTL_SECONDS
            return None

    def _is_initialized(self, session_id: str) -> bool:
        with self._lock:
            self._prune_locked()
            state = self._lifecycle.get(session_id)
            return bool(state and state[0] == "initialized")

    def _mark_initialized(self, session_id: str) -> None:
        with self._lock:
            self._prune_locked()
            state = self._lifecycle.get(session_id)
            if state and state[0] == "initializing":
                self._lifecycle[session_id] = (
                    "initialized", self._clock() + SESSION_TTL_SECONDS
                )

    def _reserve_command(self, session_id: str, command_id: str) -> bool:
        key = (session_id, command_id)
        with self._lock:
            self._prune_locked()
            if key in self._command_ids or len(self._command_ids) >= REPLAY_CACHE_LIMIT:
                return False
            self._command_ids[key] = self._clock() + SESSION_TTL_SECONDS
            return True

    def _allow_control(self, session_id: str, command_type: CommandType) -> bool:
        if command_type in ALWAYS_SAFE_TYPES:
            return True
        now = self._clock()
        with self._lock:
            self._prune_locked()
            calls = self._control_calls.setdefault(session_id, deque())
            if len(calls) >= CONTROL_CALLS_PER_WINDOW:
                return False
            calls.append(now)
            return True

    def _allow_tool_call(self, session_id: str, name: str) -> bool:
        limit = (
            VOICE_QUERY_CALLS_PER_WINDOW
            if name == "vehicle.voice_query"
            else READ_CALLS_PER_WINDOW
        )
        key = (session_id, name)
        now = self._clock()
        with self._lock:
            self._prune_locked()
            calls = self._tool_calls.setdefault(key, deque())
            if len(calls) >= limit:
                return False
            calls.append(now)
            return True

    def _audit_tool(
        self, session_id: str, name: str, outcome: str, detail: str = ""
    ) -> None:
        session_hash = hashlib.sha256(session_id.encode()).hexdigest()[:12]
        with self._lock:
            self._audit.append({
                "at_ms": int(self._clock() * 1000),
                "session": session_hash,
                "tool": name,
                "outcome": outcome,
                "detail": detail[:160],
            })

    def _tool_error(
        self, session_id: str, request_id, name: str, message: str,
        code: int = -32602,
    ) -> dict:
        self._audit_tool(session_id, name, "rejected", message)
        return self._error(request_id, code, message)

    def recent_activity(self) -> list[dict]:
        with self._lock:
            return [dict(entry) for entry in self._audit]

    def status(self) -> dict:
        return {
            "protocol_version": PROTOCOL_VERSION,
            "tools": [tool["name"] for tool in self._registered_tools()],
            "recent_activity": self.recent_activity(),
        }

    def _registered_tools(self) -> list[dict]:
        return [
            tool for tool in _TOOLS
            if (tool["name"] != "vehicle.voice_query" or self.voice_service is not None)
            and (tool["name"] != "vehicle.camera_status" or self.camera is not None)
        ]

    def _call_tool(self, session_id: str, request_id, params: dict) -> dict:
        name = params.get("name")
        arguments = params.get("arguments", {})
        if not isinstance(name, str):
            return self._error(request_id, -32602, "Invalid tool name or arguments")
        if name not in {tool["name"] for tool in self._registered_tools()}:
            return self._tool_error(
                session_id, request_id, name, "Unknown tool: " + name
            )
        if (set(params) - {"name", "arguments", "_meta"} or
                not isinstance(arguments, dict)):
            return self._tool_error(
                session_id, request_id, name, "Invalid tool name or arguments"
            )
        if (name != "vehicle.submit_command" and
                not self._allow_tool_call(session_id, name)):
            return self._tool_error(
                session_id, request_id, name, "Tool rate limit exceeded", -32005
            )

        if name == "vehicle.get_status":
            if arguments:
                return self._tool_error(
                    session_id, request_id, name, "This tool takes no arguments"
                )
            snapshot = self.hub.snapshot()
            self._audit_tool(session_id, name, "read")
            return self._tool_result(request_id, snapshot)

        if name in {
            "vehicle.get_health",
            "sensors.get_all",
            "sensors.get_flame_status",
            "sensors.get_distance",
            "sensors.get_battery_status",
        }:
            if arguments:
                return self._tool_error(
                    session_id, request_id, name, "This tool takes no arguments"
                )
            telemetry = self.hub.telemetry().to_dict()
            fault_names = telemetry["fault_names"]
            if name == "vehicle.get_health":
                read_only_values = {
                    "state": telemetry["state"],
                    "connected": telemetry["connected"],
                    "critical": telemetry["critical"],
                    "fault_names": fault_names,
                    "uptime_ms": telemetry["uptime_ms"],
                }
            elif name == "sensors.get_all":
                read_only_values = {
                    key: telemetry[key] for key in (
                        "flame", "gas", "fire_class", "battery_v", "battery_valid",
                        "tank_valid", "tank_low", "distance_cm", "distance_valid",
                        "temperature_c", "connected", "simulated",
                    )
                }
            elif name == "sensors.get_flame_status":
                read_only_values = {
                    "sensors": telemetry["flame"],
                    "detected": any(telemetry["flame"]),
                    "fault_suspected": "SENSOR_SUSPECT" in fault_names,
                    "connected": telemetry["connected"],
                }
            elif name == "sensors.get_distance":
                read_only_values = {
                    "distance_cm": telemetry["distance_cm"],
                    "valid": telemetry["distance_valid"],
                    "connected": telemetry["connected"],
                }
            else:
                read_only_values = {
                    "battery_v": telemetry["battery_v"],
                    "valid": telemetry["battery_valid"],
                    "low_fault": "BATTERY_LOW" in fault_names,
                    "connected": telemetry["connected"],
                }
            self._audit_tool(session_id, name, "read")
            return self._tool_result(request_id, read_only_values)

        if name == "vehicle.submit_command":
            command_type_raw = arguments.get("type")
            command_args = arguments.get("args", {})
            command_id = arguments.get("command_id")
            if (set(arguments) - {"type", "args", "command_id"} or
                    not isinstance(command_type_raw, str) or
                    not isinstance(command_args, dict) or
                    not isinstance(command_id, str) or
                    not _COMMAND_ID.fullmatch(command_id)):
                return self._tool_error(
                    session_id, request_id, name, "Invalid command arguments"
                )
            try:
                command_type = CommandType(command_type_raw)
            except ValueError:
                return self._tool_error(
                    session_id, request_id, name, "Unknown command type"
                )

            if not self._reserve_command(session_id, command_id):
                result = {
                    "command_id": command_id,
                    "accepted": False,
                    "reason": "REPLAYED_COMMAND",
                    "detail": "command_id was already used or replay storage is full",
                }
                self._audit_tool(session_id, name, "rejected", "REPLAYED_COMMAND")
                return self._tool_result(request_id, result, is_error=True)
            if not self._allow_control(session_id, command_type):
                result = {
                    "command_id": command_id,
                    "accepted": False,
                    "reason": "RATE_LIMITED",
                    "detail": "control request rate limit exceeded",
                }
                self._audit_tool(session_id, name, "rejected", "RATE_LIMITED")
                return self._tool_result(request_id, result, is_error=True)

            ack = self.hub.submit_payload({
                "type": command_type.value,
                "args": command_args,
                "command_id": command_id,
            }, source="mcp").to_dict()
            self._audit_tool(
                session_id,
                name,
                "accepted" if ack["accepted"] else "rejected",
                str(ack["reason"]),
            )
            return self._tool_result(request_id, ack, is_error=not ack["accepted"])

        if name == "vehicle.voice_query":
            text = arguments.get("text")
            if (set(arguments) != {"text"} or not isinstance(text, str) or
                    not text.strip() or len(text) > 4000):
                return self._tool_error(
                    session_id, request_id, name,
                    "text must be 1..4000 characters",
                )
            if self.voice_service is None:
                return self._tool_error(
                    session_id, request_id, name, "Unknown tool: " + name
                )
            from .cloud_ai import AIProviderError
            try:
                turn = self.voice_service.handle_text(text, caller_authenticated=False)
            except AIProviderError as error:
                self._audit_tool(session_id, name, "error", "AI provider failure")
                return self._tool_result(request_id, str(error), is_error=True)
            self._audit_tool(session_id, name, "completed")
            return self._tool_result(request_id, {
                "reply": turn.get("reply", ""),
                "language": turn.get("language", ""),
            })

        if name == "vehicle.camera_status":
            if arguments:
                return self._tool_error(
                    session_id, request_id, name, "This tool takes no arguments"
                )
            if self.camera is None:
                return self._tool_error(
                    session_id, request_id, name, "Unknown tool: " + name
                )
            status = self.camera.status()
            visible_keys = {
                "configured", "ffmpeg_available", "preview_running",
                "frame_available", "frame_age_seconds", "recording",
                "record_started_at", "last_error",
            }
            self._audit_tool(session_id, name, "read")
            return self._tool_result(
                request_id,
                {key: value for key, value in status.items() if key in visible_keys},
            )

        self._audit_tool(session_id, name, "rejected", "unknown tool")
        return self._error(request_id, -32602, "Unknown tool: " + name)
