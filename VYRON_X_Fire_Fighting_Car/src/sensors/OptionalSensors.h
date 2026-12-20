#pragma once
#include <stdint.h>

#include "../config/BoardConfig.h"

namespace vyron {

struct OptionalReport {
  bool batteryValid = false;
  float batteryVoltage = 0.0f;
  bool batteryLow = false;
  bool tankValid = false;
  bool tankLow = false;
  bool distanceValid = false;
  uint16_t distanceCm = 0;
  bool temperatureValid = false;
  float temperatureC = 0.0f;
};

/*
 * Optional sensors. Each read is guarded by a compile-time feature flag, so an
 * absent sensor never breaks the base system. Readings are throttled to keep
 * the loop non-blocking apart from a bounded ultrasonic echo wait.
 */
class OptionalSensors {
 public:
  void begin();
  void update(uint32_t nowMs);
  const OptionalReport& report() const { return report_; }

 private:
  void readBattery(uint32_t nowMs);
  void readTank(uint32_t nowMs);
  void readDistance(uint32_t nowMs);
  void readTemperature(uint32_t nowMs);
  uint16_t measureDistanceCm();

  OptionalReport report_;
  uint32_t lastBatteryAt_ = 0;
  uint32_t lastTankAt_ = 0;
  uint32_t lastDistanceAt_ = 0;
  uint32_t lastDistanceValidAt_ = 0;
  uint32_t lastTemperatureAt_ = 0;
};

}  // namespace vyron
