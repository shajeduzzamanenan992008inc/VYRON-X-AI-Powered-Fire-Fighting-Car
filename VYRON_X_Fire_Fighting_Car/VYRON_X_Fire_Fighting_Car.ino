/*
 * VYRON-X Fire Fighting Car
 * Universal firmware entry point.
 *
 * Boards: ESP32-S3 (primary), ESP32, Arduino GIGA R1 WiFi, Mega 2560,
 * UNO R3 and Nano Classic. The board is detected at compile time; see
 * src/config/BoardConfig.h and src/boards/.
 *
 * Safety notice: this is an experimental prototype. Software limits do not
 * replace fuses, drivers, a physical emergency stop or human judgement.
 * Never test on a real uncontrolled fire. Never use water on live electrical
 * or flammable-liquid fires.
 *
 * Serial manual control (115200 baud):
 *   w/a/s/d = forward/left/back/right, x = stop, e = emergency stop,
 *   r = reset latched stop or fault, p = 1.5 s pump test, c = calibration
 *   check, i = diagnostics + capabilities, t = telemetry, v = event log,
 *   h = help
 */

#include "src/config/BoardConfig.h"
#include "src/config/FeatureConfig.h"
#include "src/config/PinConfig.h"

#include "src/boards/CapabilityRegistry.h"

#include "src/core/CommandGate.h"
#include "src/core/EventLog.h"
#include "src/core/StateMachine.h"
#include "src/core/Types.h"
#include "src/core/Watchdog.h"

#include "src/hal/HardwareInterface.h"

#include "src/connectivity/WifiDashboard.h"
#include "src/diagnostics/Diagnostics.h"
#include "src/fire_system/SuppressionController.h"
#include "src/gsm/GsmModule.h"
#include "src/motors/MotorDriver.h"
#include "src/navigation/Navigator.h"
#include "src/safety/SafetyManager.h"
#include "src/sensors/FlameSensors.h"
#include "src/sensors/GasSensor.h"
#include "src/sensors/OptionalSensors.h"
#include "src/servo/NozzleServo.h"
#include "src/telemetry/Telemetry.h"

using namespace vyron;

// ------------------------------------------------------------------ modules

StateMachine g_machine(SystemState::Boot);
SafetyManager g_safety;
FlameSensors g_flame;
GasSensor g_gas;
OptionalSensors g_optional;
MotorDriver g_motors;
NozzleServo g_nozzle;
Navigator g_navigator;
SuppressionController g_suppression;
EventLog g_events;
Telemetry g_telemetry;
Diagnostics g_diagnostics;
#if VYRON_HAS_GSM
GsmModule g_gsm;
#endif
#if VYRON_HAS_DASHBOARD
WifiDashboard g_dashboard;
#endif

// -------------------------------------------------------------- app runtime

bool g_diagnosticsRequested = false;
bool g_pumpTestActive = false;
uint32_t g_pumpTestStartedAt = 0;
HeldCommand g_manual;
bool g_alertQueuedThisEvent = false;
bool g_callQueuedThisEvent = false;
bool g_gasWasActive = false;
bool g_pumpWasOn = false;
bool g_faultHintShown = false;

// ------------------------------------------------------------- declarations

SystemSnapshot buildSnapshot(uint32_t now);
void runSelfTest();
void applySafeOutputs();
void enterEmergencyStop();
void handleReset(uint32_t now);
void startPumpTest();
void calibrateSensors();
void printHelp();
void printStatusReport();

// ----------------------------------------------------------------- helpers

void setState(SystemState next, bool forced) {
  const uint32_t now = millis();
  if (forced) {
    g_machine.force(next, now);
  } else if (!g_machine.request(next, now)) {
    g_events.push(EventCode::CommandRejected, now, static_cast<int16_t>(next));
    return;
  }
  g_events.push(EventCode::StateChange, now, static_cast<int16_t>(next));
  Serial.print(F("STATE -> "));
  Serial.println(stateName(next));
}

void applySafeOutputs() {
  g_motors.stop();
  if (g_suppression.pumpOn()) g_suppression.stop(millis());
  g_pumpTestActive = false;
  hal::gpio::writeActiveLow(board::PUMP_RELAY_PIN,
                            !board::PUMP_RELAY_ACTIVE_HIGH);
  g_manual.cancel();
}

