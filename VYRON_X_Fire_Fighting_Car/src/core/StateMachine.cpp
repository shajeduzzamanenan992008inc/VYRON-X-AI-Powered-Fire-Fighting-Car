#include "StateMachine.h"

#include "Text.h"

namespace vyron {
namespace {

struct Transition {
  SystemState from;
  SystemState to;
};

// Every normal transition. EmergencyStop and Fault are also reachable through
// force() from any state; StateMachine::request() rejects them on purpose.
const Transition kAllowed[] = {
    {SystemState::Boot, SystemState::HardwareSelfTest},

    {SystemState::HardwareSelfTest, SystemState::SystemReady},
    {SystemState::HardwareSelfTest, SystemState::Fault},

    {SystemState::SystemReady, SystemState::Idle},

    {SystemState::Idle, SystemState::Navigation},
    {SystemState::Idle, SystemState::FireSuspected},
    {SystemState::Idle, SystemState::HardwareSelfTest},

    {SystemState::Navigation, SystemState::Idle},
    {SystemState::Navigation, SystemState::ObstacleDetected},
    {SystemState::Navigation, SystemState::FireSuspected},

    {SystemState::ObstacleDetected, SystemState::Navigation},
    {SystemState::ObstacleDetected, SystemState::Idle},
    {SystemState::ObstacleDetected, SystemState::FireSuspected},

    // A single sensor reading raises suspicion; only confirmed detection
    // advances. Clear readings return to Navigation.
    {SystemState::FireSuspected, SystemState::FireConfirmed},
    {SystemState::FireSuspected, SystemState::Navigation},
    {SystemState::FireSuspected, SystemState::Idle},

    {SystemState::FireConfirmed, SystemState::AlertNotification},

    {SystemState::AlertNotification, SystemState::SuppressionReady},
    {SystemState::AlertNotification, SystemState::Idle},

    {SystemState::SuppressionReady, SystemState::SuppressionActive},
    {SystemState::SuppressionReady, SystemState::Idle},

    {SystemState::SuppressionActive, SystemState::SuppressionVerification},

    {SystemState::SuppressionVerification, SystemState::Idle},
    {SystemState::SuppressionVerification, SystemState::FireConfirmed},

    {SystemState::Fault, SystemState::Idle},
    {SystemState::Fault, SystemState::HardwareSelfTest},

    {SystemState::EmergencyStop, SystemState::HardwareSelfTest},
};

}  // namespace

const char* stateName(SystemState state) {
  static char buffer[20];
  switch (state) {
    case SystemState::Boot: return text::copy(PSTR("BOOT"), buffer, sizeof(buffer));
    case SystemState::HardwareSelfTest: return text::copy(PSTR("HARDWARE_SELF_TEST"), buffer, sizeof(buffer));
    case SystemState::SystemReady: return text::copy(PSTR("SYSTEM_READY"), buffer, sizeof(buffer));
    case SystemState::Idle: return text::copy(PSTR("IDLE"), buffer, sizeof(buffer));
    case SystemState::Navigation: return text::copy(PSTR("NAVIGATION"), buffer, sizeof(buffer));
    case SystemState::ObstacleDetected: return text::copy(PSTR("OBSTACLE_DETECTED"), buffer, sizeof(buffer));
    case SystemState::FireSuspected: return text::copy(PSTR("FIRE_SUSPECTED"), buffer, sizeof(buffer));
    case SystemState::FireConfirmed: return text::copy(PSTR("FIRE_CONFIRMED"), buffer, sizeof(buffer));
    case SystemState::SuppressionReady: return text::copy(PSTR("SUPPRESSION_READY"), buffer, sizeof(buffer));
    case SystemState::SuppressionActive: return text::copy(PSTR("SUPPRESSION_ACTIVE"), buffer, sizeof(buffer));
    case SystemState::SuppressionVerification: return text::copy(PSTR("SUPPRESSION_VERIFICATION"), buffer, sizeof(buffer));
    case SystemState::AlertNotification: return text::copy(PSTR("ALERT_NOTIFICATION"), buffer, sizeof(buffer));
    case SystemState::Fault: return text::copy(PSTR("FAULT"), buffer, sizeof(buffer));
    case SystemState::EmergencyStop: return text::copy(PSTR("EMERGENCY_STOP"), buffer, sizeof(buffer));
    default: return text::copy(PSTR("UNKNOWN"), buffer, sizeof(buffer));
  }
}

const char* driveModeName(DriveMode mode) {
  static char buffer[16];
  switch (mode) {
    case DriveMode::Manual: return text::copy(PSTR("MANUAL"), buffer, sizeof(buffer));
    case DriveMode::Assisted: return text::copy(PSTR("ASSISTED"), buffer, sizeof(buffer));
    case DriveMode::Autonomous: return text::copy(PSTR("AUTONOMOUS"), buffer, sizeof(buffer));
    default: return text::copy(PSTR("UNKNOWN"), buffer, sizeof(buffer));
  }
}

const char* faultName(uint32_t bit) {
  static char buffer[20];
  switch (bit) {
    case FAULT_ESTOP: return text::copy(PSTR("ESTOP"), buffer, sizeof(buffer));
    case FAULT_FLAME_SENSOR: return text::copy(PSTR("FLAME_SENSOR"), buffer, sizeof(buffer));
    case FAULT_GAS_SENSOR: return text::copy(PSTR("GAS_SENSOR"), buffer, sizeof(buffer));
    case FAULT_GSM: return text::copy(PSTR("GSM"), buffer, sizeof(buffer));
    case FAULT_PUMP_OVERRUN: return text::copy(PSTR("PUMP_OVERRUN"), buffer, sizeof(buffer));
    case FAULT_TANK_LOW: return text::copy(PSTR("TANK_LOW"), buffer, sizeof(buffer));
    case FAULT_BATTERY_LOW: return text::copy(PSTR("BATTERY_LOW"), buffer, sizeof(buffer));
    case FAULT_SERVO: return text::copy(PSTR("SERVO"), buffer, sizeof(buffer));
    case FAULT_MOTOR: return text::copy(PSTR("MOTOR"), buffer, sizeof(buffer));
    case FAULT_WATCHDOG: return text::copy(PSTR("WATCHDOG"), buffer, sizeof(buffer));
    case FAULT_INVALID_STATE: return text::copy(PSTR("INVALID_STATE"), buffer, sizeof(buffer));
    case FAULT_OBSTACLE_STUCK: return text::copy(PSTR("OBSTACLE_STUCK"), buffer, sizeof(buffer));
    case FAULT_SENSOR_SUSPECT: return text::copy(PSTR("SENSOR_SUSPECT"), buffer, sizeof(buffer));
    default: return text::copy(PSTR("UNKNOWN_FAULT"), buffer, sizeof(buffer));
  }
}

const char* motorCommandName(MotorCommand command) {
  static char buffer[12];
  switch (command) {
    case MotorCommand::Forward: return text::copy(PSTR("FORWARD"), buffer, sizeof(buffer));
    case MotorCommand::Backward: return text::copy(PSTR("BACKWARD"), buffer, sizeof(buffer));
    case MotorCommand::TurnLeft: return text::copy(PSTR("TURN_LEFT"), buffer, sizeof(buffer));
    case MotorCommand::TurnRight: return text::copy(PSTR("TURN_RIGHT"), buffer, sizeof(buffer));
    default: return text::copy(PSTR("STOP"), buffer, sizeof(buffer));
  }
}

StateMachine::StateMachine(SystemState initial) : state_(initial) {}

bool StateMachine::isAllowed(SystemState from, SystemState to) {
  if (from == to) return false;
  for (const Transition& t : kAllowed) {
    if (t.from == from && t.to == to) return true;
  }
  return false;
}

bool StateMachine::isCritical(SystemState state) {
  return state == SystemState::Fault || state == SystemState::EmergencyStop ||
         state == SystemState::Boot || state == SystemState::HardwareSelfTest;
}

bool StateMachine::request(SystemState next, uint32_t nowMs) {
  if (!isAllowed(state_, next)) {
    ++rejected_;
    return false;
  }
  apply(next, nowMs);
  return true;
}

void StateMachine::force(SystemState next, uint32_t nowMs) {
  if (next == state_) return;
  apply(next, nowMs);
}

void StateMachine::apply(SystemState next, uint32_t nowMs) {
  state_ = next;
  enteredAt_ = nowMs;
  ++transitions_;
}

}  // namespace vyron
