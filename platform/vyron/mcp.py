"""Authenticated MCP JSON-RPC tools for the existing VYRON-X services."""

from __future__ import annotations

import json
import math


_EMPTY_SCHEMA = {"type": "object", "properties": {}, "additionalProperties": False}
_TOOLS = (
    {
        "name": "vehicle.get_status",
        "description": "Read the current VYRON-X telemetry and safety state.",
        "inputSchema": _EMPTY_SCHEMA,
    },
    {
        "name": "vehicle.submit_command",
        "description": (
            "Submit one typed vehicle command. All commands pass through the "
            "existing protocol validation and SafetyGate."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "type": {"type": "string"},
                "args": {"type": "object"},
            },
            "required": ["type"],
            "additionalProperties": False,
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
            "properties": {"text": {"type": "string", "maxLength": 4000}},
            "required": ["text"],
            "additionalProperties": False,
        },
    },
    {
        "name": "vehicle.camera_status",
        "description": "Read optional camera preview and recording status.",
        "inputSchema": _EMPTY_SCHEMA,
    },
)


def _reject_json_constant(value: str):
    raise ValueError("invalid JSON constant: " + value)


class McpService:
    """Small MCP 2024-11-05 tools surface backed by Hub, voice, and camera."""

    def __init__(self, hub, voice_service=None, camera=None):
        self.hub = hub
        self.voice_service = voice_service
        self.camera = camera

    def handle(self, body: bytes) -> dict | None:
        try:
            request = json.loads(
                body.decode("utf-8"),
                parse_constant=_reject_json_constant,
            )
        except (UnicodeDecodeError, ValueError):
            return self._error(None, -32700, "Parse error")

        if not isinstance(request, dict):
            return self._error(None, -32600, "Invalid Request")
        if request.get("jsonrpc") != "2.0" or not isinstance(request.get("method"), str):
            return self._error(request.get("id"), -32600, "Invalid Request")
        request_id = request.get("id")
        if "id" not in request:
            return None
        if not self._valid_id(request_id):
            return self._error(None, -32600, "Invalid request ID")

        method = request["method"]
        if method.startswith("notifications/"):
            return None
        params = request.get("params", {})
        if not isinstance(params, dict):
            return self._error(request_id, -32602, "Invalid params")

        if method == "initialize":
            requested_version = params.get("protocolVersion")
            if requested_version not in (None, "2024-11-05"):
                return self._error(request_id, -32602, "Unsupported protocol version")
            return self._result(request_id, {
                "protocolVersion": "2024-11-05",
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "vyron-x", "version": "0.1"},
            })
        if method == "tools/list":
            if params.get("cursor") not in (None, ""):
                return self._error(request_id, -32602, "Invalid cursor")
            return self._result(request_id, {"tools": list(_TOOLS)})
        if method == "tools/call":
            return self._call_tool(request_id, params)
        return self._error(request_id, -32601, "Method not found")

    @staticmethod
    def _valid_id(value) -> bool:
        if isinstance(value, bool):
            return False
        if isinstance(value, str):
            return True
        if isinstance(value, int):
            return True
        return isinstance(value, float) and math.isfinite(value)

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
        return McpService._result(request_id, {
            "content": [{"type": "text", "text": text}],
            "isError": is_error,
        })

    def _call_tool(self, request_id, params: dict) -> dict:
        name = params.get("name")
        arguments = params.get("arguments", {})
        if not isinstance(name, str) or not isinstance(arguments, dict):
            return self._error(request_id, -32602, "Invalid tool name or arguments")

        if name == "vehicle.get_status":
            if arguments:
                return self._error(request_id, -32602, "This tool takes no arguments")
            return self._tool_result(request_id, self.hub.snapshot())

        if name == "vehicle.submit_command":
            command_type = arguments.get("type")
            command_args = arguments.get("args", {})
            if (not isinstance(command_type, str) or
                    not isinstance(command_args, dict) or
                    set(arguments) - {"type", "args"}):
                return self._error(request_id, -32602, "Invalid command arguments")
            ack = self.hub.submit_payload(
                {"type": command_type, "args": command_args}, source="mcp"
            ).to_dict()
            return self._tool_result(request_id, ack, is_error=not ack["accepted"])

        if name == "vehicle.voice_query":
            text = arguments.get("text")
            if (set(arguments) != {"text"} or not isinstance(text, str) or
                    not text.strip() or len(text) > 4000):
                return self._error(request_id, -32602, "text must be 1..4000 characters")
            if self.voice_service is None:
                return self._tool_result(
                    request_id, "Voice service is unavailable.", is_error=True
                )
            from .cloud_ai import AIProviderError
            try:
                turn = self.voice_service.handle_text(text, caller_authenticated=False)
            except AIProviderError as error:
                return self._tool_result(request_id, str(error), is_error=True)
            return self._tool_result(request_id, {
                "reply": turn.get("reply", ""),
                "language": turn.get("language", ""),
            })

        if name == "vehicle.camera_status":
            if arguments:
                return self._error(request_id, -32602, "This tool takes no arguments")
            if self.camera is None:
                return self._tool_result(request_id, {"configured": False})
            status = self.camera.status()
            visible_keys = {
                "configured", "ffmpeg_available", "preview_running",
                "frame_available", "frame_age_seconds", "recording",
                "record_started_at", "recordings", "last_error",
            }
            return self._tool_result(
                request_id,
                {key: value for key, value in status.items() if key in visible_keys},
            )

        return self._error(request_id, -32602, "Unknown tool: " + name)
