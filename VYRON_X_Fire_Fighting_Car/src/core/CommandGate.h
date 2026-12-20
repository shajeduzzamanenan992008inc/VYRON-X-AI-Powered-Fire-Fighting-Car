#pragma once
/*
 * A motor command that expires unless it is refreshed. Used for serial and
 * dashboard manual control, so a lost link can never leave the car driving.
 * Pure logic: no hardware access.
 */

#include <stdint.h>

#include "Types.h"

namespace vyron {

class HeldCommand {
 public:
  void apply(MotorCommand command, uint8_t speedPct, uint32_t nowMs,
             uint32_t holdMs);
  void cancel();
  // Returns the command, or Stop once the hold window expired.
  MotorCommand resolve(uint32_t nowMs);
  bool active(uint32_t nowMs);
  MotorCommand command() const { return command_; }
  uint8_t speedPct() const { return speedPct_; }
  uint32_t expiresAt() const { return expiresAt_; }

 private:
  MotorCommand command_ = MotorCommand::Stop;
  uint8_t speedPct_ = 0;
  uint32_t expiresAt_ = 0;
  bool held_ = false;
};

}  // namespace vyron
