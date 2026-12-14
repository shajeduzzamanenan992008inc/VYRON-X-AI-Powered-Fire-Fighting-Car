#include "ServoInterface.h"

#include <Arduino.h>

#if VYRON_HAS_SERVO && defined(ARDUINO_ARCH_AVR)
#include <Servo.h>
#elif VYRON_HAS_SERVO && defined(ARDUINO_ARCH_ESP32)
#if __has_include(<esp_arduino_version.h>)
#include <esp_arduino_version.h>
#endif
#elif VYRON_HAS_SERVO && defined(ARDUINO_ARCH_MBED)
#include <mbed.h>
#if __has_include("pinDefinitions.h")
#include "pinDefinitions.h"
#endif
#endif

namespace vyron {
namespace hal {
namespace servo {
namespace {

constexpr uint16_t kServoFreqHz = 50;
constexpr uint8_t kServoResolutionBits = 16;
constexpr uint32_t kPeriodUs = 20000UL;
constexpr uint32_t kDutyMax = 65535UL;

uint8_t g_pin = VYRON_PIN_NONE;
uint16_t g_minPulseUs = 500;
uint16_t g_maxPulseUs = 2500;
bool g_attached = false;

#if VYRON_HAS_SERVO && defined(ARDUINO_ARCH_AVR)
Servo g_servo;
#elif VYRON_HAS_SERVO && defined(ARDUINO_ARCH_MBED)
mbed::PwmOut* g_pwm = nullptr;
#endif

}  // namespace

bool attach(uint8_t pin, uint16_t minPulseUs, uint16_t maxPulseUs) {
  if (pin == VYRON_PIN_NONE) return false;
  g_pin = pin;
  g_minPulseUs = minPulseUs;
  g_maxPulseUs = maxPulseUs;
  g_attached = false;

#if VYRON_HAS_SERVO && defined(ARDUINO_ARCH_ESP32)
#if defined(ESP_ARDUINO_VERSION_MAJOR) && (ESP_ARDUINO_VERSION_MAJOR >= 3)
  g_attached = ledcAttach(pin, kServoFreqHz, kServoResolutionBits);
#else
  const uint8_t channel = 0;
  ledcSetup(channel, kServoFreqHz, kServoResolutionBits);
  ledcAttachPin(pin, channel);
  g_attached = true;
#endif
#elif VYRON_HAS_SERVO && defined(ARDUINO_ARCH_AVR)
  g_servo.attach(pin, minPulseUs, maxPulseUs);
  g_attached = g_servo.attached();
#elif VYRON_HAS_SERVO && defined(ARDUINO_ARCH_MBED)
#if defined(digitalPinToPinName)
  g_pwm = new (std::nothrow) mbed::PwmOut(digitalPinToPinName(pin));
#elif defined(ARDUINO_ARCH_MBED)
  g_pwm = new (std::nothrow) mbed::PwmOut(static_cast<PinName>(pin));
#else
  g_pwm = nullptr;
#endif
  if (g_pwm != nullptr) {
    g_pwm->period_us(kPeriodUs);
    g_attached = true;
  }
#else
  (void)minPulseUs;
  (void)maxPulseUs;
  g_attached = false;
#endif
  return g_attached;
}

void writeAngle(uint8_t pin, uint8_t angle) {
  if (!g_attached || pin != g_pin) return;
  if (angle > 180) angle = 180;

#if VYRON_HAS_SERVO && defined(ARDUINO_ARCH_ESP32)
  const uint32_t span = g_maxPulseUs - g_minPulseUs;
  const uint32_t pulseUs = g_minPulseUs + (span * angle) / 180UL;
  const uint32_t duty = (pulseUs * kDutyMax) / kPeriodUs;
#if defined(ESP_ARDUINO_VERSION_MAJOR) && (ESP_ARDUINO_VERSION_MAJOR >= 3)
  ledcWrite(pin, duty);
#else
  ledcWrite(0, duty);
#endif
#elif VYRON_HAS_SERVO && defined(ARDUINO_ARCH_AVR)
  g_servo.write(angle);
#elif VYRON_HAS_SERVO && defined(ARDUINO_ARCH_MBED)
  const uint32_t span = g_maxPulseUs - g_minPulseUs;
  const uint32_t pulseUs = g_minPulseUs + (span * angle) / 180UL;
  g_pwm->pulsewidth_us(pulseUs);
#else
  (void)pin;
  (void)angle;
#endif
}

bool attached(uint8_t pin) { return g_attached && pin == g_pin; }

void detach(uint8_t pin) {
  if (pin == VYRON_PIN_NONE) return;
#if VYRON_HAS_SERVO && defined(ARDUINO_ARCH_AVR)
  g_servo.detach();
#elif VYRON_HAS_SERVO && defined(ARDUINO_ARCH_ESP32)
#if defined(ESP_ARDUINO_VERSION_MAJOR) && (ESP_ARDUINO_VERSION_MAJOR >= 3)
  ledcDetach(pin);
#endif
#elif VYRON_HAS_SERVO && defined(ARDUINO_ARCH_MBED)
  delete g_pwm;
  g_pwm = nullptr;
#endif
  if (pin == g_pin) g_attached = false;
}

}  // namespace servo
}  // namespace hal
}  // namespace vyron
