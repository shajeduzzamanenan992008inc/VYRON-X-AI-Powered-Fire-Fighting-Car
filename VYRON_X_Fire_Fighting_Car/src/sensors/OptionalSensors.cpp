#include "OptionalSensors.h"

#include "../config/FeatureConfig.h"
#include "../hal/AnalogInterface.h"
#include "../hal/GpioInterface.h"

namespace vyron {
namespace {

// HC-SR04 echo timeout: about 4 m at 58 us/cm plus margin.
constexpr uint32_t kEchoTimeoutUs = 25000UL;
constexpr uint32_t kCmPerUsDivisor = 58UL;
constexpr uint16_t kMaxDistanceCm = 400;

}  // namespace

void OptionalSensors::begin() {
  report_ = OptionalReport();
#if VYRON_HAS_TANK_SENSOR
  hal::gpio::configureInput(board::TANK_LEVEL_PIN, true);
#endif
#if VYRON_HAS_ULTRASONIC
  hal::gpio::configureOutput(board::ULTRASONIC_TRIG_PIN, false);
  hal::gpio::configureInput(board::ULTRASONIC_ECHO_PIN, false);
#endif
}

void OptionalSensors::update(uint32_t nowMs) {
  readBattery(nowMs);
  readTank(nowMs);
  readDistance(nowMs);
  readTemperature(nowMs);
}

void OptionalSensors::readBattery(uint32_t nowMs) {
#if VYRON_HAS_BATTERY_SENSE
  if (!hal::analog::available(board::BATTERY_SENSE_PIN)) return;
  if (nowMs - lastBatteryAt_ < 1000UL) return;
  lastBatteryAt_ = nowMs;

  const float pinVolts = hal::analog::readVolts(board::BATTERY_SENSE_PIN);
  report_.batteryVoltage = pinVolts * cfg::BATTERY_DIVIDER_RATIO;
  report_.batteryValid = report_.batteryVoltage > 1.0f;
  report_.batteryLow = report_.batteryValid &&
                       report_.batteryVoltage < cfg::BATTERY_WARN_V;
#else
  (void)nowMs;
#endif
}

void OptionalSensors::readTank(uint32_t nowMs) {
#if VYRON_HAS_TANK_SENSOR
  if (!hal::gpio::valid(board::TANK_LEVEL_PIN)) return;
  if (nowMs - lastTankAt_ < 200UL) return;
  lastTankAt_ = nowMs;
  // Float switch closes to GND when the tank is empty (active LOW).
  report_.tankValid = true;
  report_.tankLow = hal::gpio::readActiveLow(board::TANK_LEVEL_PIN);
#else
  (void)nowMs;
#endif
}

uint16_t OptionalSensors::measureDistanceCm() {
#if VYRON_HAS_ULTRASONIC
  if (!hal::gpio::valid(board::ULTRASONIC_TRIG_PIN) ||
      !hal::gpio::valid(board::ULTRASONIC_ECHO_PIN)) {
    return 0;
  }
  // 10 us trigger pulse, then one bounded echo measurement.
  hal::gpio::pulse(board::ULTRASONIC_TRIG_PIN, 10);
  const uint16_t duration = hal::gpio::pulseInHighUs(
      board::ULTRASONIC_ECHO_PIN, kEchoTimeoutUs);
  if (duration == 0) return 0;
  const uint32_t cm = duration / kCmPerUsDivisor;
  return cm > kMaxDistanceCm ? kMaxDistanceCm : static_cast<uint16_t>(cm);
#else
  return 0;
#endif
}

void OptionalSensors::readDistance(uint32_t nowMs) {
#if VYRON_HAS_ULTRASONIC
  if (nowMs - lastDistanceAt_ < cfg::ULTRASONIC_INTERVAL_MS) return;
  lastDistanceAt_ = nowMs;
  const uint16_t cm = measureDistanceCm();
  if (cm == 0) {
    // Age from the last successful echo, not from this failed measurement.
    if (lastDistanceValidAt_ == 0 ||
        nowMs - lastDistanceValidAt_ > 1000UL) {
      report_.distanceValid = false;
    }
    return;
  }
  report_.distanceCm = cm;
  report_.distanceValid = true;
  lastDistanceValidAt_ = nowMs;
#else
  (void)nowMs;
#endif
}

void OptionalSensors::readTemperature(uint32_t nowMs) {
#if VYRON_HAS_ANALOG_TEMP
  if (!hal::analog::available(board::TEMP_SENSOR_PIN)) return;
  if (nowMs - lastTemperatureAt_ < 2000UL) return;
  lastTemperatureAt_ = nowMs;
  const float volts = hal::analog::readVolts(board::TEMP_SENSOR_PIN);
  report_.temperatureC = volts * cfg::LM35_C_PER_V;
  report_.temperatureValid = report_.temperatureC > -20.0f &&
                            report_.temperatureC < 150.0f;
#else
  (void)nowMs;
#endif
}

}  // namespace vyron