void enterEmergencyStop() {
  applySafeOutputs();
  g_safety.raiseFault(FAULT_ESTOP);
  setState(SystemState::EmergencyStop, true);
  Serial.println(F("EMERGENCY STOP latched. Motors and pump are OFF."));
}

void handleReset(uint32_t now) {
  if (g_safety.estopActive()) {
    if (!g_safety.estopLatchReset(now)) {
      Serial.println(F("Reset refused: release the physical switch first."));
      return;
    }
  }
  g_safety.clearAllFaults();
  g_navigator.reset();
  g_alertQueuedThisEvent = false;
  g_callQueuedThisEvent = false;
  g_faultHintShown = false;
  applySafeOutputs();
  g_events.push(EventCode::FaultCleared, now);
  setState(SystemState::HardwareSelfTest, true);
  Serial.println(F("Reset accepted. Re-running self-test."));
}

void startPumpTest() {
  if (g_safety.actuatorsLocked()) {
    Serial.println(F("Pump test refused: fault or emergency stop active."));
    return;
  }
#if VYRON_HAS_TANK_SENSOR
  if (g_optional.report().tankValid && g_optional.report().tankLow) {
    Serial.println(F("Pump test refused: water tank is low."));
    return;
  }
#endif
  if (!g_suppression.start(millis(), false, false)) {
    Serial.println(F("Pump test refused: cooldown still active."));
    return;
  }
  g_pumpTestActive = true;
  g_pumpTestStartedAt = millis();
  g_events.push(EventCode::PumpOn, millis(), 9);
}

void calibrateSensors() {
  const FlameReport& report = g_flame.report();
  Serial.println(F("CALIBRATION CHECK"));
  Serial.print(F("Reading L/R/F: "));
  Serial.print(report.left ? 1 : 0);
  Serial.print(report.right ? 1 : 0);
  Serial.println(report.front ? 1 : 0);
  Serial.println(F("A sensor that reads active with no flame has the wrong"));
  Serial.println(F("polarity or wiring. Fix it; this check does not classify"));
  Serial.println(F("fire risk and cannot make an uncalibrated sensor reliable."));
}

void printHelp() {
  Serial.println(F("Commands: w/a/s/d move, x stop, e E-STOP, r reset,"));
  Serial.println(F("p pump test, c calibration, i diagnostics, t status,"));
  Serial.println(F("v events, h help"));
}

void printStatusReport() {
  const SystemSnapshot snapshot = buildSnapshot(millis());
#if VYRON_HAS_TELEMETRY
  g_telemetry.printSnapshot(snapshot);
#else
  char line[96];
  snprintf(line, sizeof(line),
           "T=%lu state=%s pump=%d faults=0x%lx conf=%u",
           static_cast<unsigned long>(snapshot.uptimeMs),
           stateName(snapshot.state), snapshot.pumpOn ? 1 : 0,
           static_cast<unsigned long>(snapshot.faults),
           snapshot.flameConfidence);
  Serial.println(line);
#endif
  Serial.print(F("pump_phase="));
  Serial.print(suppressionPhaseName(g_suppression.phase()));
#if VYRON_HAS_GSM
  Serial.print(F(" gsm="));
  Serial.print(gsmStateName(g_gsm.state()));
#endif
  Serial.print(F(" transitions="));
  Serial.print(g_machine.transitionCount());
  Serial.print(F(" rejected="));
  Serial.println(g_machine.rejectedCount());
}

SystemSnapshot buildSnapshot(uint32_t now) {
  SystemSnapshot snapshot;
  snapshot.state = g_machine.state();
  snapshot.flameLeft = g_flame.report().left;
  snapshot.flameRight = g_flame.report().right;
  snapshot.flameFront = g_flame.report().front;
  snapshot.flameConfidence = g_flame.report().confidence;
  snapshot.gasActive = g_gas.active();
  snapshot.motor = g_motors.command();
  snapshot.pumpOn = g_suppression.pumpOn();
  snapshot.servoAngle = g_nozzle.angle();
#if VYRON_HAS_GSM
  snapshot.gsmReady = g_gsm.ready();
  snapshot.gsmRegistered = g_gsm.registered();
  snapshot.gsmSignal = g_gsm.signalQuality();
#endif
  snapshot.faults = g_safety.faults();
  snapshot.batteryValid = g_optional.report().batteryValid;
  snapshot.batteryVoltage = g_optional.report().batteryVoltage;
  snapshot.tankValid = g_optional.report().tankValid;
  snapshot.tankLow = g_optional.report().tankLow;
  snapshot.distanceValid = g_optional.report().distanceValid;
  snapshot.distanceCm = g_optional.report().distanceCm;
#if VYRON_HAS_DASHBOARD
  snapshot.dashboardOnline = g_dashboard.online();
#endif
  snapshot.uptimeMs = now;
  snapshot.transitionCount = g_machine.transitionCount();
  snapshot.rejectedTransitions = g_machine.rejectedCount();
  return snapshot;
}

