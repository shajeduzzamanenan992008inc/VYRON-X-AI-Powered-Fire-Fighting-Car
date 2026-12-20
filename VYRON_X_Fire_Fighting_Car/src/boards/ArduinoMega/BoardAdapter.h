#pragma once
/*
 * VYRON-X board adapter: Arduino Mega 2560.
 *
 * 5 V logic. The emergency stop on A0 uses INPUT_PULLUP. GSM uses
 * SoftwareSerial on D2/D3; Serial (USB) stays free for the console.
 */
#include <stdint.h>

#define VYRON_BOARD_FAMILY_AVR 1
#define VYRON_BOARD_FAMILY_MEGA 1

namespace vyron {
namespace board {

constexpr char NAME[] = "Arduino Mega 2560";
constexpr char FAMILY[] = "Arduino Mega 2560 (ATmega2560, 5 V logic)";
constexpr char MCU[] = "ATmega2560";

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
constexpr uint8_t ESTOP_PIN = A0;

constexpr uint8_t GSM_TX_PIN = 3;
constexpr uint8_t GSM_RX_PIN = 2;

constexpr uint8_t ULTRASONIC_TRIG_PIN = 22;
constexpr uint8_t ULTRASONIC_ECHO_PIN = 23;
constexpr uint8_t TANK_LEVEL_PIN = A2;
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
constexpr uint32_t HEAP_BYTES = 6000UL;   // free SRAM after static use
constexpr uint32_t SRAM_BYTES = 8192UL;
constexpr uint32_t FLASH_BYTES = 256UL * 1024UL;

}  // namespace board
}  // namespace vyron

#define VYRON_HAS_SERVO 1
#define VYRON_HAS_GSM 1
#define VYRON_HAS_HW_UART 0
#define VYRON_HAS_WIFI 0
#define VYRON_HAS_DASHBOARD 0
#define VYRON_HAS_DRIVE_PWM 1
#define VYRON_HAS_ULTRASONIC 1
#define VYRON_HAS_TANK_SENSOR 1
#define VYRON_HAS_BATTERY_SENSE 1
#define VYRON_HAS_ANALOG_TEMP 0
#define VYRON_ANALOG_MAX 1023
#define VYRON_ADC_REF_V 5.0f
#define VYRON_DEFAULT_PROFILE VYRON_PROFILE_FULL
