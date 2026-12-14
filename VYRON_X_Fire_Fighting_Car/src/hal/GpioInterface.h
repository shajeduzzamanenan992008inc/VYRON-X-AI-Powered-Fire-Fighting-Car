#pragma once
/*
 * VYRON-X HAL: digital GPIO.
 *
 * All shared modules use this interface. No shared business logic calls the
 * Arduino pin API directly. A VYRON_PIN_NONE pin is always a safe no-op.
 *
 * Header-only part: pin validity and bit helpers. The implementations live in
 * GpioInterface.cpp and are the only place that includes board-specific code.
 */

#include <stdint.h>

#include "../config/BoardConfig.h"

namespace vyron {
namespace hal {
namespace gpio {

constexpr uint8_t kNoPin = VYRON_PIN_NONE;

constexpr bool valid(uint8_t pin) { return pin != kNoPin; }
constexpr bool high(bool value) { return value; }

void configureOutput(uint8_t pin, bool startHigh = false);
void configureInput(uint8_t pin, bool pullUp = false);
void write(uint8_t pin, bool highLevel);
void writeActiveLow(uint8_t pin, bool active);
bool read(uint8_t pin);
// Reads a switch wired to GND. A missing pin reads as released (false).
bool readActiveLow(uint8_t pin);
void pulse(uint8_t pin, uint16_t highUs);
uint16_t pulseInHighUs(uint8_t pin, uint32_t timeoutUs);

}  // namespace gpio
}  // namespace hal
}  // namespace vyron
