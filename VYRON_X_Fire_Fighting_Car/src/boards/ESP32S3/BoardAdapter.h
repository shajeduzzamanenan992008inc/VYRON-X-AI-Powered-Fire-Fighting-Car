#pragma once
/*
 * VYRON-X board adapter: ESP32-S3.
 *
 * Primary and reference target. Pins are the ones used by the verified
 * ESP32-S3 DevKitC build. Do not apply 5 V to any GPIO on this board.
 */
#include <stdint.h>

#define VYRON_BOARD_FAMILY_ESP32S3 1

namespace vyron {
namespace board {

constexpr char NAME[] = "ESP32-S3";
constexpr char FAMILY[] = "ESP32-S3 (Xtensa LX7, 3.3 V logic)";
constexpr char MCU[] = "ESP32-S3";

constexpr uint8_t FLAME_LEFT_PIN = 4;
constexpr uint8_t FLAME_RIGHT_PIN = 5;
constexpr uint8_t FLAME_FRONT_PIN = 6;
constexpr uint8_t GAS_SENSOR_PIN = 7;

constexpr uint8_t MOTOR_LEFT_IN1 = 8;
constexpr uint8_t MOTOR_LEFT_IN2 = 9;
constexpr uint8_t MOTOR_RIGHT_IN1 = 10;
constexpr uint8_t MOTOR_RIGHT_IN2 = 11;

constexpr uint8_t PUMP_RELAY_PIN = 12;
constexpr uint8_t SERVO_PIN = 13;
constexpr uint8_t ESTOP_PIN = 14;  // INPUT_PULLUP, active LOW

constexpr uint8_t GSM_TX_PIN = 17;  // board TX -> SIM800L RX
constexpr uint8_t GSM_RX_PIN = 18;  // board RX <- SIM800L TX

constexpr uint8_t ULTRASONIC_TRIG_PIN = 16;
constexpr uint8_t ULTRASONIC_ECHO_PIN = 21;
constexpr uint8_t TANK_LEVEL_PIN = 38;    // float switch, INPUT_PULLUP
constexpr uint8_t BATTERY_SENSE_PIN = 1;  // ADC1 channel, through a divider
constexpr uint8_t TEMP_SENSOR_PIN = VYRON_PIN_NONE;

// Platform facts used by the HAL and the capability registry.
constexpr float PLATFORM_VOLTAGE = 3.3f;
constexpr bool FIVE_VOLT_TOLERANT = false;
constexpr uint8_t ADC_BITS = 12;
constexpr uint8_t PWM_BITS = 16;
constexpr uint32_t PWM_FREQ_HZ = 5000;
constexpr bool HAS_HARDWARE_UART = true;
constexpr bool HAS_WIFI = true;
constexpr bool HAS_BLUETOOTH = true;
constexpr bool HAS_OTA = false;
constexpr uint32_t HEAP_BYTES = 320000UL;
constexpr uint32_t SRAM_BYTES = 512000UL;
constexpr uint32_t FLASH_BYTES = 8UL * 1024UL * 1024UL;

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
