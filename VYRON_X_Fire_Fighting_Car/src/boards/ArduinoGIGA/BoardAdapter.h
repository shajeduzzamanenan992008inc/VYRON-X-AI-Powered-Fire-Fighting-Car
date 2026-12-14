#pragma once
/*
 * VYRON-X board adapter: Arduino GIGA R1 WiFi (ABX00063, mbed core).
 *
 * 3.3 V logic on the headers. The 5 V pin is a supply only; do not feed 5 V
 * into a GPIO. The on-board Murata module provides Wi-Fi and Bluetooth, but
 * the HTTP dashboard is NOT built for this core (no bundled WebServer).
 * GSM uses Serial1 on D0/D1.
 */
#include <stdint.h>

#define VYRON_BOARD_FAMILY_GIGA 1

namespace vyron {
namespace board {

constexpr char NAME[] = "Arduino GIGA R1 WiFi";
constexpr char FAMILY[] = "Arduino GIGA R1 WiFi (Cortex-M7, 3.3 V logic)";
constexpr char MCU[] = "STM32H747XI";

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
constexpr uint8_t ESTOP_PIN = A0;  // INPUT_PULLUP, active LOW

constexpr uint8_t GSM_TX_PIN = 1;  // Serial1 TX (D1)
constexpr uint8_t GSM_RX_PIN = 0;  // Serial1 RX (D0)

constexpr uint8_t ULTRASONIC_TRIG_PIN = 22;
constexpr uint8_t ULTRASONIC_ECHO_PIN = 23;
constexpr uint8_t TANK_LEVEL_PIN = A2;
constexpr uint8_t BATTERY_SENSE_PIN = A1;
constexpr uint8_t TEMP_SENSOR_PIN = VYRON_PIN_NONE;

constexpr float PLATFORM_VOLTAGE = 3.3f;
constexpr bool FIVE_VOLT_TOLERANT = false;
constexpr uint8_t ADC_BITS = 16;
constexpr uint8_t PWM_BITS = 16;
constexpr uint32_t PWM_FREQ_HZ = 5000;
constexpr bool HAS_HARDWARE_UART = true;
constexpr bool HAS_WIFI = true;
constexpr bool HAS_BLUETOOTH = true;
constexpr bool HAS_OTA = false;
constexpr uint32_t HEAP_BYTES = 900000UL;
constexpr uint32_t SRAM_BYTES = 1024UL * 1024UL;
constexpr uint32_t FLASH_BYTES = 2UL * 1024UL * 1024UL;

}  // namespace board
}  // namespace vyron

#define VYRON_HAS_SERVO 1
#define VYRON_HAS_GSM 1
#define VYRON_HAS_HW_UART 1
#define VYRON_HAS_WIFI 1
#define VYRON_HAS_DASHBOARD 0  // WebServer is not part of the mbed GIGA core
#define VYRON_HAS_DRIVE_PWM 1
#define VYRON_HAS_ULTRASONIC 1
#define VYRON_HAS_TANK_SENSOR 1
#define VYRON_HAS_BATTERY_SENSE 1
#define VYRON_HAS_ANALOG_TEMP 0
#define VYRON_ANALOG_MAX 65535
#define VYRON_ADC_REF_V 3.3f
#define VYRON_DEFAULT_PROFILE VYRON_PROFILE_FULL
