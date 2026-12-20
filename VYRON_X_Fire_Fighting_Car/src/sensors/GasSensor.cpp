#include "GasSensor.h"

#include "../hal/GpioInterface.h"

namespace vyron {

void GasSensor::begin(uint8_t pin, bool activeLow, uint16_t debounceMs,
                      uint32_t alertCooldownMs) {
  pin_ = pin;
  activeLow_ = activeLow;
  debounceMs_ = debounceMs;
  alertCooldownMs_ = alertCooldownMs;
  candidate_ = false;
  stable_ = false;
  alertConsumed_ = false;
  hal::gpio::configureInput(pin_);
}

void GasSensor::update(uint32_t nowMs) {
  if (pin_ == 0xFF) return;
  if (nowMs - lastSampleAt_ < sampleMs_) return;
  lastSampleAt_ = nowMs;

  const bool raw = hal::gpio::readActiveLow(pin_);
  const bool logical = activeLow_ ? raw : !raw;

  if (logical != candidate_) {
    candidate_ = logical;
    candidateAt_ = nowMs;
    return;
  }
  if (candidate_ != stable_ && nowMs - candidateAt_ >= debounceMs_) {
    stable_ = candidate_;
    stableSince_ = nowMs;
    if (stable_) alertConsumed_ = false;
  }
}

bool GasSensor::alertDue(uint32_t nowMs) {
  if (!stable_) return false;
  if (alertConsumed_) return false;
  if (lastAlertAt_ != 0 && nowMs - lastAlertAt_ < alertCooldownMs_) return false;
  lastAlertAt_ = nowMs;
  alertConsumed_ = true;
  return true;
}

}  // namespace vyron
