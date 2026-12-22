"""AI voice conversation service for VYRON-X.

The assistant only reports facts it can retrieve from the device. It never
invents sensor values or command results. Provider details are hidden behind
the VoiceProvider protocol so they can be swapped.
"""

from __future__ import annotations

import math
import re
import secrets
import time
import unicodedata
from dataclasses import dataclass, field
from typing import Callable, NoReturn, Optional, Protocol

from .device import Telemetry
from .languages import LanguageRegistry, TextLanguageDetector, should_switch
from .protocol import Command, CommandType, parse_command, ProtocolError, Reject
from .safety import SafetyGate


@dataclass
class ConversationContext:
    vehicle_id: str = "VYRON-X"
    board: str = "unknown"
    firmware: str = "unknown"
    mode: str = "manual"
    battery_v: float = 0.0
    battery_valid: bool = False
    fire_class: str = "UNKNOWN"
    flame: list[bool] = field(default_factory=lambda: [False, False, False])
    gas: bool = False
    temperature_c: float = 0.0
    motor: str = "STOP"
    pump: bool = False
    water_level_ok: bool = True
    distance_cm: int = 0
    distance_valid: bool = False
    estop: bool = False
    faults: int = 0
    fault_names: list[str] = field(default_factory=list)
    uptime_ms: int = 0
    simulated: bool = False
    gsm_signal: int = 0
    cloud_connected: bool = False

    @classmethod
    def from_telemetry(cls, t: Telemetry, vehicle_id: str = "VYRON-X",
                      board: str = "unknown", gsm_signal: int = 0,
                      cloud_connected: bool = False) -> "ConversationContext":
        from .device import fault_names
        return cls(
            vehicle_id=vehicle_id,
            firmware=t.firmware,
            mode=t.mode,
            battery_v=t.battery_v,
            battery_valid=t.battery_valid,
            fire_class=t.fire_class,
            flame=list(t.flame),
            gas=t.gas,
            temperature_c=t.temperature_c,
            motor=t.motor,
            pump=t.pump,
            water_level_ok=not t.tank_low,
            distance_cm=t.distance_cm,
            distance_valid=t.distance_valid,
            estop=t.estop,
            faults=t.faults,
            fault_names=fault_names(t.faults),
            uptime_ms=t.uptime_ms,
            simulated=t.simulated,
            gsm_signal=gsm_signal,
            cloud_connected=cloud_connected,
        )

    def summary_lines(self) -> list[str]:
        lines = []
        lines.append("Vehicle: %s, firmware: %s" % (self.vehicle_id, self.firmware))
        lines.append("Mode: %s, motor: %s" % (self.mode, self.motor))
        lines.append("Battery: %s" % ("%.2f V" % self.battery_v if self.battery_valid else "unknown"))
        lines.append("Fire class: %s, gas: %s" % (self.fire_class, "active" if self.gas else "clear"))
        lines.append("Flame sensors: %s" % (",".join("1" if x else "0" for x in self.flame)))
        lines.append("Temperature: %.1f C" % self.temperature_c)
        lines.append("Pump: %s" % ("ON" if self.pump else "off"))
        lines.append("E-stop: %s" % ("latched" if self.estop else "clear"))
        lines.append("Faults: %s" % (", ".join(self.fault_names) or "none"))
        lines.append("Simulated: %s" % self.simulated)
        return lines


class VoiceProvider(Protocol):
    def transcribe(self, audio: bytes, language_hint: str = "") -> str: ...
    def detect_language(self, audio: bytes) -> tuple[str, float]: ...
    def synthesize(self, text: str, language: str, voice: str | None = None) -> bytes: ...
    def converse(self, text: str, context: ConversationContext, language: str) -> str: ...


SENSITIVE_COMMANDS = frozenset({
    CommandType.PUMP_ON,
    CommandType.MOTION_FORWARD,
    CommandType.MOTION_BACKWARD,
    CommandType.MOTION_LEFT,
    CommandType.MOTION_RIGHT,
    CommandType.RESET,
})
_ZERO_WIDTH = dict.fromkeys(map(ord, "\u200b\u200c\u200d\ufeff"))


