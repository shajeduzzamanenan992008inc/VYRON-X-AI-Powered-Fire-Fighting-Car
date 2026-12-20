#pragma once
#include <stddef.h>
#include <stdint.h>

#include "../config/BoardConfig.h"

namespace vyron {

enum class EventCode : uint8_t {
  Boot = 0,
  SelfTestPass,
  SelfTestFail,
  StateChange,
  FlameDetected,
  FlameCleared,
  GasDetected,
  PumpOn,
  PumpOff,
  PumpTimeout,
  SmsQueued,
  SmsSent,
  SmsFailed,
  SmsSkipped,
  CallStarted,
  CallEnded,
  EstopPressed,
  EstopReleased,
  FaultRaised,
  FaultCleared,
  CommandRejected,
  DashboardStart,
  DashboardStop,
  Obstacle,
  ManualOverride,
  SensorSuspect,
  GsmReady,
  GsmLost,
  Count
};

const char* eventName(EventCode code);

struct Event {
  uint32_t tsMs = 0;
  EventCode code = EventCode::Boot;
  int16_t value = 0;
};

class EventLog {
 public:
  // The profile shortens the log on 2 KB targets (compact profile: 12).
  static constexpr uint8_t CAPACITY = VYRON_EVENT_LOG_CAPACITY;

  void push(EventCode code, uint32_t nowMs, int16_t value = 0);
  size_t size() const { return count_; }
  const Event& atOldest(uint8_t indexFromOldest) const;
  void clear();

 private:
  Event entries_[CAPACITY];
  uint8_t next_ = 0;
  uint8_t count_ = 0;
};

}  // namespace vyron
