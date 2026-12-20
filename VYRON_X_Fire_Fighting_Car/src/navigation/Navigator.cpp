#include "Navigator.h"

#include "../config/FeatureConfig.h"

namespace vyron {

MotorCommand Navigator::decide(const FlameReport& flame,
                               const OptionalReport& sensors, bool locked,
                               uint32_t nowMs, uint8_t& speedPct) {
  speedPct = cfg::DRIVE_SPEED_PCT;

  if (locked) {
    obstacleBlocked_ = false;
    return MotorCommand::Stop;
  }

  // A confirmed front flame stops the vehicle; suppression takes over.
  if (flame.frontConfirmed || (flame.front && flame.confirmed)) {
    return MotorCommand::Stop;
  }

  if (flame.left && flame.right) return MotorCommand::Stop;
  if (flame.left) {
    speedPct = cfg::TURN_SPEED_PCT;
    return MotorCommand::TurnLeft;
  }
  if (flame.right) {
    speedPct = cfg::TURN_SPEED_PCT;
    return MotorCommand::TurnRight;
  }

  // Fail safe: assisted forward motion needs a fresh, valid distance
  // reading. Never guess or continue forward blindly when it is missing.
  if (!sensors.distanceValid) return MotorCommand::Stop;

  if (sensors.distanceCm <= cfg::OBSTACLE_STOP_CM) {
    obstacleBlocked_ = true;
    lastObstacleAt_ = nowMs;
    return MotorCommand::Stop;
  }
  // Continue only after the path has cleared.
  if (obstacleBlocked_ && sensors.distanceCm < cfg::OBSTACLE_CLEAR_CM) {
    speedPct = cfg::TURN_SPEED_PCT;
    return preferLeft_ ? MotorCommand::TurnLeft : MotorCommand::TurnRight;
  }

  if (obstacleBlocked_) {
    obstacleBlocked_ = false;
    preferLeft_ = !preferLeft_;
  }

  return MotorCommand::Forward;
}

}  // namespace vyron
