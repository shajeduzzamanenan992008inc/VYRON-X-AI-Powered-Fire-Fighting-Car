#include "SafetyManager.h"

#include "../core/Types.h"
#include "../hal/GpioInterface.h"
#include "../hal/TimerInterface.h"

namespace vyron {

void SafetyManager::begin(uint8_t estopPin, bool activeLow, uint16_t debounceMs) {
  estopPin_ = estopPin;
  activeLow_ = activeLow;
  debounceMs_ = debounceMs;
  faults_ = 0;
  estopLatched_ = false;
  estopStable_ = false;
  hal::gpio::configureInput(estopPin_, true);
  estopChangedAt_ = hal::timer::now();
}

void SafetyManager::update(uint32_t nowMs) {
  if (estopPin_ == 0xFF) {
    // E-stop pin not configured: fail closed — treat as potentially latched.
    // Since we cannot verify the hardware state, assume the E-stop may be
    // latched and block all non-stop commands.
    estopLatched_ = true;
    raiseFault(FAULT_ESTOP);
    return;
  }

  const bool raw = hal::gpio::readActiveLow(estopPin_);
  const bool pressed = activeLow_ ? raw : !raw;

  if (pressed != estopStable_ && nowMs - estopChangedAt_ >= debounceMs_) {
    estopStable_ = pressed;
    estopChangedAt_ = nowMs;
  }

  if (estopStable_ && !estopLatched_) {
    estopLatched_ = true;
    raiseFault(FAULT_ESTOP);
  }
}

bool SafetyManager::estopLatchReset(uint32_t nowMs) {
  if (!estopLatched_) return false;
  // The physical switch must be released and debounced before a reset.
  // If E-stop pin was not configured (was set to failed-closed state),
  // estopLatched_ will already be true from SafetyManager::update().
  // Still, only proceed with reset if the pin IS configured.
  if (estopPin_ == 0xFF) return false;
  update(nowMs);
  if (estopStable_) return false;
  estopLatched_ = false;
  clearFault(FAULT_ESTOP);
  return true;
}

void SafetyManager::raiseFault(uint32_t bit) { faults_ |= bit; }

void SafetyManager::clearFault(uint32_t bit) { faults_ &= ~bit; }

void SafetyManager::clearAllFaults() { faults_ = 0; }

bool SafetyManager::hasCriticalFault() const {
  return (faults_ & FAULT_CRITICAL_MASK) != 0;
}

bool SafetyManager::actuatorsLocked() const {
  return estopLatched_ || hasCriticalFault();
}

const char* SafetyManager::reason(uint32_t bit) { return faultName(bit); }

}  // namespace vyron
