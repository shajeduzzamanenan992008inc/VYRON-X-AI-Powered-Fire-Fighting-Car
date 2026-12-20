#pragma once
/*
 * VYRON-X feature configuration.
 *
 * Values here are tuning constants, not safety guarantees. The pump limits
 * are software interlocks only; the physical fuse and driver remain the
 * primary protection.
 */

#include <stdint.h>

#include "BoardConfig.h"

namespace vyron {
namespace cfg {

// ---- Sampling and detection ----
constexpr uint16_t SENSOR_SAMPLE_MS = 20;
constexpr uint16_t FLAME_DEBOUNCE_MS = 150;
constexpr uint16_t FIRE_CONFIRM_MS = 600;
constexpr uint16_t FLAME_CLEAR_MS = 2000;
constexpr uint32_t FLAME_STUCK_MS = 600000UL;  // all 3 active for 10 min = suspect
constexpr uint16_t GAS_DEBOUNCE_MS = 400;
constexpr uint32_t GAS_ALERT_COOLDOWN_MS = 60000UL;

// ---- Motion ----
constexpr uint8_t DRIVE_SPEED_PCT = 70;
constexpr uint8_t TURN_SPEED_PCT = 55;
// Runtime speed limit: commands are clamped to this ceiling. SPEED_SET can
// change it between SPEED_LIMIT_MIN_PCT and SPEED_LIMIT_MAX_PCT.
constexpr uint8_t SPEED_LIMIT_MIN_PCT = 10;
constexpr uint8_t SPEED_LIMIT_MAX_PCT = 100;
constexpr uint8_t SPEED_LIMIT_DEFAULT_PCT = DRIVE_SPEED_PCT;
constexpr uint8_t OBSTACLE_STOP_CM = 25;
constexpr uint8_t OBSTACLE_CLEAR_CM = 45;
constexpr uint16_t ULTRASONIC_INTERVAL_MS = 120;

// ---- Suppression ----
constexpr uint32_t PUMP_MAX_RUN_MS = 8000UL;
constexpr uint32_t PUMP_COOLDOWN_MS = 2000UL;
constexpr uint32_t FIRE_CLEAR_CONFIRM_MS = 1500UL;
constexpr uint32_t PUMP_TEST_MS = 1500UL;

// ---- Nozzle servo ----
constexpr uint8_t SERVO_MIN_ANGLE = 50;
constexpr uint8_t SERVO_MAX_ANGLE = 110;
constexpr uint8_t SERVO_HOME_ANGLE = 90;
constexpr uint8_t SERVO_STEP_DEG = 2;
constexpr uint16_t SERVO_STEP_MS = 60;
constexpr uint16_t SERVO_ATTACH_MIN_US = 500;
constexpr uint16_t SERVO_ATTACH_MAX_US = 2500;

// ---- GSM ----
constexpr uint32_t GSM_BAUD = 9600;
constexpr uint16_t GSM_AT_TIMEOUT_MS = 1500;
constexpr uint16_t GSM_SMS_TIMEOUT_MS = 20000;
constexpr uint8_t GSM_MAX_RETRIES = 3;
constexpr uint32_t SMS_COOLDOWN_MS = 60000UL;
constexpr uint32_t CALL_MAX_MS = 20000UL;
constexpr uint32_t GSM_REINIT_MS = 10000UL;

// ---- Manual control ----
// A manual command expires after this window unless it is repeated. This is
// the communication timeout for the serial console and the dashboard.
constexpr uint32_t MANUAL_HOLD_MS = 1200UL;

// ---- Safety and timing ----
constexpr uint32_t WATCHDOG_TIMEOUT_MS = 8000UL;
constexpr uint16_t ESTOP_DEBOUNCE_MS = 30;
constexpr uint32_t TELEMETRY_INTERVAL_MS = 2000UL;
constexpr uint8_t SERIAL_LINE_MAX = 48;

// ---- Optional sensors ----
constexpr float BATTERY_DIVIDER_RATIO = 5.0f;  // (R1+R2)/R2, verify on hardware
constexpr float BATTERY_WARN_V = 11.0f;
constexpr float BATTERY_CRITICAL_V = 10.5f;
constexpr float LM35_C_PER_V = 100.0f;

// ---- Connectivity ----
// Fill these in on the board, or pass them as build flags. Never commit real
// credentials. The dashboard refuses to start with placeholder values.
// The strings are compiled only when the dashboard is part of the build.
#if VYRON_HAS_DASHBOARD
constexpr char WIFI_SSID[] = "CHANGE_ME_SSID";
constexpr char WIFI_PASSWORD[] = "CHANGE_ME_PASSWORD";
constexpr char DASHBOARD_TOKEN[] = "CHANGE_ME_DASHBOARD_TOKEN";
#endif

#if VYRON_HAS_GSM
// SMS contact. Outgoing calls stay disabled until a physical modem audio path
// and the complete emergency-call workflow are validated.
constexpr char EMERGENCY_PHONE[] = "+8801XXXXXXXXX";
constexpr bool ENABLE_EMERGENCY_CALL = false;
#endif

inline bool isPlaceholder(const char* s) {
  if (s == nullptr || s[0] == '\0') return true;
  // Built-in placeholders start with CHANGE_ME; an X or * also marks one.
  const char* prefix = "CHANGE_ME";
  bool matches = true;
  for (uint8_t i = 0; prefix[i] != '\0'; ++i) {
    if (s[i] != prefix[i]) {
      matches = false;
      break;
    }
  }
  if (matches) return true;
  for (uint16_t i = 0; s[i] != '\0'; ++i) {
    if (s[i] == 'X' || s[i] == '*') return true;
  }
  return false;
}

inline bool validPhoneNumber(const char* s) {
  if (s == nullptr || s[0] != '+') return false;
  if (isPlaceholder(s)) return false;
  uint8_t digits = 0;
  for (uint16_t i = 1; s[i] != '\0'; ++i) {
    if (s[i] < '0' || s[i] > '9') return false;
    ++digits;
  }
  return digits >= 7 && digits <= 15;
}

}  // namespace cfg
}  // namespace vyron
