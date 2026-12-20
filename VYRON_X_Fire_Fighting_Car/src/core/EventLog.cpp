#include "EventLog.h"

#include "Text.h"

namespace vyron {

const char* eventName(EventCode code) {
  static char buffer[20];
  switch (code) {
    case EventCode::Boot: return text::copy(PSTR("BOOT"), buffer, sizeof(buffer));
    case EventCode::SelfTestPass: return text::copy(PSTR("SELFTEST_PASS"), buffer, sizeof(buffer));
    case EventCode::SelfTestFail: return text::copy(PSTR("SELFTEST_FAIL"), buffer, sizeof(buffer));
    case EventCode::StateChange: return text::copy(PSTR("STATE_CHANGE"), buffer, sizeof(buffer));
    case EventCode::FlameDetected: return text::copy(PSTR("FLAME_DETECTED"), buffer, sizeof(buffer));
    case EventCode::FlameCleared: return text::copy(PSTR("FLAME_CLEARED"), buffer, sizeof(buffer));
    case EventCode::GasDetected: return text::copy(PSTR("GAS_DETECTED"), buffer, sizeof(buffer));
    case EventCode::PumpOn: return text::copy(PSTR("PUMP_ON"), buffer, sizeof(buffer));
    case EventCode::PumpOff: return text::copy(PSTR("PUMP_OFF"), buffer, sizeof(buffer));
    case EventCode::PumpTimeout: return text::copy(PSTR("PUMP_TIMEOUT"), buffer, sizeof(buffer));
    case EventCode::SmsQueued: return text::copy(PSTR("SMS_QUEUED"), buffer, sizeof(buffer));
    case EventCode::SmsSent: return text::copy(PSTR("SMS_SENT"), buffer, sizeof(buffer));
    case EventCode::SmsFailed: return text::copy(PSTR("SMS_FAILED"), buffer, sizeof(buffer));
    case EventCode::SmsSkipped: return text::copy(PSTR("SMS_SKIPPED"), buffer, sizeof(buffer));
    case EventCode::CallStarted: return text::copy(PSTR("CALL_STARTED"), buffer, sizeof(buffer));
    case EventCode::CallEnded: return text::copy(PSTR("CALL_ENDED"), buffer, sizeof(buffer));
    case EventCode::EstopPressed: return text::copy(PSTR("ESTOP_PRESSED"), buffer, sizeof(buffer));
    case EventCode::EstopReleased: return text::copy(PSTR("ESTOP_RELEASED"), buffer, sizeof(buffer));
    case EventCode::FaultRaised: return text::copy(PSTR("FAULT_RAISED"), buffer, sizeof(buffer));
    case EventCode::FaultCleared: return text::copy(PSTR("FAULT_CLEARED"), buffer, sizeof(buffer));
    case EventCode::CommandRejected: return text::copy(PSTR("COMMAND_REJECTED"), buffer, sizeof(buffer));
    case EventCode::DashboardStart: return text::copy(PSTR("DASHBOARD_START"), buffer, sizeof(buffer));
    case EventCode::DashboardStop: return text::copy(PSTR("DASHBOARD_STOP"), buffer, sizeof(buffer));
    case EventCode::Obstacle: return text::copy(PSTR("OBSTACLE"), buffer, sizeof(buffer));
    case EventCode::ManualOverride: return text::copy(PSTR("MANUAL_OVERRIDE"), buffer, sizeof(buffer));
    case EventCode::SensorSuspect: return text::copy(PSTR("SENSOR_SUSPECT"), buffer, sizeof(buffer));
    case EventCode::GsmReady: return text::copy(PSTR("GSM_READY"), buffer, sizeof(buffer));
    case EventCode::GsmLost: return text::copy(PSTR("GSM_LOST"), buffer, sizeof(buffer));
    default: return text::copy(PSTR("UNKNOWN"), buffer, sizeof(buffer));
  }
}

void EventLog::push(EventCode code, uint32_t nowMs, int16_t value) {
  entries_[next_].tsMs = nowMs;
  entries_[next_].code = code;
  entries_[next_].value = value;
  next_ = static_cast<uint8_t>((next_ + 1) % CAPACITY);
  if (count_ < CAPACITY) ++count_;
}

const Event& EventLog::atOldest(uint8_t indexFromOldest) const {
  uint8_t start = (count_ < CAPACITY) ? 0 : next_;
  return entries_[static_cast<uint8_t>((start + indexFromOldest) % CAPACITY)];
}

void EventLog::clear() {
  next_ = 0;
  count_ = 0;
}

}  // namespace vyron