// --------------------------------------------------------------- self-test

void runSelfTest() {
  const char* pinProblem = pin::validate();

  SelfTestInputs inputs;
  inputs.pinMapValid = pinProblem == nullptr;
  inputs.flamePinsConfigured = board::FLAME_LEFT_PIN != VYRON_PIN_NONE &&
                               board::FLAME_RIGHT_PIN != VYRON_PIN_NONE &&
                               board::FLAME_FRONT_PIN != VYRON_PIN_NONE;
  inputs.gasPinConfigured = board::GAS_SENSOR_PIN != VYRON_PIN_NONE;
  inputs.motorOutputsSafe = g_motors.command() == MotorCommand::Stop;
  inputs.servoAttached = g_nozzle.attached();
  inputs.pumpOutputSafe =
      hal::gpio::read(board::PUMP_RELAY_PIN) != board::PUMP_RELAY_ACTIVE_HIGH;
#if VYRON_HAS_GSM
  inputs.gsmNumberValid = cfg::validPhoneNumber(cfg::EMERGENCY_PHONE);
  inputs.gsmReady = g_gsm.ready();
  inputs.gsmRegistered = g_gsm.registered();
#endif
  inputs.batteryValid = g_optional.report().batteryValid;
  inputs.batteryVoltage = g_optional.report().batteryVoltage;
  inputs.tankValid = g_optional.report().tankValid;
  inputs.tankLow = g_optional.report().tankLow;
  inputs.ultrasonicAvailable = VYRON_HAS_ULTRASONIC;
#if VYRON_HAS_DASHBOARD
  inputs.dashboardEnabled = g_dashboard.enabled();
#endif
  inputs.faults = g_safety.faults() & ~FAULT_ESTOP;

  g_diagnostics.run(inputs, millis());
  g_diagnostics.print(Serial);
  if (pinProblem != nullptr) {
    Serial.print(F("Pin map rejected: "));
    Serial.println(pinProblem);
  }
  g_events.push(g_diagnostics.failures() == 0 ? EventCode::SelfTestPass
                                              : EventCode::SelfTestFail,
                millis(), static_cast<int16_t>(g_diagnostics.failures()));
}

// ---------------------------------------------------------- serial console

void handleSerialCommand(char c) {
  const uint32_t now = millis();
  switch (c) {
    case 'w': case 'a': case 's': case 'd': {
      if (g_safety.actuatorsLocked() ||
          StateMachine::isCritical(g_machine.state())) {
        Serial.println(F("Move refused: system is not in a safe state."));
        g_events.push(EventCode::CommandRejected, now);
        return;
      }
      const MotorCommand command =
          (c == 'w')   ? MotorCommand::Forward
          : (c == 's') ? MotorCommand::Backward
          : (c == 'a') ? MotorCommand::TurnLeft
                       : MotorCommand::TurnRight;
      // Every command expires, so a lost console cannot leave the car driving.
      g_manual.apply(command, cfg::DRIVE_SPEED_PCT, now, cfg::MANUAL_HOLD_MS);
      g_events.push(EventCode::ManualOverride, now, static_cast<int16_t>(c));
      break;
    }
    case 'x':
      g_manual.cancel();
      g_motors.stop();
      break;
    case 'e':
      enterEmergencyStop();
      break;
    case 'r':
      handleReset(now);
      break;
    case 'p':
      startPumpTest();
      break;
    case 'c':
      calibrateSensors();
      break;
    case 'i':
      g_diagnosticsRequested = true;
      break;
    case 't':
      printStatusReport();
      break;
    case 'v':
      g_telemetry.printEvents(g_events);
      break;
    case 'h':
      printHelp();
      break;
    default:
      break;
  }
}

