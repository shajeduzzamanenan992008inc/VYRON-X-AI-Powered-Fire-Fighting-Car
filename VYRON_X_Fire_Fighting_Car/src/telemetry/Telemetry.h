#pragma once
#include <Arduino.h>
#include <stdint.h>

#include "../core/EventLog.h"
#include "../core/Types.h"

namespace vyron {

/*
 * Serial telemetry: a periodic one-line status plus event dumps. Bounded
 * buffers only; nothing here allocates during normal operation.
 */
class Telemetry {
 public:
  void begin(Stream* out, uint32_t intervalMs);
  void update(uint32_t nowMs, const SystemSnapshot& snapshot,
              EventLog& events);
  void printSnapshot(const SystemSnapshot& snapshot);
  void printEvents(const EventLog& events, uint8_t limit = EventLog::CAPACITY);

 private:
  Stream* out_ = nullptr;
  uint32_t intervalMs_ = 2000;
  uint32_t lastPrintAt_ = 0;
};

}  // namespace vyron
