#pragma once
#include <stdint.h>

#include "../core/Types.h"
#include "../sensors/FlameSensors.h"
#include "../sensors/OptionalSensors.h"

namespace vyron {

/*
 * Turns sensor state into a motor command. Speed is returned through
 * speedPct. The navigator never drives hardware and never overrides safety.
 */
class Navigator {
 public:
  MotorCommand decide(const FlameReport& flame, const OptionalReport& sensors,
                      bool locked, uint32_t nowMs, uint8_t& speedPct);

  bool obstacleBlocked() const { return obstacleBlocked_; }
  void reset() { obstacleBlocked_ = false; }

 private:
  bool obstacleBlocked_ = false;
  bool preferLeft_ = true;
  uint32_t lastObstacleAt_ = 0;
};

}  // namespace vyron
