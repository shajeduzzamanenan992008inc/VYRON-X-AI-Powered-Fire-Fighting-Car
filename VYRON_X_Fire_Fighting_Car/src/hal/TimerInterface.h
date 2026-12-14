#pragma once
/*
 * VYRON-X HAL: timing helpers.
 *
 * Keeps millis() rollover handling in one place. Header-only because the maths
 * is trivial and small AVR targets must not pay for a function call.
 */

#include <stdint.h>

#include <Arduino.h>

namespace vyron {
namespace hal {
namespace timer {

inline uint32_t now() { return millis(); }

// Unsigned subtraction stays correct across the millis() rollover.
inline bool elapsed(uint32_t since, uint32_t intervalMs) {
  return static_cast<uint32_t>(millis() - since) >= intervalMs;
}

inline bool elapsedBetween(uint32_t since, uint32_t nowMs, uint32_t intervalMs) {
  return static_cast<uint32_t>(nowMs - since) >= intervalMs;
}

inline uint32_t deadline(uint32_t intervalMs) { return millis() + intervalMs; }

}  // namespace timer
}  // namespace hal
}  // namespace vyron
