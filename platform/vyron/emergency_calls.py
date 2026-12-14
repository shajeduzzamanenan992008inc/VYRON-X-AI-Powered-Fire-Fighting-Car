"""Emergency voice calling for VYRON-X.

Every emergency call is based on real, validated telemetry. Messages contain
only facts the device actually reported. Duplicate suppression prevents a
single event from causing endless calls.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Callable, Optional

from .device import Telemetry
from .telephony import CallSeverity, TelephonyManager


class EmergencyType(str, Enum):
    FIRE_CONFIRMED = "fire_confirmed"
    FIRE_POSSIBLE = "fire_possible"
    GAS = "gas"
    OVERHEAT = "overheat"
    LOW_BATTERY = "low_battery"
    MOTOR_FAULT = "motor_fault"
    PUMP_FAULT = "pump_fault"
    WATER_LEAK = "water_leak"
    SENSOR_FAILURE = "sensor_failure"
    HARDWARE_FAULT = "hardware_fault"
    COMM_FAILURE = "comm_failure"
    ESTOP = "estop"
    OPERATOR_REQUEST = "operator_request"
    CUSTOM = "custom"


@dataclass
class EmergencyContact:
    number: str
    label: str = ""
    language: str = "en"
    priority: int = 0          # lower = higher priority
    max_attempts: int = 3
    enabled: bool = True


@dataclass
class EmergencyPolicy:
    contacts: list[EmergencyContact] = field(default_factory=list)
    retry_interval_ms: int = 30000
    cooldown_ms: int = 300000
    max_call_duration_ms: int = 60000
    sms_fallback: bool = True
    telegram_notify: bool = True
    # Event types that are allowed to bypass quiet hours.
    critical_types: set = field(default_factory=lambda: {
        EmergencyType.FIRE_CONFIRMED, EmergencyType.GAS, EmergencyType.ESTOP,
    })


@dataclass
class EmergencyEvent:
    event_id: str
    event_type: EmergencyType
    severity: CallSeverity
    telemetry: Telemetry
    timestamp_ms: int
    detail: str = ""


# Fact-based message templates. Only verified telemetry may be referenced.
MESSAGE_TEMPLATES: dict[EmergencyType, str] = {
    EmergencyType.FIRE_CONFIRMED:
        "Emergency alert from VYRON-X AI. A confirmed fire emergency has been detected. "
        "Please check the VYRON-X dashboard immediately. This is an automated emergency notification.",
    EmergencyType.FIRE_POSSIBLE:
        "Emergency alert from VYRON-X AI. A possible fire condition has been detected. "
        "The system is checking sensor readings. Please check the dashboard.",
    EmergencyType.GAS:
        "Emergency alert from VYRON-X AI. A gas or smoke warning has been detected. "
        "Please ventilate the area and check the dashboard.",
    EmergencyType.OVERHEAT:
        "Emergency alert from VYRON-X AI. The controller temperature is high. "
        "Please check the vehicle.",
    EmergencyType.LOW_BATTERY:
        "Emergency alert from VYRON-X AI. The battery voltage is low. "
        "Please charge or replace the battery.",
    EmergencyType.MOTOR_FAULT:
        "Emergency alert from VYRON-X AI. A motor fault has been detected.",
    EmergencyType.PUMP_FAULT:
        "Emergency alert from VYRON-X AI. A pump fault has been detected.",
    EmergencyType.WATER_LEAK:
        "Emergency alert from VYRON-X AI. A water leak has been detected.",
    EmergencyType.SENSOR_FAILURE:
        "Emergency alert from VYRON-X AI. A sensor failure has been detected.",
    EmergencyType.HARDWARE_FAULT:
        "Emergency alert from VYRON-X AI. A hardware fault has been detected.",
    EmergencyType.COMM_FAILURE:
        "Emergency alert from VYRON-X AI. A communication failure has been detected.",
    EmergencyType.ESTOP:
        "Emergency alert from VYRON-X AI. The emergency stop has been activated.",
    EmergencyType.OPERATOR_REQUEST:
        "This is an automated call from VYRON-X AI, requested by an operator.",
    EmergencyType.CUSTOM:
        "Emergency alert from VYRON-X AI. A custom alert has been triggered.",
}


class EmergencyCallEngine:
    def __init__(self, telephony: TelephonyManager, policy: EmergencyPolicy | None = None,
                 now_ms_fn: Callable[[], int] | None = None):
        self.telephony = telephony
        self.policy = policy or EmergencyPolicy()
        self._now = now_ms_fn or (lambda: int(time.time() * 1000)) if False else telephony.now
        self._handled_events: set[str] = set()
        self._last_event_ms: dict[str, int] = {}
        self._escalation_history: list[dict] = []

    def _now_ms(self) -> int:
        return self.telephony.now()

    # -- validation --------------------------------------------------------

    def validate_event(self, event: EmergencyEvent) -> tuple[bool, str]:
        t = event.telemetry
        if event.event_type == EmergencyType.FIRE_CONFIRMED:
            if t.fire_class not in ("A", "B", "C", "D", "K"):
                return False, "fire class not confirmed"
        if event.event_type == EmergencyType.LOW_BATTERY:
            if not t.battery_valid or t.battery_v >= 10.5:
                return False, "battery not critically low"
        if event.event_type == EmergencyType.OVERHEAT:
            if t.temperature_c <= 70.0:
                return False, "temperature not critical"
        return True, "ok"

    # -- trigger -----------------------------------------------------------

    def trigger(self, event: EmergencyEvent) -> list[str]:
        """Returns list of contact numbers called."""
        # Dedup by event id.
        if event.event_id in self._handled_events:
            return []
        valid, reason = self.validate_event(event)
        if not valid:
            self._escalation_history.append({
                "event_id": event.event_id, "action": "rejected", "reason": reason,
                "at_ms": self._now_ms(),
            })
            return []
        # Cooldown per event type.
        last = self._last_event_ms.get(event.event_type.value, 0)
        if self._now_ms() - last < self.policy.cooldown_ms:
            self._escalation_history.append({
                "event_id": event.event_id, "action": "cooldown", "reason": "cooldown active",
                "at_ms": self._now_ms(),
            })
            return []
        self._handled_events.add(event.event_id)
        self._last_event_ms[event.event_type.value] = self._now_ms()

        message = MESSAGE_TEMPLATES.get(event.event_type, MESSAGE_TEMPLATES[EmergencyType.CUSTOM])

        called: list[str] = []
        contacts = sorted(
            [c for c in self.policy.contacts if c.enabled],
            key=lambda c: c.priority,
        )
        for contact in contacts:
            severity = event.severity
            call = self.telephony.request_outgoing(
                number=contact.number,
                reason=event.event_type.value,
                severity=severity,
                event_id=event.event_id + ":" + contact.number,
                language=contact.language,
            )
            if call is not None:
                called.append(contact.number)
                self._escalation_history.append({
                    "event_id": event.event_id,
                    "action": "called",
                    "contact": contact.number,
                    "language": contact.language,
                    "at_ms": self._now_ms(),
                })
        # SMS fallback note (actual SMS handled by firmware/GSM layer).
        if self.policy.sms_fallback and not called:
            self._escalation_history.append({
                "event_id": event.event_id, "action": "sms_fallback",
                "reason": "no call placed", "at_ms": self._now_ms(),
            })
        return called

    def message_for(self, event_type: EmergencyType) -> str:
        return MESSAGE_TEMPLATES.get(event_type, MESSAGE_TEMPLATES[EmergencyType.CUSTOM])

    def escalation_history(self) -> list[dict]:
        return list(self._escalation_history)

    def reset_event(self, event_id: str) -> None:
        self._handled_events.discard(event_id)
