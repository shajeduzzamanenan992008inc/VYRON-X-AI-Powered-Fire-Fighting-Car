#pragma once
#include <stdint.h>

namespace vyron {

enum class SystemState : uint8_t {
  Boot = 0,
  HardwareSelfTest,
  SystemReady,
  Idle,
  Navigation,
  ObstacleDetected,
  FireSuspected,
  FireConfirmed,
  SuppressionReady,
  SuppressionActive,
  SuppressionVerification,
  AlertNotification,
  Fault,
  EmergencyStop,
  Count
};

const char* stateName(SystemState state);

enum FaultBit : uint32_t {
  FAULT_NONE = 0,
  FAULT_ESTOP = 1UL << 0,
  FAULT_FLAME_SENSOR = 1UL << 1,
  FAULT_GAS_SENSOR = 1UL << 2,
  FAULT_GSM = 1UL << 3,
  FAULT_PUMP_OVERRUN = 1UL << 4,
  FAULT_TANK_LOW = 1UL << 5,
  FAULT_BATTERY_LOW = 1UL << 6,
  FAULT_SERVO = 1UL << 7,
  FAULT_MOTOR = 1UL << 8,
  FAULT_WATCHDOG = 1UL << 9,
  FAULT_INVALID_STATE = 1UL << 10,
  FAULT_OBSTACLE_STUCK = 1UL << 11,
  FAULT_SENSOR_SUSPECT = 1UL << 12
};

constexpr uint32_t FAULT_CRITICAL_MASK =
    FAULT_ESTOP | FAULT_PUMP_OVERRUN | FAULT_WATCHDOG | FAULT_MOTOR |
    FAULT_INVALID_STATE;

const char* faultName(uint32_t bit);

enum class MotorCommand : uint8_t { Stop = 0, Forward, Backward, TurnLeft, TurnRight };

const char* motorCommandName(MotorCommand command);

// MANUAL: only fresh operator commands move the car.
// ASSISTED: operator command lease plus obstacle/flame-aware navigation.
// AUTONOMOUS: refused by the firmware until perception is fully validated.
enum class DriveMode : uint8_t { Manual = 0, Assisted, Autonomous };

const char* driveModeName(DriveMode mode);

struct SystemSnapshot {
  SystemState state = SystemState::Boot;
  bool flameLeft = false;
  bool flameRight = false;
  bool flameFront = false;
  uint8_t flameConfidence = 0;
  bool gasActive = false;
  MotorCommand motor = MotorCommand::Stop;
  uint8_t speedPct = 0;
  DriveMode driveMode = DriveMode::Manual;
  bool pumpOn = false;
  uint8_t servoAngle = 0;
  bool gsmReady = false;
  bool gsmRegistered = false;
  int8_t gsmSignal = 0;
  uint32_t faults = 0;
  bool batteryValid = false;
  float batteryVoltage = 0.0f;
  bool tankValid = false;
  bool tankLow = false;
  bool distanceValid = false;
  uint16_t distanceCm = 0;
  bool dashboardOnline = false;
  uint32_t uptimeMs = 0;
  uint32_t transitionCount = 0;
  uint32_t rejectedTransitions = 0;
};

}  // namespace vyron
