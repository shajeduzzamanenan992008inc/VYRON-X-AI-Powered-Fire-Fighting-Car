#include "GpioInterface.h"

#include <Arduino.h>

namespace vyron {
namespace hal {
namespace gpio {

void configureOutput(uint8_t pin, bool startHigh) {
  if (!valid(pin)) return;
  pinMode(pin, OUTPUT);
  digitalWrite(pin, startHigh ? HIGH : LOW);
}

void configureInput(uint8_t pin, bool pullUp) {
  if (!valid(pin)) return;
  pinMode(pin, pullUp ? INPUT_PULLUP : INPUT);
}

void write(uint8_t pin, bool highLevel) {
  if (!valid(pin)) return;
  digitalWrite(pin, highLevel ? HIGH : LOW);
}

void writeActiveLow(uint8_t pin, bool active) {
  write(pin, !active);
}

bool read(uint8_t pin) {
  if (!valid(pin)) return false;
  return digitalRead(pin) == HIGH;
}

bool readActiveLow(uint8_t pin) {
  if (!valid(pin)) return false;
  return digitalRead(pin) == LOW;
}

void pulse(uint8_t pin, uint16_t highUs) {
  if (!valid(pin)) return;
  digitalWrite(pin, HIGH);
  delayMicroseconds(highUs);
  digitalWrite(pin, LOW);
}

uint16_t pulseInHighUs(uint8_t pin, uint32_t timeoutUs) {
  if (!valid(pin)) return 0;
  const unsigned long duration = pulseIn(pin, HIGH, timeoutUs);
  return duration > 0xFFFFUL ? 0xFFFFU : static_cast<uint16_t>(duration);
}

}  // namespace gpio
}  // namespace hal
}  // namespace vyron
