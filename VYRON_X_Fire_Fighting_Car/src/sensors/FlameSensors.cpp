#include "FlameSensors.h"

#include "../hal/GpioInterface.h"

namespace vyron {

void FlameSensors::begin(uint8_t leftPin, uint8_t rightPin, uint8_t frontPin,
                         const FlameConfig& config) {
  config_ = config;
  left_.pin = leftPin;
  right_.pin = rightPin;
  front_.pin = frontPin;
  hal::gpio::configureInput(left_.pin);
  hal::gpio::configureInput(right_.pin);
  hal::gpio::configureInput(front_.pin);
  lastSampleAt_ = 0;
  report_ = FlameReport();
}

uint8_t FlameSensors::confidenceFor(uint8_t activeCount) {
  // Heuristic only. Two sensors agreeing is stronger evidence than one.
  switch (activeCount) {
    case 1: return 40;
    case 2: return 70;
    case 3: return 95;
    default: return 0;
  }
}

void FlameSensors::sample(Channel& channel, uint32_t nowMs) {
  if (channel.pin == 0xFF) return;

  const bool raw = hal::gpio::readActiveLow(channel.pin);
  const bool logical = config_.activeLow ? raw : !raw;

  if (logical != channel.candidate) {
    channel.candidate = logical;
    channel.candidateAt = nowMs;
    return;
  }
  if (channel.candidate != channel.stable &&
      nowMs - channel.candidateAt >= config_.debounceMs) {
    channel.stable = channel.candidate;
    channel.stableSince = nowMs;
  }
}

void FlameSensors::update(uint32_t nowMs) {
  if (nowMs - lastSampleAt_ < config_.sampleMs) return;
  lastSampleAt_ = nowMs;

  sample(left_, nowMs);
  sample(right_, nowMs);
  sample(front_, nowMs);

  report_.left = left_.stable;
  report_.right = right_.stable;
  report_.front = front_.stable;

  uint8_t active = 0;
  if (report_.left) ++active;
  if (report_.right) ++active;
  if (report_.front) ++active;
  report_.activeCount = active;
  report_.any = active > 0;
  report_.confidence = confidenceFor(active);

  // Temporal confirmation: one sensor must stay active long enough.
  if (report_.any) {
    if (!tracking_) {
      tracking_ = true;
      anyActiveSince_ = nowMs;
    }
    report_.confirmed = (nowMs - anyActiveSince_ >= config_.confirmMs) || 
                        active >= 2;
    clearSince_ = 0;
  } else {
    report_.confirmed = false;
    tracking_ = false;
    if (clearSince_ == 0) clearSince_ = nowMs;
  }

  report_.frontConfirmed =
      report_.front && (report_.confirmed || active >= 2);

  if (report_.front) {
    if (front_.stableSince != 0 && nowMs - front_.stableSince < config_.confirmMs) {
      report_.frontConfirmed = active >= 2 || report_.confirmed;
    }
  }

  // Suspect stuck signal: every channel active for a long time is more likely
  // a wiring fault than a fire of that size.
  if (active == 3) {
    if (allActiveSince_ == 0) allActiveSince_ = nowMs;
    if (nowMs - allActiveSince_ >= config_.stuckMs) report_.suspect = true;
  } else {
    allActiveSince_ = 0;
    report_.suspect = false;
  }
}

}  // namespace vyron
