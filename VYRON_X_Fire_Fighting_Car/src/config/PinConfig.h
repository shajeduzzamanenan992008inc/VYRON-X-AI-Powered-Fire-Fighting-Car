#pragma once
/*
 * VYRON-X logical pin map.
 *
 * The board adapters own the physical numbers. This file gives one logical
 * view of them and a runtime validation that the self-test uses. Validation is
 * runtime (not constexpr) so the same code runs on AVR, ESP32 and the host
 * tests, and so a duplicate pin produces a readable message instead of a
 * template error.
 */

#include <stddef.h>
#include <stdint.h>

#include "BoardConfig.h"

namespace vyron {
namespace pin {

struct PinMap {
  uint8_t flameLeft;
  uint8_t flameRight;
  uint8_t flameFront;
  uint8_t gas;
  uint8_t motorLeftIn1;
  uint8_t motorLeftIn2;
  uint8_t motorRightIn1;
  uint8_t motorRightIn2;
  uint8_t pumpRelay;
  uint8_t servo;
  uint8_t estop;
  uint8_t gsmTx;
  uint8_t gsmRx;
  uint8_t ultrasonicTrig;
  uint8_t ultrasonicEcho;
  uint8_t tankLevel;
  uint8_t batterySense;
  uint8_t temperature;
};

constexpr PinMap MAP = {
    board::FLAME_LEFT_PIN,   board::FLAME_RIGHT_PIN, board::FLAME_FRONT_PIN,
    board::GAS_SENSOR_PIN,   board::MOTOR_LEFT_IN1,  board::MOTOR_LEFT_IN2,
    board::MOTOR_RIGHT_IN1,  board::MOTOR_RIGHT_IN2, board::PUMP_RELAY_PIN,
    board::SERVO_PIN,        board::ESTOP_PIN,       board::GSM_TX_PIN,
    board::GSM_RX_PIN,       board::ULTRASONIC_TRIG_PIN,
    board::ULTRASONIC_ECHO_PIN, board::TANK_LEVEL_PIN,
    board::BATTERY_SENSE_PIN, board::TEMP_SENSOR_PIN};

constexpr bool configured(uint8_t pinNumber) { return pinNumber != VYRON_PIN_NONE; }

// Returns nullptr when the map is usable, otherwise a static reason string.
// A pin used twice is a wiring/configuration error, not a warning.
inline const char* validate(const PinMap& map) {
  const uint8_t pins[] = {
      map.flameLeft,      map.flameRight,     map.flameFront,
      map.gas,            map.motorLeftIn1,   map.motorLeftIn2,
      map.motorRightIn1,  map.motorRightIn2,  map.pumpRelay,
      map.servo,          map.estop,          map.gsmTx,
      map.gsmRx,          map.ultrasonicTrig, map.ultrasonicEcho,
      map.tankLevel,      map.batterySense,   map.temperature};
  const size_t count = sizeof(pins) / sizeof(pins[0]);
  for (size_t i = 0; i < count; ++i) {
    if (!configured(pins[i])) continue;
    for (size_t j = i + 1; j < count; ++j) {
      if (pins[i] == pins[j]) return "DUPLICATE_PIN";
    }
  }
  if (!configured(map.pumpRelay)) return "PUMP_PIN_MISSING";
  if (!configured(map.estop)) return "ESTOP_PIN_MISSING";
  return nullptr;
}

inline const char* validate() { return validate(MAP); }

}  // namespace pin
}  // namespace vyron
