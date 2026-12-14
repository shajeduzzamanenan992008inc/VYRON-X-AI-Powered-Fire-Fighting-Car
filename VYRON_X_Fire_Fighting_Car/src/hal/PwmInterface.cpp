#include "PwmInterface.h"

#include <Arduino.h>

namespace vyron {
namespace hal {
namespace pwm {
namespace {

inline uint32_t dutyForPercent(uint8_t percent, uint8_t bits) {
  if (percent > 100) percent = 100;
  const uint32_t maxDuty = (1UL << bits) - 1UL;
  return (static_cast<uint32_t>(percent) * maxDuty) / 100UL;
}

}  // namespace

bool attach(uint8_t pin, uint32_t freqHz, uint8_t resolutionBits) {
  if (pin == VYRON_PIN_NONE) return false;
  if (resolutionBits == 0 || resolutionBits > MAX_DUTY_BITS) return false;

#if defined(ARDUINO_ARCH_ESP32)
  pinMode(pin, OUTPUT);
#if defined(ESP_ARDUINO_VERSION_MAJOR) && (ESP_ARDUINO_VERSION_MAJOR >= 3)
  return ledcAttach(pin, freqHz, resolutionBits);
#else
  // Core 2.x: one channel per pin, frequency is shared per channel group.
  const uint8_t channel = 0;
  ledcSetup(channel, freqHz, resolutionBits);
  ledcAttachPin(pin, channel);
  return true;
#endif
#elif defined(ARDUINO_ARCH_AVR)
  (void)freqHz;
  (void)resolutionBits;  // AVR analogWrite is fixed at 8 bits
  pinMode(pin, OUTPUT);
  analogWrite(pin, 0);
  return true;
#else
  // mbed GIGA: analogWrite() exists, but the frequency cannot be selected
  // portably. Report unsupported instead of guessing a PWM setup.
  (void)freqHz;
  (void)resolutionBits;
  (void)pin;
  return false;
#endif
}

void writeDuty(uint8_t pin, uint32_t duty) {
  if (pin == VYRON_PIN_NONE) return;
#if defined(ARDUINO_ARCH_ESP32)
#if defined(ESP_ARDUINO_VERSION_MAJOR) && (ESP_ARDUINO_VERSION_MAJOR >= 3)
  ledcWrite(pin, duty);
#else
  ledcWrite(0, duty);
#endif
#elif defined(ARDUINO_ARCH_AVR)
  if (duty > 255UL) duty = 255UL;
  analogWrite(pin, static_cast<int>(duty));
#else
  (void)duty;
#endif
}

void writePercent(uint8_t pin, uint8_t percent) {
  if (pin == VYRON_PIN_NONE) return;
#if defined(ARDUINO_ARCH_ESP32)
  writeDuty(pin, dutyForPercent(percent, board::PWM_BITS));
#else
  writeDuty(pin, dutyForPercent(percent, 8));
#endif
}

void detach(uint8_t pin) {
  if (pin == VYRON_PIN_NONE) return;
#if defined(ARDUINO_ARCH_ESP32)
#if defined(ESP_ARDUINO_VERSION_MAJOR) && (ESP_ARDUINO_VERSION_MAJOR >= 3)
  ledcDetach(pin);
#endif
  pinMode(pin, INPUT);
#else
  (void)pin;
#endif
}

}  // namespace pwm
}  // namespace hal
}  // namespace vyron
