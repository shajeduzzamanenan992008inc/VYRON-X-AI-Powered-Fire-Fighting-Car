#pragma once
/*
 * VYRON-X HAL: hobby servo output.
 *
 * ESP32 / ESP32-S3: LEDC at 50 Hz, 16-bit resolution (no extra library).
 * AVR (UNO, Nano, Mega): the bundled Servo library.
 * GIGA R1: mbed PwmOut with a 20 ms period.
 *
 * The interface is angle based. It proves only that the output was configured,
 * never that the nozzle physically moved.
 */

#include <stdint.h>

#include "../config/BoardConfig.h"

namespace vyron {
namespace hal {
namespace servo {

bool attach(uint8_t pin, uint16_t minPulseUs, uint16_t maxPulseUs);
void writeAngle(uint8_t pin, uint8_t angle);
bool attached(uint8_t pin);
void detach(uint8_t pin);

}  // namespace servo
}  // namespace hal
}  // namespace vyron