def normalize_text(text: str) -> str:
    """Canonical text for intent matching and confirmation binding."""
    value = unicodedata.normalize("NFKC", str(text or "")).translate(_ZERO_WIDTH)
    return re.sub(r"\s+", " ", value).strip()


class VoiceProviderError(RuntimeError):
    """A voice operation failed or returned an unusable provider response."""


class Intent:
    def __init__(self, command_type: CommandType | None, args: dict, reply_hint: str = ""):
        self.command_type = command_type
        self.args = args
        self.reply_hint = reply_hint


# Multilingual keyword -> command mapping (subset).
_KEYWORDS: dict[str, list[tuple[str, CommandType]]] = {
    "en": [
        ("battery", None),  # handled as status query
    ],
}


def parse_intent(text: str, language: str) -> Intent:
    lowered = text.lower().strip()
    # Status queries.
    if any(w in lowered for w in ("battery", "charge", "power", "ব্যাটারি", "बैटरी")):
        return Intent(None, {}, "battery")
    if any(w in lowered for w in ("fire", "flame", "আগুন", "आग")):
        return Intent(None, {}, "fire")
    if any(w in lowered for w in ("status", "state", "অবস্থা", "स्थिति")):
        return Intent(None, {}, "status")
    if any(w in lowered for w in ("temperature", "temp", "তাপমাত্রা", "तापमान")):
        return Intent(None, {}, "temperature")
    # Safety-critical phrases must be parsed before generic stop words.
    if any(w in lowered for w in (
        "emergency stop", "estop", "ইমার্জেন্সি স্টপ", "জরুরি বন্ধ",
        "आपातकालीन रोक", "emergency halt",
    )):
        return Intent(CommandType.ESTOP, {})
    if any(w in lowered for w in ("pump off", "pump stop", "পাম্প বন্ধ", "पंप बंद")):
        return Intent(CommandType.PUMP_OFF, {})
    if any(w in lowered for w in ("pump on", "start pump", "পাম্প চালু", "पंप चालू")):
        return Intent(CommandType.PUMP_ON, {})
    if any(w in lowered for w in ("stop", "halt", "থামো", "থাম", "रुको")):
        return Intent(CommandType.MOTION_STOP, {})
    if any(w in lowered for w in ("forward", "ahead", "সামনে", "आगे")):
        return Intent(CommandType.MOTION_FORWARD, {"speed": 45})
    if any(w in lowered for w in ("backward", "back", "পেছনে", "पीछे")):
        return Intent(CommandType.MOTION_BACKWARD, {"speed": 45})
    if any(w in lowered for w in ("left", "বাম", "বাঁয়ে", "बाएं")):
        return Intent(CommandType.MOTION_LEFT, {"speed": 45})
    if any(w in lowered for w in ("right", "ডান", "दाएं")):
        return Intent(CommandType.MOTION_RIGHT, {"speed": 45})
    if any(w in lowered for w in ("reset", "রিসেট", "रीसेट")):
        return Intent(CommandType.RESET, {})
    return Intent(None, {}, "unknown")


