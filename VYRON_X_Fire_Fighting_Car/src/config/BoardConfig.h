#pragma once
/*
 * VYRON-X board selection.
 *
 * The target board is detected from the compiler at build time. Each board has
 * its own adapter in src/boards/<Board>/BoardAdapter.h. An unknown or
 * ambiguous target stops the build with a clear error; the firmware never
 * falls back silently to another board's pin map.
 *
 * To force a board (for tests or a custom build), define VYRON_TARGET_BOARD
 * with one of the VYRON_BOARD_* numbers below.
 */

#include <Arduino.h>
#include <stdint.h>

#define VYRON_BOARD_ESP32S3 1
#define VYRON_BOARD_ESP32 2
#define VYRON_BOARD_GIGA 3
#define VYRON_BOARD_MEGA 4
#define VYRON_BOARD_UNO 5
#define VYRON_BOARD_NANO 6

#define VYRON_PIN_NONE 0xFF

// Firmware profiles. The profile decides which optional modules are compiled.
#define VYRON_PROFILE_FULL 1
#define VYRON_PROFILE_COMPACT 2

#ifndef VYRON_TARGET_BOARD
#define VYRON_BOARD_AUTODETECTED 1

#if defined(ARDUINO_ARCH_ESP32) && defined(CONFIG_IDF_TARGET_ESP32S3)
#define VYRON_TARGET_BOARD VYRON_BOARD_ESP32S3
#elif defined(ARDUINO_ARCH_ESP32) && defined(CONFIG_IDF_TARGET_ESP32)
#define VYRON_TARGET_BOARD VYRON_BOARD_ESP32
#elif defined(ARDUINO_ARCH_ESP32)
#error "VYRON-X: this ESP32 variant has no adapter. Supported: ESP32, ESP32-S3. Add src/boards/<Board>/BoardAdapter.h."
#elif defined(ARDUINO_ARCH_MBED) && defined(ARDUINO_GIGA)
#define VYRON_TARGET_BOARD VYRON_BOARD_GIGA
#elif defined(ARDUINO_ARCH_MBED)
#error "VYRON-X: only the Arduino GIGA R1 WiFi is supported from the mbed core. Other mbed boards need their own adapter."
#elif defined(__AVR_ATmega2560__)
#define VYRON_TARGET_BOARD VYRON_BOARD_MEGA
#elif defined(ARDUINO_AVR_NANO)
#define VYRON_TARGET_BOARD VYRON_BOARD_NANO
#elif defined(ARDUINO_AVR_UNO)
#define VYRON_TARGET_BOARD VYRON_BOARD_UNO
#elif defined(__AVR_ATmega328P__)
#error "VYRON-X: a 328P board was detected but the variant is unknown (UNO or Nano?). Select the exact board in the IDE, or define VYRON_TARGET_BOARD."
#else
#error "VYRON-X: unsupported board. Add a pin map in src/boards/ and select it in config/BoardConfig.h."
#endif
#endif  // VYRON_TARGET_BOARD

#if VYRON_TARGET_BOARD == VYRON_BOARD_ESP32S3
#include "../boards/ESP32S3/BoardAdapter.h"
#elif VYRON_TARGET_BOARD == VYRON_BOARD_ESP32
#include "../boards/ESP32/BoardAdapter.h"
#elif VYRON_TARGET_BOARD == VYRON_BOARD_GIGA
#include "../boards/ArduinoGIGA/BoardAdapter.h"
#elif VYRON_TARGET_BOARD == VYRON_BOARD_MEGA
#include "../boards/ArduinoMega/BoardAdapter.h"
#elif VYRON_TARGET_BOARD == VYRON_BOARD_UNO
#include "../boards/ArduinoUNO/BoardAdapter.h"
#elif VYRON_TARGET_BOARD == VYRON_BOARD_NANO
#include "../boards/ArduinoNano/BoardAdapter.h"
#else
#error "VYRON-X: VYRON_TARGET_BOARD is not a known board number."
#endif

// A forced board must still match the compiler, otherwise the pin map and the
// real MCU disagree. Tests force the Mega adapter on the host, so the check is
// skipped when no Arduino architecture is defined.
#if !defined(VYRON_BOARD_AUTODETECTED) && defined(ARDUINO_ARCH_AVR)
#if (VYRON_TARGET_BOARD == VYRON_BOARD_MEGA) && !defined(__AVR_ATmega2560__)
#error "VYRON-X: VYRON_TARGET_BOARD=Mega but the compiler target is not an ATmega2560."
#endif
#if ((VYRON_TARGET_BOARD == VYRON_BOARD_UNO) || (VYRON_TARGET_BOARD == VYRON_BOARD_NANO)) && \
    !defined(__AVR_ATmega328P__)
#error "VYRON-X: VYRON_TARGET_BOARD=UNO/Nano but the compiler target is not an ATmega328P."
#endif
#endif

// ------------------------------------------------------------------ profile
#ifndef VYRON_PROFILE
#define VYRON_PROFILE VYRON_DEFAULT_PROFILE
#endif

#if (VYRON_PROFILE != VYRON_PROFILE_FULL) && (VYRON_PROFILE != VYRON_PROFILE_COMPACT)
#error "VYRON-X: VYRON_PROFILE must be VYRON_PROFILE_FULL or VYRON_PROFILE_COMPACT."
#endif

#if VYRON_PROFILE == VYRON_PROFILE_COMPACT
// Compact profile: remove the modules that do not fit in 2 KB of SRAM.
#undef VYRON_HAS_GSM
#define VYRON_HAS_GSM 0
#undef VYRON_HAS_DASHBOARD
#define VYRON_HAS_DASHBOARD 0
#undef VYRON_HAS_ULTRASONIC
#define VYRON_HAS_ULTRASONIC 0
#undef VYRON_HAS_TANK_SENSOR
#define VYRON_HAS_TANK_SENSOR 0
#undef VYRON_HAS_ANALOG_TEMP
#define VYRON_HAS_ANALOG_TEMP 0
#define VYRON_HAS_TELEMETRY 0
#define VYRON_EVENT_LOG_CAPACITY 12
#else
#define VYRON_HAS_TELEMETRY 1
#define VYRON_EVENT_LOG_CAPACITY 32
#endif

// The physical emergency stop is always fitted. It is independent of firmware.
namespace vyron {
namespace board {
constexpr bool ESTOP_ACTIVE_LOW = true;
constexpr bool FLAME_ACTIVE_LOW = true;  // prototype sensors are active LOW
constexpr bool GAS_ACTIVE_LOW = true;
constexpr bool PUMP_RELAY_ACTIVE_HIGH = true;
}  // namespace board
}  // namespace vyron