void pollSerial() {
  while (Serial.available() > 0) {
    const int value = Serial.read();
    if (value < 0) break;
    const char c = static_cast<char>(value);
    if (c == '\n' || c == '\r' || c == ' ') continue;
    handleSerialCommand(c);
  }
}

// ------------------------------------------------------------- fire alerts

void handleGasAlert(uint32_t now) {
  const bool active = g_gas.active();
  if (active && !g_gasWasActive) {
    g_events.push(EventCode::GasDetected, now);
    Serial.println(F("GAS ALARM: gas sensor active. Water is not started."));
  }
  if (g_gas.alertDue(now)) {
#if VYRON_HAS_GSM
    if (cfg::validPhoneNumber(cfg::EMERGENCY_PHONE)) {
      if (g_gsm.queueAlert("VYRON-X GAS ALERT: gas detected. Check the area.",
                           now)) {
        g_events.push(EventCode::SmsQueued, now, 2);
      }
    } else {
      g_events.push(EventCode::SmsSkipped, now, 2);
      Serial.println(F("Gas SMS skipped: emergency contact is a placeholder."));
    }
#else
    g_events.push(EventCode::SmsSkipped, now, 2);
    Serial.println(F("Gas alert: this profile has no GSM transport."));
#endif
  }
  g_gasWasActive = active;
}

void queueFireAlert(uint32_t now) {
  if (g_alertQueuedThisEvent) return;
  g_alertQueuedThisEvent = true;

#if VYRON_HAS_GSM
  if (!cfg::validPhoneNumber(cfg::EMERGENCY_PHONE)) {
    g_events.push(EventCode::SmsSkipped, now, 1);
    Serial.println(F("Fire SMS skipped: set EMERGENCY_PHONE in FeatureConfig.h."));
  } else if (g_gsm.queueAlert(
                 "VYRON-X ALERT: fire confirmed. Suppression started.", now)) {
    g_events.push(EventCode::SmsQueued, now, 1);
  }

  if (cfg::ENABLE_EMERGENCY_CALL && !g_callQueuedThisEvent) {
    if (g_gsm.requestCall(now)) {
      g_callQueuedThisEvent = true;
      g_events.push(EventCode::CallStarted, now);
    }
  }
#else
  g_events.push(EventCode::SmsSkipped, now, 1);
  Serial.println(F("Fire alert local only: this profile has no GSM transport."));
#endif
}

// --------------------------------------------------------------- actuators

void applyMotor(MotorCommand command, uint8_t speedPct) {
  if (g_safety.actuatorsLocked()) {
    g_motors.stop();
    return;
  }
  g_motors.apply(command, speedPct);
}

void updateFaults(uint32_t now) {
  // A reached pump runtime limit is an expected stop, not a latched fault.
  // FAULT_PUMP_OVERRUN is reserved for future current/flow feedback.
  if (g_flame.report().suspect) {
    g_safety.raiseFault(FAULT_SENSOR_SUSPECT);
  } else {
    g_safety.clearFault(FAULT_SENSOR_SUSPECT);
  }

#if VYRON_HAS_TANK_SENSOR
  if (g_optional.report().tankValid) {
    if (g_optional.report().tankLow) g_safety.raiseFault(FAULT_TANK_LOW);
    else g_safety.clearFault(FAULT_TANK_LOW);
  }
#endif
  if (g_optional.report().batteryValid) {
    if (g_optional.report().batteryVoltage < cfg::BATTERY_CRITICAL_V) {
      g_safety.raiseFault(FAULT_BATTERY_LOW);
    } else {
      g_safety.clearFault(FAULT_BATTERY_LOW);
    }
  }
#if VYRON_HAS_GSM
  if (g_gsm.ready()) g_safety.clearFault(FAULT_GSM);
  else g_safety.raiseFault(FAULT_GSM);
#endif
  (void)now;
}

void updateActuators(uint32_t now) {
  if (g_pumpTestActive && now - g_pumpTestStartedAt >= cfg::PUMP_TEST_MS) {
    g_pumpTestActive = false;
    g_suppression.stop(now);
  }

  bool pumpRequested = g_suppression.pumpOn() || g_pumpTestActive;
  if (g_safety.actuatorsLocked()) pumpRequested = false;

  hal::gpio::write(board::PUMP_RELAY_PIN,
                   board::PUMP_RELAY_ACTIVE_HIGH ? pumpRequested
                                                 : !pumpRequested);

  if (pumpRequested != g_pumpWasOn) {
    g_events.push(pumpRequested ? EventCode::PumpOn : EventCode::PumpOff, now);
    if (!pumpRequested && g_suppression.overrun()) {
      g_events.push(EventCode::PumpTimeout, now);
    }
    g_pumpWasOn = pumpRequested;
  }

  g_nozzle.update(now, pumpRequested && !g_pumpTestActive);
}

