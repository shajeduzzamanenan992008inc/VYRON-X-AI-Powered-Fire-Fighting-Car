#pragma once
/*
 * VYRON-X HAL: analog input.
 *
 * readRaw() returns the board ADC value (0..VYRON_ANALOG_MAX).
 * readVolts() returns the voltage on the pin, using the calibrated ESP32
 * millivolt reader where the platform has one.
 */

#include <stdint.h>

#include "../config/BoardConfig.h"

namespace vyron {
namespace hal {
namespace analog {

constexpr uint16_t fullScale() { return static_cast<uint16_t>(VYRON_ANALOG_MAX); }

uint16_t readRaw(uint8_t pin);
float readVolts(uint8_t pin);
bool available(uint8_t pin);

}  // namespace analog
}  // namespace hal
}  // namespace vyron
