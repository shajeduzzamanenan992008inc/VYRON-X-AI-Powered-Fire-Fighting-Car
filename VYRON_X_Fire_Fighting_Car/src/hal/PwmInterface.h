#pragma once
/*
 * VYRON-X HAL: PWM output.
 *
 * Duty is expressed in raw counts for attach()'s resolution. AVR cores use
 * analogWrite() with 8-bit duty. ESP32 uses LEDC with the requested resolution.
 * The GIGA (mbed) core uses analogWrite() at the requested frequency when the
 * core supports it; otherwise PWM is reported as unavailable.
 */

#include <stdint.h>

#include "../config/BoardConfig.h"

namespace vyron {
namespace hal {
namespace pwm {

constexpr uint8_t MAX_DUTY_BITS = 16;

bool attach(uint8_t pin, uint32_t freqHz, uint8_t resolutionBits);
void writeDuty(uint8_t pin, uint32_t duty);
void writePercent(uint8_t pin, uint8_t percent);
void detach(uint8_t pin);

}  // namespace pwm
}  // namespace hal
}  // namespace vyron