// ---------------------------------------------------------- state dispatch

void runNavigation(uint32_t now) {
  const FlameReport& flame = g_flame.report();

  if (flame.any) {
    g_motors.stop();
    setState(SystemState::FireSuspected, false);
    return;
  }

  if (g_manual.active(now)) {
    applyMotor(g_manual.command(), g_manual.speedPct());
    return;
  }
  g_manual.cancel();

  uint8_t speed = cfg::DRIVE_SPEED_PCT;
  const MotorCommand command = g_navigator.decide(
      flame, g_optional.report(), g_safety.actuatorsLocked(), now, speed);

  if (g_navigator.obstacleBlocked() &&
      g_machine.state() != SystemState::ObstacleDetected) {
    g_events.push(EventCode::Obstacle, now,
                  static_cast<int16_t>(g_optional.report().distanceCm));
    g_motors.stop();
    setState(SystemState::ObstacleDetected, false);
    return;
  }
  if (!g_navigator.obstacleBlocked() &&
      g_machine.state() == SystemState::ObstacleDetected) {
    setState(SystemState::Navigation, false);
  }
  applyMotor(command, speed);
}

void dispatchState(uint32_t now) {
  if (g_safety.estopActive()) {
    if (g_machine.state() != SystemState::EmergencyStop) enterEmergencyStop();
    g_motors.stop();
    return;
  }

  const bool criticalFault =
      (g_safety.faults() & FAULT_CRITICAL_MASK) != 0;
  if (criticalFault && g_machine.state() != SystemState::Fault &&
      g_machine.state() != SystemState::HardwareSelfTest &&
      g_machine.state() != SystemState::EmergencyStop) {
    applySafeOutputs();
    setState(SystemState::Fault, true);
    return;
  }

  const FlameReport& flame = g_flame.report();

  switch (g_machine.state()) {
    case SystemState::HardwareSelfTest: {
      runSelfTest();
      if (g_diagnostics.failures() > 0) {
        setState(SystemState::Fault, true);
      } else {
        setState(SystemState::SystemReady, false);
      }
      break;
    }

    case SystemState::SystemReady:
      setState(SystemState::Idle, false);
      break;

    case SystemState::Idle:
      g_motors.stop();
      if (flame.any) {
        setState(SystemState::FireSuspected, false);
      } else {
        setState(SystemState::Navigation, false);
      }
      break;

    case SystemState::Navigation:
    case SystemState::ObstacleDetected:
      runNavigation(now);
      break;

    case SystemState::FireSuspected:
      g_motors.stop();
      if (flame.confirmed) {
        setState(SystemState::FireConfirmed, false);
      } else if (!flame.any && now - g_machine.enteredAt() >= cfg::FLAME_CLEAR_MS) {
        g_navigator.reset();
        setState(SystemState::Navigation, false);
      }
      break;

    case SystemState::FireConfirmed:
      g_motors.stop();
      g_events.push(EventCode::FlameDetected, now, flame.confidence);
      g_alertQueuedThisEvent = false;
      g_callQueuedThisEvent = false;
      setState(SystemState::AlertNotification, false);
      break;

    case SystemState::AlertNotification:
      g_motors.stop();
      queueFireAlert(now);
      setState(SystemState::SuppressionReady, false);
      break;

    case SystemState::SuppressionReady: {
      g_motors.stop();
      const bool tankLow = g_optional.report().tankValid &&
                           g_optional.report().tankLow;
      const bool started =
          g_suppression.start(now, tankLow, g_safety.actuatorsLocked());
      if (started) {
        setState(SystemState::SuppressionActive, false);
      } else if (tankLow) {
        Serial.println(F("Suppression blocked: water tank is low."));
        g_safety.raiseFault(FAULT_TANK_LOW);
        setState(SystemState::Idle, false);
      }
      // Otherwise the pump cooldown is still active; retry on the next tick.
      break;
    }

    case SystemState::SuppressionActive:
      g_motors.stop();
      g_suppression.update(now, flame.confirmed, g_optional.report().tankLow,
                           g_safety.actuatorsLocked());
      if (g_suppression.phase() == SuppressionPhase::Verifying) {
        setState(SystemState::SuppressionVerification, false);
      } else if (!g_suppression.pumpOn()) {
        setState(SystemState::Idle, false);
      }
      break;

    case SystemState::SuppressionVerification:
      g_motors.stop();
      g_suppression.update(now, flame.confirmed, g_optional.report().tankLow,
                           g_safety.actuatorsLocked());
      if (flame.confirmed) {
        g_events.push(EventCode::FlameDetected, now, flame.confidence);
        setState(SystemState::FireConfirmed, false);
      } else if (g_suppression.phase() == SuppressionPhase::Idle) {
        g_events.push(EventCode::FlameCleared, now);
        Serial.println(F("Flame clear verified; returning to IDLE."));
        setState(SystemState::Idle, false);
      }
      break;

    case SystemState::Fault:
      g_motors.stop();
      g_nozzle.setSweeping(false);
      if (!g_faultHintShown) {
        g_faultHintShown = true;
        Serial.print(F("FAULT 0x"));
        Serial.print(g_safety.faults(), HEX);
        Serial.println(F("  fix the cause, then send 'r' to reset."));
      }
      break;

    case SystemState::EmergencyStop:
      g_motors.stop();
      break;

    default:
      break;
  }
}

