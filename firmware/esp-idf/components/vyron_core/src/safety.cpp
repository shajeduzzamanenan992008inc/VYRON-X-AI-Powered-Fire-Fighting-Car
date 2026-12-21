#include "vyron/safety.hpp"

#include <cmath>

namespace vyron {
namespace {

std::string joinNames(uint32_t bits) {
  const auto names = faultNames(bits);
  std::string joined;
  for (std::size_t i = 0; i < names.size(); ++i) {
    if (i != 0) joined += ", ";
    joined += names[i];
  }
  return joined.empty() ? "UNKNOWN" : joined;
}

bool isBlockedState(const std::string& state) {
  return state == "FAULT" || state == "EMERGENCY_STOP" || state == "BOOT" ||
         state == "HARDWARE_SELF_TEST";
}

bool isAlwaysSafe(CommandType type) {
  return type == CommandType::MotionStop || type == CommandType::PumpOff ||
         type == CommandType::Estop;
}

Decision allow() { return Decision{true, "", ""}; }

Decision deny(const std::string& reason, const std::string& detail) {
  return Decision{false, reason, detail};
}

Decision authorizePump(const TelemetrySnapshot& telemetry) {
  if (telemetry.fire_class == "UNKNOWN") {
    return deny("PUMP_BLOCKED", "fire class is not confirmed; water may be unsafe");
  }
  if (telemetry.fire_class != "A") {
    return deny("PUMP_BLOCKED", "class " + telemetry.fire_class +
                                    " fire: water is not an approved agent");
  }
  if (telemetry.tank_valid && telemetry.tank_low) {
    return deny("PUMP_BLOCKED", "water tank is low");
  }
  if (telemetry.battery_valid && telemetry.battery_v < kMinBatteryV) {
    return deny("PUMP_BLOCKED", "battery voltage is below the pump limit");
  }
  if (telemetry.temperature_c > kMaxControllerC) {
    return deny("PUMP_BLOCKED", "controller temperature is too high");
  }
  if (telemetry.pump) {
    return deny("PUMP_BLOCKED", "pump is already running");
  }
  return allow();
}

}  // namespace

const char* commandTypeName(CommandType type) {
  switch (type) {
    case CommandType::MotionForward: return "motion.forward";
    case CommandType::MotionBackward: return "motion.backward";
    case CommandType::MotionLeft: return "motion.left";
    case CommandType::MotionRight: return "motion.right";
    case CommandType::MotionStop: return "motion.stop";
    case CommandType::Estop: return "safety.estop";
    case CommandType::Reset: return "safety.reset";
    case CommandType::PumpOn: return "pump.on";
    case CommandType::PumpOff: return "pump.off";
    case CommandType::NozzleSet: return "nozzle.set";
    case CommandType::ModeSet: return "mode.set";
    case CommandType::Diagnostics: return "system.diagnostics";
  }
  return "unknown";
}

bool parseCommandType(const std::string& name, CommandType& out) {
  static constexpr CommandType kAll[] = {
      CommandType::MotionForward, CommandType::MotionBackward,
      CommandType::MotionLeft, CommandType::MotionRight,
      CommandType::MotionStop, CommandType::Estop,
      CommandType::Reset, CommandType::PumpOn,
      CommandType::PumpOff, CommandType::NozzleSet,
      CommandType::ModeSet, CommandType::Diagnostics,
  };
  for (const auto type : kAll) {
    if (name == commandTypeName(type)) {
      out = type;
      return true;
    }
  }
  return false;
}

std::vector<std::string> faultNames(uint32_t bits) {
  std::vector<std::string> names;
  if (bits & kFaultEstop) names.push_back("ESTOP");
  if (bits & kFaultPumpOverrun) names.push_back("PUMP_OVERRUN");
  if (bits & kFaultTankLow) names.push_back("TANK_LOW");
  if (bits & kFaultBatteryLow) names.push_back("BATTERY_LOW");
  if (bits & kFaultMotor) names.push_back("MOTOR");
  if (bits & kFaultWatchdog) names.push_back("WATCHDOG");
  if (bits & kFaultInvalidState) names.push_back("INVALID_STATE");
  if (bits & kFaultSensorSuspect) names.push_back("SENSOR_SUSPECT");
  return names;
}

Decision authorizeCommand(const CommandRequest& command, const TelemetrySnapshot& telemetry) {
  const CommandType type = command.type;

  // 1. Stopping is always allowed, even with every fault latched.
  if (isAlwaysSafe(type)) return allow();

  // 2. Reset needs the physical switch released and fresh telemetry.
  if (type == CommandType::Reset) {
    if (telemetry.estop_input) {
      return deny("ESTOP_ACTIVE", "release the physical emergency switch first");
    }
    if (!telemetry.connected) {
      return deny("DEVICE_ERROR", "fresh device telemetry is required to reset");
    }
    return allow();
  }

  // 3. Latched emergency stop, critical faults and blocked states.
  if (telemetry.estop) return deny("ESTOP_ACTIVE", "emergency stop is latched");
  if (telemetry.faults & kCriticalFaultMask) {
    return deny("SAFETY_INTERLOCK", "critical fault latched: " + joinNames(telemetry.faults));
  }
  if (isBlockedState(telemetry.state)) {
    return deny("SAFETY_INTERLOCK", "state " + telemetry.state + " does not accept commands");
  }
  if (!telemetry.connected) {
    return deny("DEVICE_ERROR",
                "device telemetry is stale or disconnected; only safe stop commands are allowed");
  }
  if (type == CommandType::MotionStop || type == CommandType::PumpOff) return allow();
  if (type == CommandType::PumpOn) return authorizePump(telemetry);
  if (type == CommandType::ModeSet) {
    if (command.mode == "autonomous") {
      return deny("NOT_IMPLEMENTED", "autonomous mode is not validated; use manual or assisted");
    }
    if (command.mode != "manual" && command.mode != "assisted") {
      return deny("MALFORMED", "mode must be manual, assisted or autonomous");
    }
  }
  if (type == CommandType::NozzleSet) {
    if (command.angle < kNozzleMinAngle || command.angle > kNozzleMaxAngle) {
      return deny("OUT_OF_RANGE", "nozzle angle is outside the allowed range");
    }
  }
  if (type == CommandType::MotionForward || type == CommandType::MotionBackward ||
      type == CommandType::MotionLeft || type == CommandType::MotionRight) {
    if (command.speed < kSpeedMin || command.speed > kSpeedMax) {
      return deny("OUT_OF_RANGE", "speed is outside 0..100");
    }
    if (!std::isfinite(telemetry.battery_v)) {
      return deny("DEVICE_ERROR", "battery reading is invalid");
    }
  }
  return allow();
}

}  // namespace vyron
