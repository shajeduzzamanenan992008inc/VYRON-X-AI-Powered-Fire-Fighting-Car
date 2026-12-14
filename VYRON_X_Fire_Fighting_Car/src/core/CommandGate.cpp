#include "CommandGate.h"

namespace vyron {

void HeldCommand::apply(MotorCommand command, uint8_t speedPct, uint32_t nowMs,
                        uint32_t holdMs) {
  if (command == MotorCommand::Stop) {
    cancel();
    return;
  }
  command_ = command;
  speedPct_ = speedPct > 100 ? 100 : speedPct;
  expiresAt_ = nowMs + holdMs;
  held_ = true;
}

void HeldCommand::cancel() {
  held_ = false;
  command_ = MotorCommand::Stop;
  speedPct_ = 0;
  expiresAt_ = 0;
}

bool HeldCommand::active(uint32_t nowMs) {
  if (!held_) return false;
  if (static_cast<int32_t>(nowMs - expiresAt_) >= 0) {
    cancel();
    return false;
  }
  return true;
}

MotorCommand HeldCommand::resolve(uint32_t nowMs) {
  if (!active(nowMs)) return MotorCommand::Stop;
  return command_;
}

}  // namespace vyron
