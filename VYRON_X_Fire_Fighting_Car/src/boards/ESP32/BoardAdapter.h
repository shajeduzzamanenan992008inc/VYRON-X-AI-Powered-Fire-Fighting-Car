#pragma once
/*
 * VYRON-X board adapter: ESP32 (classic, e.g. ESP32-WROOM-32 DevKit).
 *
 * This pin map is a separate adapter, not a copy of the ESP32-S3 map: GPIO
 * 34-39 are input-only and have no internal pull-ups. Flame and gas sensors
 * therefore use 34/35/32/33 and are driven by the sensor module only.
 * These pins have NOT been checked on a physical classic ESP32 board.
 */
#include <stdint.h>

#define VYRON_BOARD_FAMILY_ESP32 1

namespace vyron {
namespace board {

constexpr char NAME[] = "ESP32 (classic)";
constexpr char FAMILY[] = "ESP32 (Xtensa LX6, 3.3 V logic)";
constexpr char MCU[] = "ESP32";

constexpr uint8_t FLAME_LEFT_PIN = 34;   // input only, no pull-up
constexpr uint8_t FLAME_RIGHT_PIN = 35;  // input only, no pull-up
constexpr uint8_t FLAME_FRONT_PIN = 32;
constexpr uint8_t GAS_SENSOR_PIN = 33;

constexpr uint8_t MOTOR_LEFT_IN1 = 18;
constexpr uint8_t MOTOR_LEFT_IN2 = 19;
constexpr uint8_t MOTOR_RIGHT_IN1 = 21;
constexpr uint8_t MOTOR_RIGHT_IN2 = 22;

constexpr uint8_t PUMP_RELAY_PIN = 23;
constexpr uint8_t SERVO_PIN = 13;
constexpr uint8_t ESTOP_PIN = 4;  // INPUT_PULLUP, active LOW

constexpr uint8_t GSM_TX_PIN = 17;
constexpr uint8_t GSM_RX_PIN = 16;

constexpr uint8_t ULTRASONIC_TRIG_PIN = 5;
constexpr uint8_t ULTRASONIC_ECHO_PIN = 15;
constexpr uint8_t TANK_LEVEL_PIN = 39;    // input only, no pull-up
constexpr uint8_t BATTERY_SENSE_PIN = 36; // ADC1 channel
constexpr uint8_t TEMP_SENSOR_PIN = VYRON_PIN_NONE;

constexpr float PLATFORM_VOLTAGE = 3.3f;
constexpr bool FIVE_VOLT_TOLERANT = false;
constexpr uint8_t ADC_BITS = 12;
constexpr uint8_t PWM_BITS = 16;
constexpr uint32_t PWM_FREQ_HZ = 5000;
constexpr bool HAS_HARDWARE_UART = true;
constexpr bool HAS_WIFI = true;
constexpr bool HAS_BLUETOOTH = true;
constexpr bool HAS_OTA = false;
constexpr uint32_t HEAP_BYTES = 300000UL;
constexpr uint32_t SRAM_BYTES = 520000UL;
constexpr uint32_t FLASH_BYTES = 4UL * 1024UL * 1024UL;

}  // namespace board
}  // namespace vyron

#define VYRON_HAS_SERVO 1
#define VYRON_HAS_GSM 1
#define VYRON_HAS_HW_UART 1
#define VYRON_HAS_WIFI 1
#define VYRON_HAS_DASHBOARD 1
#define VYRON_HAS_DRIVE_PWM 1
#define VYRON_HAS_ULTRASONIC 1
#define VYRON_HAS_TANK_SENSOR 1
#define VYRON_HAS_BATTERY_SENSE 1
#define VYRON_HAS_ANALOG_TEMP 0
#define VYRON_ANALOG_MAX 4095
#define VYRON_ADC_REF_V 3.3f
#define VYRON_DEFAULT_PROFILE VYRON_PROFILE_FULL
