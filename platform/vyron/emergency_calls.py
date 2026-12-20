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
from .telephony import CallOutcome, CallSeverity, TelephonyManager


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
    """Queue emergency calls sequentially; never launch parallel calls.

    A contact that answers ends escalation for that event. Busy, failed and
    unanswered calls retry the same contact up to its own max_attempts, then
    move to the next priority contact. The engine never claims that speech was
    delivered: audio playback requires a separately validated audio gateway.
    """

    def __init__(self, telephony: TelephonyManager, policy: EmergencyPolicy | None = None,
                 now_ms_fn: Callable[[], int] | None = None):
        self.telephony = telephony
        self.policy = policy or EmergencyPolicy()
        self._now = now_ms_fn or telephony.now
        self._handled_events: set[str] = set()
        self._last_event_ms: dict[str, int] = {}
        self._escalation_history: list[dict] = []
        self._plans: dict[str, dict] = {}

    def _now_ms(self) -> int:
        return int(self._now())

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

    # -- trigger and sequential escalation -------------------------------

    def trigger(self, event: EmergencyEvent) -> list[str]:
        """Queue an event and immediately attempt only its highest-priority contact."""
        if event.event_id in self._handled_events:
            return []
        valid, reason = self.validate_event(event)
        if not valid:
            self._escalation_history.append({
                "event_id": event.event_id, "action": "rejected",
                "reason": reason, "at_ms": self._now_ms(),
            })
            return []

        now = self._now_ms()
        last = self._last_event_ms.get(event.event_type.value)
        if last is not None and now - last < self.policy.cooldown_ms:
            self._escalation_history.append({
                "event_id": event.event_id, "action": "cooldown",
                "reason": "cooldown active", "at_ms": now,
            })
            return []

        self._handled_events.add(event.event_id)
        self._last_event_ms[event.event_type.value] = now
        contacts = sorted(
            [c for c in self.policy.contacts if c.enabled],
            key=lambda c: c.priority,
        )
        if not contacts:
            self._record_fallback(event.event_id, "no emergency contacts configured")
            return []

        if self.telephony.backend is None:
            self._record_fallback(event.event_id, "telephony backend unavailable")
            return []

        plan = {
            "event": event,
            "contacts": contacts,
            "index": 0,
            "attempts": 0,
            "last_attempt_ms": 0,
            "active_call_id": "",
        }
        self._plans[event.event_id] = plan
        return self._attempt_current(event.event_id, plan)

    def _attempt_current(self, event_id: str, plan: dict) -> list[str]:
        if self.telephony.active_call() is not None:
            return []
        contacts = plan["contacts"]
        while plan["index"] < len(contacts):
            contact = contacts[plan["index"]]
            maximum = max(1, int(contact.max_attempts))
            if plan["attempts"] >= maximum:
                plan["index"] += 1
                plan["attempts"] = 0
                plan["last_attempt_ms"] = 0
                continue

            now = self._now_ms()
            if plan["attempts"] and now - plan["last_attempt_ms"] < self.policy.retry_interval_ms:
                return []

            plan["attempts"] += 1
            plan["last_attempt_ms"] = now
            call = self.telephony.request_outgoing(
                number=contact.number,
                reason=plan["event"].event_type.value,
                severity=plan["event"].severity,
                event_id=event_id + ":" + contact.number + ":" + str(plan["attempts"]),
                language=contact.language,
            )
            if call is not None:
                plan["active_call_id"] = call.call_id
                self._escalation_history.append({
                    "event_id": event_id, "action": "called",
                    "contact": contact.number, "language": contact.language,
                    "attempt": plan["attempts"], "at_ms": now,
                })
                return [contact.number]

            self._escalation_history.append({
                "event_id": event_id, "action": "call_rejected",
                "contact": contact.number, "attempt": plan["attempts"],
                "at_ms": now,
            })
            if self.telephony.active_call() is not None:
                return []
            # A rejected request (e.g. contact cooldown) is retried through
            # the same bounded schedule rather than bypassing priority.
            return []
        self._plans.pop(event_id, None)
        self._record_fallback(event_id, "all emergency contacts exhausted")
        return []

    def update(self) -> None:
        """Advance pending escalations after calls finish; call from the server poll."""
        now = self._now_ms()
        for event_id, plan in list(self._plans.items()):
            active = self.telephony.active_call()
            active_id = plan["active_call_id"]

            if active is not None:
                if active.call_id == active_id:
                    if active.state.value == "ACTIVE":
                        self._escalation_history.append({
                            "event_id": event_id, "action": "contact_connected",
                            "contact": active.number, "at_ms": now,
                        })
                        self._plans.pop(event_id, None)
                    continue
                # Another operator call owns the single modem; wait until free.
                continue

            previous = next(
                (call for call in reversed(self.telephony.calls())
                 if call.call_id == active_id),
                None,
            ) if active_id else None
            if previous is not None and previous.outcome == CallOutcome.COMPLETED:
                self._escalation_history.append({
                    "event_id": event_id, "action": "contact_completed",
                    "contact": previous.number, "at_ms": now,
                })
                self._plans.pop(event_id, None)
                continue

            if active_id:
                contact = plan["contacts"][plan["index"]]
                self._escalation_history.append({
                    "event_id": event_id, "action": "attempt_finished",
                    "contact": contact.number,
                    "outcome": previous.outcome.value if previous and previous.outcome else "unknown",
                    "attempt": plan["attempts"], "at_ms": now,
                })
                plan["active_call_id"] = ""
                if plan["attempts"] >= max(1, int(contact.max_attempts)):
                    plan["index"] += 1
                    plan["attempts"] = 0
                    plan["last_attempt_ms"] = 0

            self._attempt_current(event_id, plan)

    def _record_fallback(self, event_id: str, reason: str) -> None:
        if self.policy.sms_fallback:
            self._escalation_history.append({
                "event_id": event_id, "action": "sms_fallback",
                "reason": reason, "at_ms": self._now_ms(),
            })

    def message_for(self, event_type: EmergencyType) -> str:
        return MESSAGE_TEMPLATES.get(event_type, MESSAGE_TEMPLATES[EmergencyType.CUSTOM])

    def escalation_history(self) -> list[dict]:
        return list(self._escalation_history)

    def pending_events(self) -> list[str]:
        return list(self._plans)

    def reset_event(self, event_id: str) -> None:
        self._handled_events.discard(event_id)
        self._plans.pop(event_id, None)