class VoiceConversationService:
    def __init__(self, provider: VoiceProvider | None = None,
                 languages: LanguageRegistry | None = None,
                 text_detector: TextLanguageDetector | None = None,
                 safety_gate: SafetyGate | None = None,
                 hub=None, pending_ttl_s: float = 60.0, clock=None):
        self.provider = provider
        self.languages = languages or LanguageRegistry()
        self.text_detector = text_detector or TextLanguageDetector(self.languages)
        self.safety_gate = safety_gate
        self.hub = hub
        self._language = "en"
        self._turns: list[dict] = []
        self._failover_provider: VoiceProvider | None = None
        self._pending: dict[str, dict] = {}
        self._pending_ttl_s = max(5.0, float(pending_ttl_s))
        self._clock = clock or time.monotonic

    def set_language(self, code: str) -> None:
        if self.languages.get(code):
            self._language = code

    @property
    def language(self) -> str:
        return self._language

    def context(self) -> ConversationContext:
        if self.hub is not None:
            try:
                t = self.hub.telemetry()
                return ConversationContext.from_telemetry(t)
            except Exception:  # nosec B110
                pass
        return ConversationContext()

    def _prune_pending(self) -> None:
        now = self._clock()
        for token in list(self._pending):
            if self._pending[token]["expires"] <= now:
                self._pending.pop(token, None)
        while len(self._pending) > 128:
            self._pending.pop(next(iter(self._pending)), None)

    def _issue_confirmation(self, intent: Intent, text: str) -> str:
        self._prune_pending()
        token = secrets.token_urlsafe(18)
        self._pending[token] = {
            "type": intent.command_type,
            "args": dict(intent.args),
            "text": text,
            "language": self._language,
            "expires": self._clock() + self._pending_ttl_s,
        }
        return token

    def _pop_confirmation(self, token: str, expected_type: CommandType,
                          text: str) -> dict | None:
        self._prune_pending()
        entry = self._pending.get(token)
        if entry is None:
            return None
        if entry["type"] != expected_type or entry["text"] != text:
            return None
        return self._pending.pop(token)

    def confirm_pending(self, token: str,
                        caller_authenticated: bool = False) -> dict:
        """Execute one previously confirmed voice/text command, once."""
        self._prune_pending()
        entry = self._pending.pop(str(token or ""), None)
        if not caller_authenticated:
            return {"reply": "Please authenticate before controlling the vehicle.",
                    "command_result": None, "confirmation_required": False,
                    "language": self._language}
        if entry is None:
            return {"reply": "Confirmation expired or invalid. Repeat the command.",
                    "command_result": None, "confirmation_required": False,
                    "language": self._language}
        command_type = entry["type"]
        command = Command(type=command_type, args=entry["args"], source="voice")
        if self.hub is None:
            return {"reply": "Device link is not available.",
                    "command_result": None, "confirmation_required": False,
                    "language": entry["language"]}
        ack = self.hub.submit(command)
        return {
            "reply": ("Command accepted: %s." % ack.detail) if ack.accepted
                     else ("Command rejected: %s." % (ack.detail or ack.reason)),
            "command_result": ack.to_dict(),
            "confirmation_required": False,
            "language": entry["language"],
            "confirmed_command": command_type.value,
        }

    def handle_text(self, text: str, caller_authenticated: bool = False,
                    require_confirmation: bool = False,
                    confirmation_token: str = "") -> dict:  # nosec B107
        """Process one user utterance (already transcribed). Returns a dict with
        language, reply text, and optional command result."""
        text = normalize_text(text)
        # Language detection.
        detected = self.text_detector.detect(text)
        switched = should_switch(self._language, detected)
        if switched:
            self._language = detected.code
        # If provider available, use LLM conversation for free-form replies.
        intent = parse_intent(text, self._language)
        reply = ""
        command_result = None

        # Status queries.
        ctx = self.context()
        if intent.reply_hint == "battery":
            if ctx.battery_valid:
                reply = "Battery is at %.2f volts." % ctx.battery_v
                if self._language == "bn":
                    reply = "ব্যাটারির চার্জ বর্তমানে %.2f ভোল্ট।" % ctx.battery_v
            else:
                reply = "Battery reading is not available."
        elif intent.reply_hint == "fire":
            if ctx.fire_class != "UNKNOWN":
                reply = "Fire class is %s. Flame sensors: %s." % (
                    ctx.fire_class, ",".join("1" if x else "0" for x in ctx.flame))
            else:
                reply = "No confirmed fire alert is currently active. Sensors are monitoring."
                if self._language == "bn":
                    reply = "এখন কোনো নিশ্চিত আগুনের সতর্কতা নেই। সেন্সর পর্যবেক্ষণ করছে।"
        elif intent.reply_hint == "temperature":
            reply = "Controller temperature is %.1f degrees Celsius." % ctx.temperature_c
        elif intent.reply_hint == "status":
            reply = " ".join(ctx.summary_lines())
        elif intent.reply_hint == "unknown":
            reply = "I did not understand that. You can ask about battery, fire, temperature or status, or give a command."
            if self._language == "bn":
                reply = "আমি বুঝতে পারিনি। ব্যাটারি, আগুন, তাপমাত্রা বা অবস্থা জিজ্ঞেস করুন, অথবা কমান্ড দিন।"
        # Commands.
        if intent.command_type is not None:
            if not caller_authenticated:
                reply = "Please authenticate before controlling the vehicle."
            else:
                if (require_confirmation and intent.command_type in SENSITIVE_COMMANDS
                        and self._pop_confirmation(confirmation_token, intent.command_type,
                                                   text) is None):
                    token = self._issue_confirmation(intent, text)
                    turn = {
                        "user": text,
                        "language": self._language,
                        "detected": detected.code,
                        "confidence": detected.confidence,
                        "switched": switched,
                        "reply": ("Confirmation required for %s. Confirm before it is sent "
                                  "to the vehicle." % intent.command_type.value),
                        "command_result": None,
                        "confirmation_required": True,
                        "confirmation_token": token,
                        "confirmation_expires_in": int(self._pending_ttl_s),
                    }
                    self._turns.append(turn)
                    return turn
                cmd = Command(type=intent.command_type, args=intent.args, source="voice")
                if self.hub is not None:
                    # Safety gate is applied inside hub.submit.
                    ack = self.hub.submit(cmd)
                    command_result = ack.to_dict()
                    if ack.accepted:
                        reply = "Command accepted: %s." % ack.detail
                    else:
                        reply = "Command rejected: %s." % (ack.detail or ack.reason)
                else:
                    reply = "Device link is not available."

        # Provider-based free-form reply (optional override).
        if self.provider is not None and intent.command_type is None and intent.reply_hint in ("unknown",):
            reply = self.provider.converse(text, ctx, self._language)

        turn = {
            "user": text,
            "language": self._language,
            "detected": detected.code,
            "confidence": detected.confidence,
            "switched": switched,
            "reply": reply,
            "command_result": command_result,
        }
        self._turns.append(turn)
        return turn

    def synthesize_reply(self, text: str) -> bytes:
        voice = self.languages.best_voice(self._language)
        failures = []
        for provider in self._providers():
            try:
                audio = provider.synthesize(text, self._language, voice)
                if not isinstance(audio, bytes) or not audio:
                    raise ValueError("empty or invalid audio response")
                return audio
            except Exception as error:
                failures.append(type(error).__name__)
        self._raise_provider_failure("speech synthesis", failures)

    def transcribe(self, audio: bytes, hint: str = "") -> str:
        if not isinstance(audio, bytes) or not audio:
            raise VoiceProviderError("speech recognition received empty or invalid audio")
        failures = []
        for provider in self._providers():
            try:
                transcript = provider.transcribe(audio, hint or self._language)
                if not isinstance(transcript, str) or not transcript.strip():
                    raise ValueError("empty or invalid transcript")
                return transcript
            except Exception as error:
                failures.append(type(error).__name__)
        self._raise_provider_failure("speech recognition", failures)

    def detect_language_audio(self, audio: bytes) -> tuple[str, float]:
        if not isinstance(audio, bytes) or not audio:
            raise VoiceProviderError("language detection received empty or invalid audio")
        failures = []
        for provider in self._providers():
            try:
                result = provider.detect_language(audio)
                if (not isinstance(result, tuple) or len(result) != 2 or
                        not isinstance(result[0], str) or not self.languages.get(result[0]) or
                        isinstance(result[1], bool) or
                        not isinstance(result[1], (int, float)) or
                        not math.isfinite(float(result[1])) or
                        not 0.0 <= float(result[1]) <= 1.0):
                    raise ValueError("invalid language detection response")
                return result[0], float(result[1])
            except Exception as error:
                failures.append(type(error).__name__)
        self._raise_provider_failure("language detection", failures)

    def _providers(self) -> tuple[VoiceProvider, ...]:
        providers = []
        for provider in (self.provider, self._failover_provider):
            if provider is not None and all(provider is not existing for existing in providers):
                providers.append(provider)
        return tuple(providers)

    @staticmethod
    def _raise_provider_failure(operation: str, failures: list[str]) -> NoReturn:
        if not failures:
            raise VoiceProviderError("%s provider is not configured" % operation)
        names = ", ".join(failures)
        raise VoiceProviderError(
            "%s failed for all configured providers (%s)" % (operation, names)
        ) from None

    def turns(self) -> list[dict]:
        return list(self._turns)

    def set_failover(self, provider: VoiceProvider) -> None:
        self._failover_provider = provider
