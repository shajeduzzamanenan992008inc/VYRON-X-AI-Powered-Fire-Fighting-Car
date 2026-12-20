#include "CapabilityRegistry.h"

#include <stdio.h>

#include "../config/BoardConfig.h"
#include "../core/Text.h"

namespace vyron {
namespace {

struct Entry {
  Feature feature;
  CapabilityStatus status;
};

// The table is compile-time. A feature that is not compiled can never be
// reported as operational.
constexpr Entry kTable[] = {
    {Feature::FlameSensing, CapabilityStatus::Implemented},
    {Feature::GasSensing, CapabilityStatus::Implemented},
    {Feature::MotorDrive, CapabilityStatus::Implemented},
// The GIGA build has PWM pins, but the HAL cannot select a frequency on the
// mbed core, so the motors run at full speed there.
#if VYRON_HAS_DRIVE_PWM && !defined(ARDUINO_ARCH_MBED)
    {Feature::DrivePwm, CapabilityStatus::Implemented},
#else
    {Feature::DrivePwm, CapabilityStatus::LimitedByResources},
#endif
#if VYRON_HAS_SERVO && defined(ARDUINO_ARCH_MBED)
    // mbed PwmOut path compiles, but no servo was measured on a GIGA board.
    {Feature::NozzleServo, CapabilityStatus::NotVerified},
#elif VYRON_HAS_SERVO
    {Feature::NozzleServo, CapabilityStatus::Implemented},
#else
    {Feature::NozzleServo, CapabilityStatus::Unsupported},
#endif
    {Feature::WaterPump, CapabilityStatus::Implemented},
#if VYRON_HAS_GSM
    {Feature::GsmAlerts, CapabilityStatus::OptionalHardware},
    {Feature::EmergencyCall, CapabilityStatus::OptionalHardware},
#else
    {Feature::GsmAlerts, CapabilityStatus::LimitedByResources},
    {Feature::EmergencyCall, CapabilityStatus::LimitedByResources},
#endif
#if VYRON_HAS_DASHBOARD
    {Feature::Wifi, CapabilityStatus::Implemented},
#elif VYRON_HAS_WIFI
    // Radio present, but this build compiles no networking code (GIGA).
    {Feature::Wifi, CapabilityStatus::NotVerified},
#else
    {Feature::Wifi, CapabilityStatus::Unsupported},
#endif
#if VYRON_HAS_DASHBOARD
    {Feature::WifiDashboard, CapabilityStatus::Implemented},
#elif VYRON_HAS_WIFI
    {Feature::WifiDashboard, CapabilityStatus::Unsupported},
#else
    {Feature::WifiDashboard, CapabilityStatus::Unsupported},
#endif
#if defined(VYRON_BOARD_FAMILY_ESP32S3) || defined(VYRON_BOARD_FAMILY_ESP32) || \
    defined(VYRON_BOARD_FAMILY_GIGA)
    {Feature::Bluetooth, CapabilityStatus::NotVerified},
#else
    {Feature::Bluetooth, CapabilityStatus::Unsupported},
#endif
    {Feature::OtaUpdate, CapabilityStatus::Unsupported},
#if VYRON_HAS_ULTRASONIC
    {Feature::ObstacleUltrasonic, CapabilityStatus::OptionalHardware},
#else
    {Feature::ObstacleUltrasonic, CapabilityStatus::LimitedByResources},
#endif
#if VYRON_HAS_TANK_SENSOR
    {Feature::TankLevel, CapabilityStatus::OptionalHardware},
#else
    {Feature::TankLevel, CapabilityStatus::LimitedByResources},
#endif
#if VYRON_HAS_BATTERY_SENSE
    {Feature::BatteryMonitor, CapabilityStatus::OptionalHardware},
#else
    {Feature::BatteryMonitor, CapabilityStatus::Unsupported},
#endif
#if VYRON_HAS_ANALOG_TEMP
    {Feature::TemperatureSense, CapabilityStatus::OptionalHardware},
#else
    {Feature::TemperatureSense, CapabilityStatus::Unsupported},
#endif
#if defined(ARDUINO_ARCH_ESP32) || defined(ARDUINO_ARCH_AVR)
    {Feature::HardwareWatchdog, CapabilityStatus::Implemented},
#else
    // The mbed GIGA port has no watchdog binding in this firmware yet.
    {Feature::HardwareWatchdog, CapabilityStatus::Unsupported},
#endif
    {Feature::EventLog, CapabilityStatus::Implemented},
#if VYRON_HAS_TELEMETRY
    {Feature::SerialTelemetry, CapabilityStatus::Implemented},
#else
    {Feature::SerialTelemetry, CapabilityStatus::LimitedByResources},
#endif
    {Feature::CameraVision, CapabilityStatus::Unsupported},
    {Feature::Gps, CapabilityStatus::Unsupported},
    {Feature::ThermalImaging, CapabilityStatus::Unsupported},
    {Feature::Display, CapabilityStatus::Unsupported},
};

constexpr size_t kTableSize = sizeof(kTable) / sizeof(kTable[0]);

}  // namespace

const char* featureName(Feature feature) {
  static char buffer[24];
  switch (feature) {
    case Feature::FlameSensing: return text::copy(PSTR("flame_sensing"), buffer, sizeof(buffer));
    case Feature::GasSensing: return text::copy(PSTR("gas_sensing"), buffer, sizeof(buffer));
    case Feature::MotorDrive: return text::copy(PSTR("motor_drive"), buffer, sizeof(buffer));
    case Feature::DrivePwm: return text::copy(PSTR("drive_pwm"), buffer, sizeof(buffer));
    case Feature::NozzleServo: return text::copy(PSTR("nozzle_servo"), buffer, sizeof(buffer));
    case Feature::WaterPump: return text::copy(PSTR("water_pump"), buffer, sizeof(buffer));
    case Feature::GsmAlerts: return text::copy(PSTR("gsm_alerts"), buffer, sizeof(buffer));
    case Feature::EmergencyCall: return text::copy(PSTR("emergency_call"), buffer, sizeof(buffer));
    case Feature::Wifi: return text::copy(PSTR("wifi"), buffer, sizeof(buffer));
    case Feature::WifiDashboard: return text::copy(PSTR("wifi_dashboard"), buffer, sizeof(buffer));
    case Feature::Bluetooth: return text::copy(PSTR("bluetooth"), buffer, sizeof(buffer));
    case Feature::OtaUpdate: return text::copy(PSTR("ota_update"), buffer, sizeof(buffer));
    case Feature::ObstacleUltrasonic: return text::copy(PSTR("obstacle_ultrasonic"), buffer, sizeof(buffer));
    case Feature::TankLevel: return text::copy(PSTR("tank_level"), buffer, sizeof(buffer));
    case Feature::BatteryMonitor: return text::copy(PSTR("battery_monitor"), buffer, sizeof(buffer));
    case Feature::TemperatureSense: return text::copy(PSTR("temperature_sense"), buffer, sizeof(buffer));
    case Feature::HardwareWatchdog: return text::copy(PSTR("hardware_watchdog"), buffer, sizeof(buffer));
    case Feature::EventLog: return text::copy(PSTR("event_log"), buffer, sizeof(buffer));
    case Feature::SerialTelemetry: return text::copy(PSTR("serial_telemetry"), buffer, sizeof(buffer));
    case Feature::CameraVision: return text::copy(PSTR("camera_vision"), buffer, sizeof(buffer));
    case Feature::Gps: return text::copy(PSTR("gps"), buffer, sizeof(buffer));
    case Feature::ThermalImaging: return text::copy(PSTR("thermal_imaging"), buffer, sizeof(buffer));
    case Feature::Display: return text::copy(PSTR("display"), buffer, sizeof(buffer));
    default: return text::copy(PSTR("unknown"), buffer, sizeof(buffer));
  }
}

const char* statusName(CapabilityStatus status) {
  static char buffer[20];
  switch (status) {
    case CapabilityStatus::Implemented: return text::copy(PSTR("IMPLEMENTED"), buffer, sizeof(buffer));
    case CapabilityStatus::OptionalHardware: return text::copy(PSTR("OPTIONAL_HW"), buffer, sizeof(buffer));
    case CapabilityStatus::LimitedByResources: return text::copy(PSTR("LIMITED"), buffer, sizeof(buffer));
    case CapabilityStatus::Unsupported: return text::copy(PSTR("UNSUPPORTED"), buffer, sizeof(buffer));
    case CapabilityStatus::NotVerified: return text::copy(PSTR("NOT_VERIFIED"), buffer, sizeof(buffer));
    default: return text::copy(PSTR("UNKNOWN"), buffer, sizeof(buffer));
  }
}

CapabilityStatus statusOf(Feature feature) {
  for (size_t i = 0; i < kTableSize; ++i) {
    if (kTable[i].feature == feature) return kTable[i].status;
  }
  return CapabilityStatus::Unsupported;
}

bool isOperational(Feature feature) {
  return statusOf(feature) == CapabilityStatus::Implemented;
}

void printCapabilities(Print& out) {
  out.print(F("CAPABILITIES "));
  out.print(board::NAME);
  out.print(F(" profile="));
#if VYRON_PROFILE == VYRON_PROFILE_COMPACT
  out.println(F("COMPACT"));
#else
  out.println(F("FULL"));
#endif
  for (size_t i = 0; i < kTableSize; ++i) {
    out.print(F("  "));
    out.print(featureName(kTable[i].feature));
    out.print('=');
    out.println(statusName(kTable[i].status));
  }
}

const char* boardName() { return board::NAME; }
const char* boardFamily() { return board::FAMILY; }
uint8_t boardId() { return static_cast<uint8_t>(VYRON_TARGET_BOARD); }

}  // namespace vyron
