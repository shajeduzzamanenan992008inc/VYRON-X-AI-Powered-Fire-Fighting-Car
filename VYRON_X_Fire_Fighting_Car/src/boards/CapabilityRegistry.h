#pragma once
/*
 * VYRON-X feature capability registry.
 *
 * Every board reports what it can actually do. The registry is built from the
 * board adapter flags and the selected profile, so it can never advertise a
 * module that was not compiled. "NotVerified" means the code exists but has
 * not been checked on that physical board.
 */

#include <Arduino.h>
#include <stdint.h>

namespace vyron {

enum class Feature : uint8_t {
  FlameSensing = 0,
  GasSensing,
  MotorDrive,
  DrivePwm,
  NozzleServo,
  WaterPump,
  GsmAlerts,
  EmergencyCall,
  Wifi,
  WifiDashboard,
  Bluetooth,
  OtaUpdate,
  ObstacleUltrasonic,
  TankLevel,
  BatteryMonitor,
  TemperatureSense,
  HardwareWatchdog,
  EventLog,
  SerialTelemetry,
  CameraVision,
  Gps,
  ThermalImaging,
  Display,
  Count
};

enum class CapabilityStatus : uint8_t {
  Implemented = 0,     // compiled and used by this build
  OptionalHardware,    // compiled, needs an external module
  LimitedByResources,  // compiled with reduced limits
  Unsupported,         // not available on this board
  NotVerified          // code exists, no physical check yet
};

const char* featureName(Feature feature);
const char* statusName(CapabilityStatus status);
CapabilityStatus statusOf(Feature feature);

// True only when the feature is compiled and usable without extra hardware.
bool isOperational(Feature feature);

// Prints one line per feature. Used at boot and by the 'i' command.
void printCapabilities(Print& out);

// Board identity for logs and the dashboard.
const char* boardName();
const char* boardFamily();
uint8_t boardId();

}  // namespace vyron
