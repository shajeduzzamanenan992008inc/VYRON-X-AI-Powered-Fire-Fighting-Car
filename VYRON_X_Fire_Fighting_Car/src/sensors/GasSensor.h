#pragma once
#include <stdint.h>

namespace vyron {

/*
 * Digital gas sensor alarm input. Kept fully separate from flame detection:
 * a gas alarm never starts suppression, it only alerts.
 */
class GasSensor {
 public:
  void begin(uint8_t pin, bool activeLow, uint16_t debounceMs,
             uint32_t alertCooldownMs);
  void update(uint32_t nowMs);

  bool active() const { return stable_; }
  // Returns true once per cooldown period while gas is detected.
  bool alertDue(uint32_t nowMs);
  uint32_t lastAlertAt() const { return lastAlertAt_; }
  void setActiveLow(bool activeLow) { activeLow_ = activeLow; }

 private:
  uint8_t pin_ = 0xFF;
  bool activeLow_ = true;
  bool candidate_ = false;
  bool stable_ = false;
  uint32_t candidateAt_ = 0;
  uint32_t stableSince_ = 0;
  uint32_t lastSampleAt_ = 0;
  uint32_t lastAlertAt_ = 0;
  uint32_t alertCooldownMs_ = 60000UL;
  uint16_t debounceMs_ = 400;
  uint16_t sampleMs_ = 20;
  bool alertConsumed_ = false;
};

}  // namespace vyron
