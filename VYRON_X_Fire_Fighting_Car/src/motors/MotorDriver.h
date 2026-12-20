#pragma once
#include <stdint.h>

#include "../core/Types.h"

namespace vyron {

/*
 * Motor driver abstraction. The prototype driver stops a motor when both
 * inputs are HIGH (brake). Direction and optional PWM are handled here.
 */
class MotorDriver {
 public:
  void begin(uint8_t leftIn1, uint8_t leftIn2, uint8_t rightIn1,
             uint8_t rightIn2, bool pwmSupported);
  void apply(MotorCommand command, uint8_t speedPct);
  void stop();
  void setPwmEnabled(bool enabled) { pwmEnabled_ = enabled; }

  MotorCommand command() const { return command_; }
  uint8_t speedPct() const { return speedPct_; }
  bool pwmSupported() const { return pwmEnabled_; }
  // True after begin(); this is a command state, not physical feedback.
  bool ready() const { return ready_; }

 private:
  void driveLeft(bool forward, bool active);
  void driveRight(bool forward, bool active);
  void writeChannel(uint8_t in1, uint8_t in2, bool forward, bool active);

  uint8_t leftIn1_ = 0xFF;
  uint8_t leftIn2_ = 0xFF;
  uint8_t rightIn1_ = 0xFF;
  uint8_t rightIn2_ = 0xFF;
  bool pwmEnabled_ = false;
  bool ready_ = false;
  MotorCommand command_ = MotorCommand::Stop;
  uint8_t speedPct_ = 0;
};

}  // namespace vyron
