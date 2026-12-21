#pragma once
/*
 * Deterministic safety validation for the ESP-IDF voice/MCP application.
 *
 * This mirrors platform/vyron/safety.py so the embedded bridge never sends an
 * unsafe command to the vehicle firmware. The firmware itself remains the
 * final physical authority: this gate is an additional, not the only, layer.
 */
#include <cstdint>
#include <string>
#include <vector>

namespace vyron {

enum class CommandType {
  MotionForward,
  MotionBackward,
  MotionLeft,
  MotionRight,
  MotionStop,
  Estop,
  Reset,
  PumpOn,
  PumpOff,
  NozzleSet,
  ModeSet,
  Diagnostics,
};

const char* commandTypeName(CommandType type);
bool parseCommandType(const std::string& name, CommandType& out);

struct TelemetrySnapshot {
  std::string state = "BOOT";
  bool connected = false;
  bool estop = false;        // latched emergency stop
  bool estop_input = false;  // physical switch still pressed
  uint32_t faults = 0;
  std::string fire_class = "UNKNOWN";
  bool tank_valid = false;
  bool tank_low = false;
  bool battery_valid = false;
  double battery_v = 0.0;
  double temperature_c = 0.0;
  bool pump = false;
  bool flame[3] = {false, false, false};
  bool gas = false;
  std::string motor = "STOP";
  int speed_pct = 0;
  std::string mode = "manual";
  int servo_angle = 90;
  bool distance_valid = false;
  int distance_cm = 0;
};

struct CommandRequest {
  CommandType type = CommandType::Diagnostics;
  int speed = 60;
  int angle = 90;
  std::string mode;
};

struct Decision {
  bool accepted = false;
  std::string reason;
  std::string detail;
};

constexpr uint32_t kFaultEstop = 1u << 0;
constexpr uint32_t kFaultPumpOverrun = 1u << 4;
constexpr uint32_t kFaultTankLow = 1u << 5;
constexpr uint32_t kFaultBatteryLow = 1u << 6;
constexpr uint32_t kFaultMotor = 1u << 8;
constexpr uint32_t kFaultWatchdog = 1u << 9;
constexpr uint32_t kFaultInvalidState = 1u << 10;
constexpr uint32_t kFaultSensorSuspect = 1u << 12;
constexpr uint32_t kCriticalFaultMask =
    kFaultEstop | kFaultPumpOverrun | kFaultWatchdog | kFaultMotor | kFaultInvalidState;

constexpr int kSpeedMin = 0;
constexpr int kSpeedMax = 100;
constexpr int kSpeedDefault = 60;
constexpr int kNozzleMinAngle = 50;
constexpr int kNozzleMaxAngle = 110;
constexpr double kMinBatteryV = 10.5;
constexpr double kMaxControllerC = 70.0;

Decision authorizeCommand(const CommandRequest& command, const TelemetrySnapshot& telemetry);
std::vector<std::string> faultNames(uint32_t bits);

}  // namespace vyron
