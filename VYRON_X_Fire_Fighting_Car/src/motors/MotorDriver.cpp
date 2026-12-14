#include "MotorDriver.h"

#include "../config/BoardConfig.h"
#include "../hal/GpioInterface.h"
#include "../hal/PwmInterface.h"

namespace vyron {

void MotorDriver::begin(uint8_t leftIn1, uint8_t leftIn2, uint8_t rightIn1,
                        uint8_t rightIn2, bool pwmSupported) {
  leftIn1_ = leftIn1;
  leftIn2_ = leftIn2;
  rightIn1_ = rightIn1;
  rightIn2_ = rightIn2;
  pwmEnabled_ = pwmSupported;

  const uint8_t pins[] = {leftIn1_, leftIn2_, rightIn1_, rightIn2_};
  for (uint8_t pin : pins) {
    hal::gpio::configureOutput(pin, false);
  }

  // PWM is only enabled when the HAL can really attach it on this board.
  if (pwmEnabled_) {
    const bool leftOk =
        hal::pwm::attach(leftIn1_, board::PWM_FREQ_HZ, board::PWM_BITS);
    const bool rightOk =
        hal::pwm::attach(rightIn1_, board::PWM_FREQ_HZ, board::PWM_BITS);
    pwmEnabled_ = leftOk && rightOk;
  }

  stop();
  ready_ = true;
}

void MotorDriver::writeChannel(uint8_t in1, uint8_t in2, bool forward,
                               bool active) {
  if (!hal::gpio::valid(in1) || !hal::gpio::valid(in2)) return;

  if (!active) {
    // Brake pattern used by the prototype driver.
    hal::gpio::write(in1, true);
    hal::gpio::write(in2, true);
    return;
  }

  const uint8_t driven = forward ? in1 : in2;
  const uint8_t idle = forward ? in2 : in1;
  hal::gpio::write(idle, false);

  if (pwmEnabled_) {
    hal::pwm::writePercent(driven, speedPct_);
  } else {
    hal::gpio::write(driven, true);
  }
}

void MotorDriver::driveLeft(bool forward, bool active) {
  writeChannel(leftIn1_, leftIn2_, forward, active);
}

void MotorDriver::driveRight(bool forward, bool active) {
  writeChannel(rightIn1_, rightIn2_, forward, active);
}

void MotorDriver::apply(MotorCommand command, uint8_t speedPct) {
  command_ = command;
  speedPct_ = speedPct > 100 ? 100 : speedPct;

  switch (command) {
    case MotorCommand::Forward:
      driveLeft(true, true);
      driveRight(true, true);
      break;
    case MotorCommand::Backward:
      driveLeft(false, true);
      driveRight(false, true);
      break;
    case MotorCommand::TurnLeft:
      // Prototype behaviour: left wheel forward, right wheel braked.
      driveLeft(true, true);
      driveRight(true, false);
      break;
    case MotorCommand::TurnRight:
      driveLeft(true, false);
      driveRight(true, true);
      break;
    case MotorCommand::Stop:
    default:
      stop();
      break;
  }
}

void MotorDriver::stop() {
  command_ = MotorCommand::Stop;
  speedPct_ = 0;
  writeChannel(leftIn1_, leftIn2_, true, false);
  writeChannel(rightIn1_, rightIn2_, true, false);
}

}  // namespace vyron
