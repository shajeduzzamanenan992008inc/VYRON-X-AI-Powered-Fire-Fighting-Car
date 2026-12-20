#pragma once
#include <stdint.h>

namespace vyron {

/*
 * Holds latched faults and the debounced physical emergency-stop input.
 * The emergency stop is latched in software and can only be released with an
 * explicit reset while the physical switch is released.
 */
class SafetyManager {
 public:
  void begin(uint8_t estopPin, bool activeLow, uint16_t debounceMs);
  void update(uint32_t nowMs);

  bool estopActive() const { return estopLatched_; }
  bool estopLatchReset(uint32_t nowMs);

  void raiseFault(uint32_t bit);
  void clearFault(uint32_t bit);
  void clearAllFaults();
  uint32_t faults() const { return faults_; }
  bool hasCriticalFault() const;

  // True when motion and the pump must stay off.
  bool actuatorsLocked() const;

  static const char* reason(uint32_t bit);

 private:
  uint8_t estopPin_ = 0xFF;
  bool activeLow_ = true;
  bool estopStable_ = false;
  bool estopLatched_ = false;
  uint32_t estopChangedAt_ = 0;
  uint16_t debounceMs_ = 0;
  uint32_t faults_ = 0;
};

}  // namespace vyron
