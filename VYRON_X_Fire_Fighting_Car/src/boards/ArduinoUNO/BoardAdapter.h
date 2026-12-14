#pragma once
/*
 * VYRON-X board adapter: Arduino UNO R3 (ATmega328P, 5 V logic).
 *
 * The UNO uses the COMPACT profile: no GSM, no dashboard, no ultrasonic, no
 * tank sensor and a shorter event log. The compact profile is what makes the
 * firmware fit in 2 KB of SRAM. Pins 8 and 13 are not PWM capable, so the left
 * motor driver channel runs at full speed (VYRON_HAS_DRIVE_PWM 0).
 */
#include <stdint.h>

#define VYRON_BOARD_FAMILY_AVR 1
#define VYRON_BOARD_FAMILY_328P 1

namespace vyron {
namespace board {

constexpr char NAME[] = "Arduino UNO R3";
constexpr char FAMILY[] = "Arduino UNO R3 (ATmega328P, 5 V logic)";
constexpr char MCU[] = "ATmega328P";

constexpr uint8_t FLAME_LEFT_PIN = 4;
constexpr uint8_t FLAME_RIGHT_PIN = 5;
constexpr uint8_t FLAME_FRONT_PIN = 6;
constexpr uint8_t GAS_SENSOR_PIN = 7;

constexpr uint8_t MOTOR_LEFT_IN1 = 8;
constexpr uint8_t MOTOR_LEFT_IN2 = 9;
constexpr uint8_t MOTOR_RIGHT_IN1 = 10;
constexpr uint8_t MOTOR_RIGHT_IN2 = 11;

constexpr uint8_t PUMP_RELAY_PIN = 12;
constexpr uint8_t SERVO_PIN = 13;  // not PWM capable, but Servo works here
constexpr uint8_t ESTOP_PIN = A0;

constexpr uint8_t GSM_TX_PIN = VYRON_PIN_NONE;
constexpr uint8_t GSM_RX_PIN = VYRON_PIN_NONE;

constexpr uint8_t ULTRASONIC_TRIG_PIN = VYRON_PIN_NONE;
constexpr uint8_t ULTRASONIC_ECHO_PIN = VYRON_PIN_NONE;
constexpr uint8_t TANK_LEVEL_PIN = VYRON_PIN_NONE;
constexpr uint8_t BATTERY_SENSE_PIN = A1;
constexpr uint8_t TEMP_SENSOR_PIN = VYRON_PIN_NONE;

constexpr float PLATFORM_VOLTAGE = 5.0f;
constexpr bool FIVE_VOLT_TOLERANT = true;
constexpr uint8_t ADC_BITS = 10;
constexpr uint8_t PWM_BITS = 8;
constexpr uint32_t PWM_FREQ_HZ = 490;
constexpr bool HAS_HARDWARE_UART = false;
constexpr bool HAS_WIFI = false;
constexpr bool HAS_BLUETOOTH = false;
constexpr bool HAS_OTA = false;
constexpr uint32_t HEAP_BYTES = 600UL;
constexpr uint32_t SRAM_BYTES = 2048UL;
constexpr uint32_t FLASH_BYTES = 32UL * 1024UL;

}  // namespace board
}  // namespace vyron

#define VYRON_HAS_SERVO 1
#define VYRON_HAS_GSM 0
#define VYRON_HAS_HW_UART 0
#define VYRON_HAS_WIFI 0
#define VYRON_HAS_DASHBOARD 0
#define VYRON_HAS_DRIVE_PWM 0  // pin 8 has no PWM on the 328P
#define VYRON_HAS_ULTRASONIC 0
#define VYRON_HAS_TANK_SENSOR 0
#define VYRON_HAS_BATTERY_SENSE 1
#define VYRON_HAS_ANALOG_TEMP 0
#define VYRON_ANALOG_MAX 1023
#define VYRON_ADC_REF_V 5.0f
#define VYRON_DEFAULT_PROFILE VYRON_PROFILE_COMPACT
