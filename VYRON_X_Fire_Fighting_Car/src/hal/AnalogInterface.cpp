#include "AnalogInterface.h"

#include <Arduino.h>

namespace vyron {
namespace hal {
namespace analog {

bool available(uint8_t pin) { return pin != VYRON_PIN_NONE; }

uint16_t readRaw(uint8_t pin) {
  if (!available(pin)) return 0;
  return static_cast<uint16_t>(analogRead(pin));
}

float readVolts(uint8_t pin) {
  if (!available(pin)) return 0.0f;
#if defined(ARDUINO_ARCH_ESP32)
  // Calibrated conversion; it also accounts for the attenuation setting.
  return static_cast<float>(analogReadMilliVolts(pin)) / 1000.0f;
#else
  return (static_cast<float>(analogRead(pin)) * VYRON_ADC_REF_V) /
         static_cast<float>(VYRON_ANALOG_MAX);
#endif
}

}  // namespace analog
}  // namespace hal
}  // namespace vyron