void consumeDashboardCommands() {
#if VYRON_HAS_DASHBOARD
  ControlCommand command;
  while (g_dashboard.popCommand(command)) {
    switch (command.action) {
      case ControlAction::Forward:
      case ControlAction::Backward:
      case ControlAction::TurnLeft:
      case ControlAction::TurnRight: {
        if (g_safety.actuatorsLocked() ||
            StateMachine::isCritical(g_machine.state())) {
          break;
        }
        const MotorCommand motor =
            (command.action == ControlAction::Forward)
                ? MotorCommand::Forward
            : (command.action == ControlAction::Backward)
                ? MotorCommand::Backward
            : (command.action == ControlAction::TurnLeft)
                ? MotorCommand::TurnLeft
                : MotorCommand::TurnRight;
        g_manual.apply(motor, cfg::DRIVE_SPEED_PCT, millis(),
                       cfg::MANUAL_HOLD_MS);
        g_events.push(EventCode::ManualOverride, millis());
        break;
      }
      case ControlAction::Stop:
        g_manual.cancel();
        g_pumpTestActive = false;
        g_suppression.stop(millis());
        g_motors.stop();
        break;
      case ControlAction::EmergencyStop:
        enterEmergencyStop();
        break;
      case ControlAction::PumpTest:
        startPumpTest();
        break;
      case ControlAction::Calibrate:
        calibrateSensors();
        break;
      case ControlAction::Diagnostics:
        g_diagnosticsRequested = true;
        break;
      default:
        break;
    }
  }
#endif
}

// ------------------------------------------------------------------ setup

