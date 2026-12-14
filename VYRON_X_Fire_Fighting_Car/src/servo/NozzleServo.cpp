#include "NozzleServo.h"

#include "../hal/ServoInterface.h"

namespace vyron {

void NozzleServo::begin(uint8_t pin, const ServoConfig& config) {
  pin_ = pin;
  config_ = config;
  angle_ = config_.homeAngle;
  directionUp_ = true;
  sweeping_ = false;
  attached_ = false;
  lastStepAt_ = 0;

  if (pin_ == VYRON_PIN_NONE) return;

  attached_ = hal::servo::attach(pin_, config_.minPulseUs, config_.maxPulseUs);
  if (attached_) write(angle_);
}

void NozzleServo::write(uint8_t angle) {
  angle_ = angle;
  if (!attached_) return;
  hal::servo::writeAngle(pin_, angle);
}

void NozzleServo::update(uint32_t nowMs, bool sweeping) {
  if (pin_ == VYRON_PIN_NONE) return;

  if (!sweeping) {
    if (angle_ != config_.homeAngle) write(config_.homeAngle);
    return;
  }

  if (nowMs - lastStepAt_ < config_.stepMs) return;
  lastStepAt_ = nowMs;

  int16_t next = static_cast<int16_t>(angle_);
  next += directionUp_ ? config_.stepDeg : -static_cast<int16_t>(config_.stepDeg);

  if (next >= config_.maxAngle) {
    next = config_.maxAngle;
    directionUp_ = false;
  } else if (next <= config_.minAngle) {
    next = config_.minAngle;
    directionUp_ = true;
  }
  write(static_cast<uint8_t>(next));
}

}  // namespace vyron
