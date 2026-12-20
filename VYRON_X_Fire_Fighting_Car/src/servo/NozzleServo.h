#pragma once
#include <stdint.h>

#include "../config/BoardConfig.h"

namespace vyron {

struct ServoConfig {
  uint8_t minAngle = 50;
  uint8_t maxAngle = 110;
  uint8_t homeAngle = 90;
  uint8_t stepDeg = 2;
  uint16_t stepMs = 60;
  uint16_t minPulseUs = 500;
  uint16_t maxPulseUs = 2500;
};

/*
 * Nozzle positioning. The platform details (LEDC, Servo library, mbed PWM)
 * live in src/hal/ServoInterface.cpp. This class owns only the sweep logic.
 * attached() proves the output was configured, not that the nozzle moved.
 */
class NozzleServo {
 public:
  void begin(uint8_t pin, const ServoConfig& config);
  void update(uint32_t nowMs, bool sweeping);
  void setSweeping(bool enabled) {
    sweeping_ = enabled;
    if (enabled) manual_ = false;
  }
  // Move to an explicit angle inside the configured limits. Returns false
  // when the angle is out of range or the servo output is not attached.
  bool setAngle(uint8_t angle);

  uint8_t angle() const { return angle_; }
  bool attached() const { return attached_; }

 private:
  void write(uint8_t angle);

  ServoConfig config_;
  uint8_t pin_ = VYRON_PIN_NONE;
  uint8_t angle_ = 90;
  bool directionUp_ = true;
  bool sweeping_ = false;
  bool manual_ = false;
  bool attached_ = false;
  uint32_t lastStepAt_ = 0;
};

}  // namespace vyron