void setup() {
  Serial.begin(115200);
  g_events.push(EventCode::Boot, millis());

  // Pump OFF before any other output is configured.
  hal::gpio::configureOutput(board::PUMP_RELAY_PIN,
                             !board::PUMP_RELAY_ACTIVE_HIGH);

  g_motors.begin(board::MOTOR_LEFT_IN1, board::MOTOR_LEFT_IN2,
                 board::MOTOR_RIGHT_IN1, board::MOTOR_RIGHT_IN2,
                 VYRON_HAS_DRIVE_PWM);
  g_motors.stop();

  g_safety.begin(board::ESTOP_PIN, board::ESTOP_ACTIVE_LOW,
                 cfg::ESTOP_DEBOUNCE_MS);

  FlameConfig flameConfig;
  flameConfig.activeLow = board::FLAME_ACTIVE_LOW;
  flameConfig.sampleMs = cfg::SENSOR_SAMPLE_MS;
  flameConfig.debounceMs = cfg::FLAME_DEBOUNCE_MS;
  flameConfig.confirmMs = cfg::FIRE_CONFIRM_MS;
  flameConfig.clearMs = cfg::FLAME_CLEAR_MS;
  flameConfig.stuckMs = cfg::FLAME_STUCK_MS;
  g_flame.begin(board::FLAME_LEFT_PIN, board::FLAME_RIGHT_PIN,
                board::FLAME_FRONT_PIN, flameConfig);

  g_gas.begin(board::GAS_SENSOR_PIN, board::GAS_ACTIVE_LOW,
              cfg::GAS_DEBOUNCE_MS, cfg::GAS_ALERT_COOLDOWN_MS);
  g_optional.begin();

  ServoConfig servoConfig;
  servoConfig.minAngle = cfg::SERVO_MIN_ANGLE;
  servoConfig.maxAngle = cfg::SERVO_MAX_ANGLE;
  servoConfig.homeAngle = cfg::SERVO_HOME_ANGLE;
  servoConfig.stepDeg = cfg::SERVO_STEP_DEG;
  servoConfig.stepMs = cfg::SERVO_STEP_MS;
  g_nozzle.begin(board::SERVO_PIN, servoConfig);

  SuppressionConfig suppressionConfig;
  suppressionConfig.maxRunMs = cfg::PUMP_MAX_RUN_MS;
  suppressionConfig.cooldownMs = cfg::PUMP_COOLDOWN_MS;
  suppressionConfig.verifyMs = cfg::FIRE_CLEAR_CONFIRM_MS;
  g_suppression.begin(suppressionConfig, millis());

#if VYRON_HAS_GSM
  GsmConfig gsmConfig;
  gsmConfig.atTimeoutMs = cfg::GSM_AT_TIMEOUT_MS;
  gsmConfig.smsTimeoutMs = cfg::GSM_SMS_TIMEOUT_MS;
  gsmConfig.maxRetries = cfg::GSM_MAX_RETRIES;
  gsmConfig.smsCooldownMs = cfg::SMS_COOLDOWN_MS;
  gsmConfig.callMaxMs = cfg::CALL_MAX_MS;
  gsmConfig.reinitMs = cfg::GSM_REINIT_MS;
  gsmConfig.callEnabled = cfg::ENABLE_EMERGENCY_CALL;
  hal::uart::begin(cfg::GSM_BAUD);
  g_gsm.begin(hal::uart::stream(), cfg::EMERGENCY_PHONE, gsmConfig);
#endif

  g_telemetry.begin(&Serial, cfg::TELEMETRY_INTERVAL_MS);

#if VYRON_HAS_DASHBOARD
  if (g_dashboard.begin(cfg::WIFI_SSID, cfg::WIFI_PASSWORD,
                        cfg::DASHBOARD_TOKEN, 80)) {
    g_events.push(EventCode::DashboardStart, millis());
    Serial.println(F("Dashboard started on port 80 (token required)."));
  } else {
    Serial.print(F("Dashboard not started: "));
    Serial.println(g_dashboard.lastReason());
  }
#endif

  watchdog::begin(cfg::WATCHDOG_TIMEOUT_MS);
  g_machine.force(SystemState::HardwareSelfTest, millis());
  g_events.push(EventCode::StateChange, millis(),
                static_cast<int16_t>(SystemState::HardwareSelfTest));

  Serial.println();
  Serial.println(F("VYRON-X fire fighting vehicle"));
  Serial.print(F("Board target: "));
  Serial.print(board::NAME);
  Serial.print(F("   MCU: "));
  Serial.println(board::MCU);
  printCapabilities(Serial);
  Serial.println(F("Prototype only. Read docs/SAFETY.md before power-up."));
  printHelp();
}

// ------------------------------------------------------------------- loop

void loop() {
  const uint32_t now = millis();
  watchdog::feed();

  pollSerial();
  consumeDashboardCommands();
  g_safety.update(now);

  g_flame.update(now);
  g_gas.update(now);
  g_optional.update(now);

#if VYRON_HAS_GSM
  g_gsm.update(now);
#endif

  if (g_diagnosticsRequested) {
    g_diagnosticsRequested = false;
    runSelfTest();
    printCapabilities(Serial);
  }

  handleGasAlert(now);
  updateFaults(now);

  dispatchState(now);
  updateActuators(now);

  const SystemSnapshot snapshot = buildSnapshot(now);
#if VYRON_HAS_DASHBOARD
  g_dashboard.publish(snapshot);
  g_dashboard.update();
#endif
  g_telemetry.update(now, snapshot, g_events);
}
