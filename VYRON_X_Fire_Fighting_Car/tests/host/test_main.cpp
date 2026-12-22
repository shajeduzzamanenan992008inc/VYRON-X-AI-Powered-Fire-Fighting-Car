/*
 * Host unit tests for the pure-logic parts of VYRON-X.
 * Build and run: tests/host/run_tests.sh
 */

#include <stdio.h>
#include <string.h>

#include "Arduino.h"

#include "../../src/audio/AudioSubsystem.h"
#include "../../src/boards/CapabilityRegistry.h"
#include "../../src/config/BoardConfig.h"
#include "../../src/config/FeatureConfig.h"
#include "../../src/config/PinConfig.h"
#include "../../src/core/CommandGate.h"
#include "../../src/core/EventLog.h"
#include "../../src/core/StateMachine.h"
#include "../../src/diagnostics/Diagnostics.h"
#include "../../src/fire_system/SuppressionController.h"
#include "../../src/gsm/GsmModule.h"
#include "../../src/navigation/Navigator.h"
#include "../../src/motors/MotorDriver.h"
#include "../../src/hal/PwmInterface.h"
#include "../../src/safety/SafetyManager.h"
#include "../../src/servo/NozzleServo.h"
#include "../../src/sensors/FlameSensors.h"
#include "../../src/sensors/GasSensor.h"

unsigned long g_fakeMillis = 0;
uint8_t g_pinState[64] = {0};
uint8_t g_pwmAttachedPins[16] = {0};
uint8_t g_pwmAttachedCount = 0;
uint8_t g_pwmPercent[64] = {0};
bool g_pwmAttachFails = false;

namespace vyron {
namespace hal {
namespace pwm {
bool attach(uint8_t pin, uint32_t, uint8_t) {
  if (g_pwmAttachedCount < sizeof(g_pwmAttachedPins)) {
    g_pwmAttachedPins[g_pwmAttachedCount++] = pin;
  }
  return !g_pwmAttachFails;
}
void writeDuty(uint8_t pin, uint32_t duty) {
  if (pin < 64) g_pwmPercent[pin] =
      duty > 255 ? 100 : static_cast<uint8_t>((duty * 100) / 255);
}
void writePercent(uint8_t pin, uint8_t percent) {
  if (pin < 64) g_pwmPercent[pin] = percent > 100 ? 100 : percent;
}
void detach(uint8_t) {}
}  // namespace pwm
namespace servo {
bool g_servoAttachOk = false;
uint8_t g_servoLastAngle = 255;
bool attach(uint8_t, uint16_t, uint16_t) { return g_servoAttachOk; }
void writeAngle(uint8_t, uint8_t angle) { g_servoLastAngle = angle; }
bool attached(uint8_t) { return g_servoAttachOk; }
void detach(uint8_t) {}
}  // namespace servo
}  // namespace hal
}  // namespace vyron

namespace {

int g_failures = 0;
int g_checks = 0;

void pset(uint8_t pin, uint8_t value) { g_pinState[pin] = value; }

#define CHECK(condition)                                              \
  do {                                                                \
    ++g_checks;                                                       \
    if (!(condition)) {                                               \
      ++g_failures;                                                   \
      printf("FAIL %s:%d  %s\n", __FILE__, __LINE__, #condition);     \
    }                                                                 \
  } while (0)

#define CHECK_EQ(a, b) CHECK((a) == (b))

class FakeSerial : public Stream {
 public:
  int available() override { return 0; }
  int read() override { return -1; }
  size_t write(uint8_t value) override {
    if (length_ < sizeof(buffer_) - 1) buffer_[length_++] = static_cast<char>(value);
    return 1;
  }
  const char* buffer() const { return buffer_; }
  size_t length() const { return length_; }
  void clear() {
    length_ = 0;
    buffer_[0] = '\0';
  }
  int countOf(char c) const {
    int total = 0;
    for (size_t i = 0; i < length_; ++i) total += (buffer_[i] == c) ? 1 : 0;
    return total;
  }

 private:
  char buffer_[512] = {0};
  size_t length_ = 0;
};

void testStateMachine() {
  using namespace vyron;
  StateMachine machine(SystemState::Boot);
  CHECK_EQ(machine.state(), SystemState::Boot);

  CHECK(machine.request(SystemState::HardwareSelfTest, 10));
  CHECK(machine.request(SystemState::SystemReady, 20));
  CHECK(machine.request(SystemState::Idle, 30));

  // Skipping suppression preparation must be refused.
  CHECK(!machine.request(SystemState::SuppressionActive, 40));
  CHECK_EQ(machine.rejectedCount(), 1u);
  CHECK_EQ(machine.state(), SystemState::Idle);

  CHECK(machine.request(SystemState::Navigation, 50));
  machine.force(SystemState::EmergencyStop, 60);
  CHECK_EQ(machine.state(), SystemState::EmergencyStop);
  CHECK(!machine.request(SystemState::Navigation, 70));
  CHECK(machine.request(SystemState::HardwareSelfTest, 80));

  CHECK_EQ(strcmp(stateName(SystemState::FireConfirmed), "FIRE_CONFIRMED"), 0);
  CHECK(StateMachine::isCritical(SystemState::EmergencyStop));
  CHECK(StateMachine::isCritical(SystemState::Fault));
  CHECK(!StateMachine::isCritical(SystemState::Idle));
  CHECK(!StateMachine::isAllowed(SystemState::Boot, SystemState::Navigation));

  const StateMachine fresh(SystemState::Boot);
  CHECK_EQ(fresh.transitionCount(), 0u);
}

void testEventLog() {
  using namespace vyron;
  EventLog log;
  for (int i = 0; i < 40; ++i) {
    log.push(static_cast<EventCode>(i % static_cast<int>(EventCode::Count)), i, i);
  }
  CHECK_EQ(log.size(), EventLog::CAPACITY);
  const Event& newest = log.atOldest(EventLog::CAPACITY - 1);
  CHECK_EQ(newest.tsMs, 39u);
  log.clear();
  CHECK_EQ(log.size(), 0u);
}

void testFlameSensors() {
  using namespace vyron;
  for (uint8_t& state : g_pinState) state = LOW;
  pset(4, HIGH);
  pset(5, HIGH);
  pset(6, HIGH);

  FlameConfig config;
  config.activeLow = true;
  config.sampleMs = 10;
  config.debounceMs = 100;
  config.confirmMs = 500;
  config.clearMs = 500;
  config.stuckMs = 100000;

  FlameSensors flame;
  flame.begin(4, 5, 6, config);

  g_fakeMillis = 0;
  flame.update(0);
  CHECK(!flame.report().left);
  CHECK_EQ(flame.report().confidence, 0);

  // Front sensor goes active (LOW with activeLow).
  pset(6, LOW);
  for (uint32_t t = 20; t <= 200; t += 20) flame.update(t);
  CHECK(flame.report().front);
  CHECK_EQ(flame.report().activeCount, 1);
  CHECK_EQ(flame.report().confidence, 40);
  CHECK(!flame.report().confirmed);  // needs 500 ms

  flame.update(700);
  CHECK(flame.report().confirmed);
  CHECK(flame.report().frontConfirmed);

  // Two sensors agreeing give higher confidence.
  pset(4, LOW);
  for (uint32_t t = 720; t <= 900; t += 20) flame.update(t);
  CHECK_EQ(flame.report().activeCount, 2);
  CHECK_EQ(flame.report().confidence, 70);

  // All three for a very long time is flagged as suspect.
  pset(5, LOW);
  for (uint32_t t = 920; t <= 110000; t += 500) flame.update(t);
  CHECK(flame.report().suspect);
}

void testGasSensor() {
  using namespace vyron;
  for (uint8_t& state : g_pinState) state = HIGH;
  GasSensor gas;
  gas.begin(7, true, 100, 1000);

  g_fakeMillis = 0;
  gas.update(0);
  CHECK(!gas.active());

  pset(7, LOW);
  for (uint32_t t = 20; t <= 300; t += 20) gas.update(t);
  CHECK(gas.active());
  CHECK(gas.alertDue(400));
  CHECK(!gas.alertDue(500));  // consumed, one alert per event
  CHECK(!gas.alertDue(600));
}

void testSuppression() {
  using namespace vyron;
  SuppressionConfig config;
  config.maxRunMs = 8000;
  config.cooldownMs = 2000;
  config.verifyMs = 1500;

  SuppressionController pump;
  pump.begin(config, 0);

  CHECK(!pump.start(100, true, false));  // low tank refuses
  CHECK(!pump.pumpOn());
  CHECK(pump.phase() == SuppressionPhase::Blocked);

  SuppressionController pump2;
  pump2.begin(config, 0);
  CHECK(!pump2.start(100, false, true));  // critical fault refuses
  CHECK(!pump2.pumpOn());

  SuppressionController pump3;
  pump3.begin(config, 0);
  CHECK(pump3.start(100, false, false));
  CHECK(pump3.pumpOn());

  // Run limit must switch the pump off.
  pump3.update(8200, true, false, false);
  CHECK(!pump3.pumpOn());
  CHECK(pump3.overrun());
  CHECK(pump3.phase() == SuppressionPhase::Cooldown);

  // Cooldown blocks an immediate restart.
  CHECK(!pump3.start(8300, false, false));
  pump3.update(10500, true, false, false);
  CHECK(pump3.start(10600, false, false));

  // Flame cleared -> stop and verify.
  pump3.update(12000, false, false, false);
  CHECK(!pump3.pumpOn());
  CHECK(pump3.phase() == SuppressionPhase::Verifying);
  pump3.update(13600, false, false, false);
  CHECK(pump3.phase() == SuppressionPhase::Idle);

  // Re-ignition during verification restarts suppression.
  SuppressionController pump4;
  pump4.begin(config, 0);
  CHECK(pump4.start(100, false, false));
  pump4.update(500, false, false, false);
  CHECK(pump4.phase() == SuppressionPhase::Verifying);
  // Re-ignition during verification keeps the pump off; the state machine
  // starts a new FIRE_CONFIRMED cycle and a new suppression run.
  pump4.update(1000, true, false, false);
  CHECK(pump4.phase() == SuppressionPhase::Verifying);
  CHECK(!pump4.pumpOn());
}

void testNavigator() {
  using namespace vyron;
  Navigator nav;
  FlameReport flame;
  OptionalReport sensors;
  uint8_t speed = 0;

  // No valid distance reading: fail safe to STOP.
  CHECK(nav.decide(flame, sensors, false, 0, speed) == MotorCommand::Stop);
  sensors.distanceValid = true;
  sensors.distanceCm = 120;
  CHECK(nav.decide(flame, sensors, false, 0, speed) == MotorCommand::Forward);

  flame.front = true;
  flame.frontConfirmed = true;
  CHECK(nav.decide(flame, sensors, false, 0, speed) == MotorCommand::Stop);
  flame = FlameReport();

  flame.left = true;
  CHECK(nav.decide(flame, sensors, false, 0, speed) == MotorCommand::TurnLeft);
  flame = FlameReport();

  sensors.distanceValid = true;
  sensors.distanceCm = 10;
  CHECK(nav.decide(flame, sensors, false, 0, speed) == MotorCommand::Stop);
  CHECK(nav.obstacleBlocked());

  CHECK(nav.decide(flame, sensors, true, 0, speed) == MotorCommand::Stop);

  // Clear-distance hysteresis: stay stopped inside the clear band.
  Navigator obstacleNav;
  sensors.distanceCm = 20;
  CHECK(obstacleNav.decide(flame, sensors, false, 100, speed) == MotorCommand::Stop);
  sensors.distanceCm = 35;
  CHECK(obstacleNav.decide(flame, sensors, false, 200, speed) == MotorCommand::TurnLeft);
  sensors.distanceCm = 60;
  CHECK(obstacleNav.decide(flame, sensors, false, 300, speed) == MotorCommand::Forward);
  CHECK(!obstacleNav.obstacleBlocked());

  // Fail safe: stale or invalid distance data stops assisted movement.
  sensors.distanceValid = false;
  sensors.distanceCm = 5;
  CHECK(obstacleNav.decide(flame, sensors, false, 400, speed) == MotorCommand::Stop);

  CHECK_EQ(strcmp(driveModeName(DriveMode::Manual), "MANUAL"), 0);
  CHECK_EQ(strcmp(driveModeName(DriveMode::Assisted), "ASSISTED"), 0);
  CHECK_EQ(strcmp(driveModeName(DriveMode::Autonomous), "AUTONOMOUS"), 0);
}

void testSafety() {
  using namespace vyron;
  g_fakeMillis = 0;
  for (uint8_t& state : g_pinState) state = HIGH;

  SafetyManager safety;
  safety.begin(14, true, 30);
  g_fakeMillis = 50;
  safety.update(50);
  CHECK(!safety.estopActive());

  pset(14, LOW);
  g_fakeMillis = 60;
  safety.update(60);  // candidate
  g_fakeMillis = 100;
  safety.update(100);  // debounce passed
  CHECK(safety.estopActive());
  CHECK(safety.actuatorsLocked());
  CHECK((safety.faults() & FAULT_ESTOP) != 0);

  CHECK(!safety.estopLatchReset(200));  // still pressed

  pset(14, HIGH);
  g_fakeMillis = 300;
  safety.update(300);
  g_fakeMillis = 340;
  safety.update(340);
  CHECK(safety.estopLatchReset(400));
  CHECK(!safety.estopActive());
  CHECK((safety.faults() & FAULT_ESTOP) == 0);

  safety.raiseFault(FAULT_MOTOR);
  CHECK(safety.hasCriticalFault());
  safety.raiseFault(FAULT_GSM);
  safety.clearFault(FAULT_MOTOR);
  CHECK(!safety.hasCriticalFault());
  CHECK_EQ(safety.faults(), static_cast<uint32_t>(FAULT_GSM));
}

void testSafetyFailClosed() {
  using namespace vyron;
  g_fakeMillis = 0;
  for (uint8_t& state : g_pinState) state = HIGH;

  // Unconfigured E-stop pin (0xFF) must fail closed: latched, locked, reset denied.
  SafetyManager unconfigured;
  unconfigured.begin(VYRON_PIN_NONE, true, 30);
  unconfigured.update(50);
  CHECK(unconfigured.estopActive());
  CHECK(unconfigured.actuatorsLocked());
  CHECK((unconfigured.faults() & FAULT_ESTOP) != 0);
  CHECK(unconfigured.hasCriticalFault());

  // Reset must be denied while pin is unconfigured.
  CHECK(!unconfigured.estopLatchReset(100));

  // Even after attempting reset, still latched.
  unconfigured.update(200);
  CHECK(unconfigured.estopActive());
  CHECK(unconfigured.actuatorsLocked());
  CHECK((unconfigured.faults() & FAULT_ESTOP) != 0);

  // Configured pin still works normally (regression guard).
  SafetyManager configured;
  configured.begin(14, true, 30);
  g_fakeMillis = 50;
  configured.update(50);
  CHECK(!configured.estopActive());
  CHECK(!configured.actuatorsLocked());
}

// Runs the SIM800L handshake and one SMS.
void testGsm() {
  using namespace vyron;
  FakeSerial serial;
  GsmConfig config;
  config.bootMs = 1000;
  config.atTimeoutMs = 1000;
  config.smsTimeoutMs = 5000;
  config.maxRetries = 3;
  config.smsCooldownMs = 60000;
  config.callEnabled = true;

  GsmModule gsm;
  gsm.begin(&serial, "+8801712345678", config);
  CHECK(!gsm.ready());
  CHECK(gsm.queueAlert("early", 0));
  // The alert is queued but not sent before READY.
  CHECK(gsm.alertPending());

  gsm.update(0);
  CHECK(gsm.state() == GsmState::Boot);
  gsm.update(1200);
  CHECK(gsm.state() == GsmState::At);
  CHECK(strstr(serial.buffer(), "AT") != nullptr);

  serial.clear();
  gsm.handleLine("OK", 1300);
  gsm.update(1300);
  CHECK(gsm.state() == GsmState::TextMode);
  CHECK(strstr(serial.buffer(), "AT+CMGF=1") != nullptr);

  serial.clear();
  gsm.handleLine("OK", 1400);
  gsm.update(1400);
  CHECK(gsm.state() == GsmState::Signal);
  CHECK(strstr(serial.buffer(), "AT+CSQ") != nullptr);

  serial.clear();
  gsm.handleLine("+CSQ: 18,0", 1500);
  gsm.handleLine("OK", 1500);
  gsm.update(1500);
  CHECK(gsm.state() == GsmState::Registration);
  CHECK_EQ(gsm.signalQuality(), 18);
  CHECK(strstr(serial.buffer(), "AT+CREG?") != nullptr);

  serial.clear();
  gsm.handleLine("+CREG: 0,1", 1600);
  gsm.handleLine("OK", 1600);
  gsm.update(1600);
  CHECK(gsm.ready());
  CHECK(gsm.registered());

  // The queued alert starts on the next tick.
  serial.clear();
  gsm.update(1650);
  CHECK(gsm.state() == GsmState::SendingNumber);
  CHECK(strstr(serial.buffer(), "AT+CMGS=\"+8801712345678\"") != nullptr);

  CHECK(!gsm.queueAlert("duplicate", 1700));  // already pending
  serial.clear();
  gsm.handleLine(">", 1700);
  gsm.update(1700);
  CHECK(gsm.state() == GsmState::AwaitingResult);
  CHECK(strstr(serial.buffer(), "early") != nullptr);
  CHECK_EQ(serial.countOf(26), 1);  // Ctrl+Z terminator

  serial.clear();
  gsm.handleLine("+CMGS: 12", 1800);
  gsm.handleLine("OK", 1800);
  gsm.update(1800);
  CHECK(gsm.ready());
  CHECK_EQ(gsm.sentCount(), 1u);
  CHECK(!gsm.alertPending());

  // Cooldown prevents a second message for the same event window.
  CHECK(!gsm.queueAlert("again", 2000));
  CHECK(gsm.queueAlert("later", 70000));

  // Network loss is detected from an unsolicited registration line.
  gsm.handleLine("+CREG: 0,0", 71000);
  gsm.update(71000);
  CHECK(!gsm.ready());

  // Emergency calls are only queued once and respect the cooldown.
  CHECK(gsm.requestCall(90000));
  CHECK(!gsm.requestCall(90001));

  // Test a dashboard-supplied number and ensure ATD OK is not mistaken
  // for an answered call; CONNECT is the positive modem indication.
  FakeSerial dialSerial;
  GsmConfig dialConfig;
  dialConfig.bootMs = 0;
  dialConfig.callEnabled = true;
  GsmModule dialer;
  dialer.begin(&dialSerial, "+8801712345678", dialConfig);
  dialer.update(0);
  dialer.handleLine("OK", 1);
  dialer.update(1);
  dialer.handleLine("OK", 2);
  dialer.update(2);
  dialer.handleLine("+CSQ: 18,0", 3);
  dialer.handleLine("OK", 3);
  dialer.update(3);
  dialer.handleLine("+CREG: 0,1", 4);
  dialer.handleLine("OK", 4);
  dialer.update(4);
  CHECK(dialer.ready());
  CHECK(dialer.requestCall("+8801812345678", 5));
  dialSerial.clear();
  dialer.update(6);
  CHECK(dialer.state() == GsmState::Dialing);
  CHECK(strstr(dialSerial.buffer(), "ATD+8801812345678;") != nullptr);
  dialer.handleLine("OK", 7);
  dialer.update(7);
  CHECK(!dialer.callActive());
  CHECK(dialer.state() == GsmState::Dialing);
  dialer.handleLine("CONNECT", 8);
  dialer.update(8);
  CHECK(dialer.callActive());
  CHECK(dialer.state() == GsmState::InCall);
}

void testGsmIncoming() {
  using namespace vyron;
  FakeSerial serial;
  GsmConfig config;
  config.bootMs = 1000;
  config.atTimeoutMs = 1000;
  config.smsTimeoutMs = 5000;
  config.maxRetries = 3;
  config.smsCooldownMs = 60000;
  config.callEnabled = true;
  config.autoAnswer = false;
  config.ringTimeoutMs = 5000;

  GsmModule gsm;
  gsm.begin(&serial, "+8801712345678", config);
  // Boot to ready.
  gsm.update(0);
  gsm.update(1200);
  serial.clear();
  gsm.handleLine("OK", 1300);
  gsm.update(1300);
  serial.clear();
  gsm.handleLine("OK", 1400);
  gsm.update(1400);
  serial.clear();
  gsm.handleLine("+CSQ: 18,0", 1500);
  gsm.handleLine("OK", 1500);
  gsm.update(1500);
  serial.clear();
  gsm.handleLine("+CREG: 0,1", 1600);
  gsm.handleLine("OK", 1600);
  gsm.update(1600);
  CHECK(gsm.ready());

  // Incoming ring with caller id.
  gsm.handleLine("+CLIP: \"+8801700000000\"", 2000);
  gsm.update(2000);
  CHECK(gsm.incomingCall());
  CHECK(strcmp(gsm.incomingCaller(), "+8801700000000") == 0);
  CHECK(gsm.state() == GsmState::Ringing);

  // Answer is not reported active until the modem accepts ATA.
  CHECK(gsm.answerCall(2100));
  CHECK(!gsm.incomingCall());
  CHECK(!gsm.callActive());
  CHECK(gsm.state() == GsmState::Answering);
  gsm.handleLine("OK", 2110);
  gsm.update(2110);
  CHECK(gsm.callActive());
  CHECK(gsm.state() == GsmState::InCall);

  // DTMF detection.
  gsm.handleLine("+DTMF: 5", 2200);
  CHECK(gsm.lastDtmf() == '5');
  gsm.clearDtmf();
  CHECK(gsm.lastDtmf() == 0);

  // Hangup.
  gsm.hangUp(2300);
  CHECK(!gsm.callActive());
  CHECK(gsm.state() == GsmState::Ready);

  // Ring timeout (missed call) without answer.
  GsmModule gsm2;
  gsm2.begin(&serial, "+8801712345678", config);
  gsm2.update(0);
  gsm2.update(1200);
  serial.clear();
  gsm2.handleLine("OK", 1300);
  gsm2.update(1300);
  serial.clear();
  gsm2.handleLine("OK", 1400);
  gsm2.update(1400);
  serial.clear();
  gsm2.handleLine("+CSQ: 18,0", 1500);
  gsm2.handleLine("OK", 1500);
  gsm2.update(1500);
  serial.clear();
  gsm2.handleLine("+CREG: 0,1", 1600);
  gsm2.handleLine("OK", 1600);
  gsm2.update(1600);
  gsm2.handleLine("RING", 2000);
  gsm2.update(2000);
  CHECK(gsm2.incomingCall());
  gsm2.update(8000);  // beyond ring timeout
  CHECK(!gsm2.incomingCall());
  CHECK(strcmp(gsm2.lastError(), "CALL_NO_ANSWER") == 0);

  // A ring that starts at millis()==0 still has a live timeout.
  GsmModule gsm3;
  GsmConfig zeroConfig = config;
  zeroConfig.bootMs = 0;
  zeroConfig.ringTimeoutMs = 5000;
  gsm3.begin(&serial, "+8801712345678", zeroConfig);
  gsm3.update(0);
  gsm3.handleLine("OK", 0);
  gsm3.update(0);
  gsm3.handleLine("OK", 0);
  gsm3.update(0);
  gsm3.handleLine("+CSQ: 18,0", 0);
  gsm3.handleLine("OK", 0);
  gsm3.update(0);
  gsm3.handleLine("+CREG: 0,1", 0);
  gsm3.handleLine("OK", 0);
  gsm3.update(0);
  CHECK(gsm3.ready());
  gsm3.handleLine("RING", 0);
  gsm3.update(0);
  CHECK(gsm3.incomingCall());
  gsm3.update(5000);
  CHECK(!gsm3.incomingCall());
  CHECK(strcmp(gsm3.lastError(), "CALL_NO_ANSWER") == 0);
}

void testCapabilityRegistry() {
  using namespace vyron;
  // The host test build forces the Mega 2560 adapter.
  CHECK_EQ(boardId(), static_cast<uint8_t>(4));
  CHECK(strstr(boardName(), "Mega") != nullptr);

  CHECK(statusOf(Feature::FlameSensing) == CapabilityStatus::Implemented);
  CHECK(statusOf(Feature::WaterPump) == CapabilityStatus::Implemented);
  CHECK(statusOf(Feature::GsmAlerts) == CapabilityStatus::OptionalHardware);
  CHECK(statusOf(Feature::Wifi) == CapabilityStatus::Unsupported);
  CHECK(statusOf(Feature::WifiDashboard) == CapabilityStatus::Unsupported);
  CHECK(statusOf(Feature::Bluetooth) == CapabilityStatus::Unsupported);
  CHECK(statusOf(Feature::OtaUpdate) == CapabilityStatus::Unsupported);
  CHECK(statusOf(Feature::CameraVision) == CapabilityStatus::Unsupported);

  // Optional hardware is never reported as operational.
  CHECK(!isOperational(Feature::GsmAlerts));
  CHECK(isOperational(Feature::FlameSensing));

  FakeSerial out;
  printCapabilities(out);
  CHECK(strstr(out.buffer(), "CAPABILITIES Arduino Mega 2560") != nullptr);
  CHECK(strstr(out.buffer(), "wifi=UNSUPPORTED") != nullptr);
  CHECK(strstr(out.buffer(), "gsm_alerts=OPTIONAL_HW") != nullptr);

  CHECK(strcmp(featureName(Feature::FlameSensing), "flame_sensing") == 0);
  CHECK(strcmp(statusName(CapabilityStatus::NotVerified), "NOT_VERIFIED") == 0);
}

void testDiagnostics() {
  using namespace vyron;
  Diagnostics diagnostics;
  SelfTestInputs inputs;
  inputs.pinMapValid = true;
  inputs.flamePinsConfigured = true;
  inputs.gasPinConfigured = true;
  inputs.motorOutputsSafe = true;
  inputs.servoAttached = true;
  inputs.pumpOutputSafe = true;
  inputs.gsmReady = true;
  inputs.gsmRegistered = true;
  inputs.gsmNumberValid = true;
  inputs.batteryValid = true;
  inputs.batteryVoltage = 12.0f;
  inputs.tankValid = true;
  diagnostics.run(inputs, 1234);

  CHECK_EQ(diagnostics.count(), 13);
  CHECK_EQ(diagnostics.failures(), 0);
  CHECK_EQ(diagnostics.warnings(), 0);
  CHECK_EQ(diagnostics.ranAt(), 1234u);

  FakeSerial output;
  diagnostics.print(output);
  CHECK(strstr(output.buffer(), "SELFTEST: 13 item(s), 0 fail, 0 warn") != nullptr);
  CHECK(strstr(output.buffer(), "[D01] PASS Controller boot") != nullptr);
  CHECK(strstr(output.buffer(), "[D13] PASS Fault register clear") != nullptr);
}

void testFeatureCompileFlags() {
  using namespace vyron;
  // The registry and the compile flags must agree on the Mega target.
  CHECK_EQ(static_cast<int>(VYRON_HAS_WIFI), 0);
  CHECK_EQ(static_cast<int>(VYRON_HAS_GSM), 1);
  CHECK_EQ(static_cast<int>(VYRON_HAS_DRIVE_PWM), 1);
  CHECK_EQ(static_cast<int>(VYRON_PROFILE), static_cast<int>(VYRON_PROFILE_FULL));
  CHECK(!cfg::ENABLE_EMERGENCY_CALL);
  CHECK(statusOf(Feature::SerialTelemetry) == CapabilityStatus::Implemented);
  CHECK(statusOf(Feature::DrivePwm) == CapabilityStatus::Implemented);
}

void testMotorPwmDirections() {
  using namespace vyron;
  g_pwmAttachedCount = 0;
  g_pwmAttachFails = false;
  memset(g_pwmPercent, 0, sizeof(g_pwmPercent));
  MotorDriver motor;
  motor.begin(8, 9, 10, 11, true);
  CHECK(motor.pwmSupported());
  CHECK_EQ(g_pwmAttachedCount, 4);
  CHECK_EQ(g_pwmAttachedPins[0], 8);
  CHECK_EQ(g_pwmAttachedPins[1], 9);
  CHECK_EQ(g_pwmAttachedPins[2], 10);
  CHECK_EQ(g_pwmAttachedPins[3], 11);

  motor.apply(MotorCommand::Forward, 65);
  CHECK_EQ(g_pwmPercent[8], 65);
  CHECK_EQ(g_pwmPercent[9], 0);
  CHECK_EQ(g_pwmPercent[10], 65);
  CHECK_EQ(g_pwmPercent[11], 0);

  motor.apply(MotorCommand::Backward, 40);
  CHECK_EQ(g_pwmPercent[8], 0);
  CHECK_EQ(g_pwmPercent[9], 40);
  CHECK_EQ(g_pwmPercent[10], 0);
  CHECK_EQ(g_pwmPercent[11], 40);

  motor.stop();
  CHECK_EQ(g_pwmPercent[8], 100);
  CHECK_EQ(g_pwmPercent[9], 100);
  CHECK_EQ(g_pwmPercent[10], 100);
  CHECK_EQ(g_pwmPercent[11], 100);

  // A partial attach failure disables PWM and falls back to digital drive.
  g_pwmAttachedCount = 0;
  g_pwmAttachFails = true;
  MotorDriver fallback;
  fallback.begin(8, 9, 10, 11, true);
  CHECK(!fallback.pwmSupported());
  fallback.apply(MotorCommand::Forward, 30);
  CHECK_EQ(g_pinState[8], HIGH);
  CHECK_EQ(g_pinState[9], LOW);
  CHECK_EQ(g_pinState[10], HIGH);
  CHECK_EQ(g_pinState[11], LOW);
  fallback.stop();
  CHECK_EQ(g_pinState[8], HIGH);
  CHECK_EQ(g_pinState[9], HIGH);
  g_pwmAttachFails = false;
}

void testPinMapValidation() {
  using namespace vyron;
  CHECK(pin::validate() == nullptr);
  CHECK_EQ(pin::MAP.pumpRelay, static_cast<uint8_t>(12));
  CHECK_EQ(pin::MAP.estop, static_cast<uint8_t>(A0));
  CHECK(pin::configured(pin::MAP.servo));

  // A duplicated pin is rejected, not silently accepted.
  pin::PinMap duplicate = pin::MAP;
  duplicate.gas = duplicate.flameLeft;
  CHECK(strcmp(pin::validate(duplicate), "DUPLICATE_PIN") == 0);

  pin::PinMap noPump = pin::MAP;
  noPump.pumpRelay = VYRON_PIN_NONE;
  CHECK(strcmp(pin::validate(noPump), "PUMP_PIN_MISSING") == 0);

  pin::PinMap noEstop = pin::MAP;
  noEstop.estop = VYRON_PIN_NONE;
  CHECK(strcmp(pin::validate(noEstop), "ESTOP_PIN_MISSING") == 0);
}

void testHeldCommandTimeout() {
  using namespace vyron;
  HeldCommand held;
  CHECK(!held.active(0));
  CHECK(held.resolve(0) == MotorCommand::Stop);

  held.apply(MotorCommand::Forward, 70, 1000, 1200);
  CHECK(held.active(1500));
  CHECK(held.resolve(1500) == MotorCommand::Forward);
  CHECK_EQ(held.speedPct(), 70);

  // Command expires: a lost link cannot leave the car driving.
  CHECK(!held.active(2200));
  CHECK(held.resolve(2200) == MotorCommand::Stop);
  CHECK(!held.active(2300));

  held.apply(MotorCommand::TurnLeft, 200, 0, 500);
  CHECK_EQ(held.speedPct(), 100);  // clamped
  held.cancel();
  CHECK(!held.active(10));

  // A stop command cancels immediately.
  held.apply(MotorCommand::Backward, 50, 0, 500);
  held.apply(MotorCommand::Stop, 0, 0, 500);
  CHECK(!held.active(1));
}

void testSensorValidation() {
  using namespace vyron;
  // Missing pins must stay inactive instead of reading random noise.
  FlameConfig config;
  FlameSensors none;
  none.begin(VYRON_PIN_NONE, VYRON_PIN_NONE, VYRON_PIN_NONE, config);
  for (uint32_t t = 0; t <= 2000; t += 100) none.update(t);
  CHECK(!none.report().any);
  CHECK_EQ(none.report().activeCount, 0);

  GasSensor gas;
  gas.begin(VYRON_PIN_NONE, true, 10, 1000);
  gas.update(0);
  gas.update(100);
  CHECK(!gas.active());
  CHECK(!gas.alertDue(200));
}

void testNozzleServo() {
  using namespace vyron;
  ServoConfig config;
  vyron::hal::servo::g_servoAttachOk = true;
  vyron::hal::servo::g_servoLastAngle = 255;

  NozzleServo nozzle;
  nozzle.begin(9, config);
  CHECK(nozzle.attached());
  CHECK_EQ(nozzle.angle(), 90u);

  CHECK(nozzle.setAngle(75));
  CHECK_EQ(nozzle.angle(), 75u);
  CHECK_EQ(vyron::hal::servo::g_servoLastAngle, 75u);
  CHECK(!nozzle.setAngle(49));
  CHECK(!nozzle.setAngle(111));
  CHECK_EQ(nozzle.angle(), 75u);

  // A commanded angle is held instead of snapping back to home.
  nozzle.update(100, false);
  CHECK_EQ(nozzle.angle(), 75u);

  // Pump sweep takes over, then the nozzle homes when sweeping stops.
  nozzle.setSweeping(true);
  nozzle.update(200, true);
  CHECK_EQ(nozzle.angle(), 77u);
  nozzle.setSweeping(false);
  nozzle.update(300, false);
  CHECK_EQ(nozzle.angle(), 90u);

  vyron::hal::servo::g_servoAttachOk = false;
  NozzleServo detached;
  detached.begin(9, config);
  CHECK(!detached.attached());
  CHECK(!detached.setAngle(90));
}

class MockAudioDevice : public vyron::audio::AudioDevice {
 public:
  explicit MockAudioDevice(const vyron::audio::Capabilities& capabilities)
      : beginError_(vyron::audio::Error::None),
        captureError_(vyron::audio::Error::None),
        playbackError_(vyron::audio::Error::None),
        capabilities_(capabilities), initialized_(false) {}

  vyron::audio::Capabilities capabilities() const override {
    return capabilities_;
  }

  vyron::audio::Error begin(const vyron::audio::AudioFormat& input,
                            const vyron::audio::AudioFormat& output) override {
    if (beginError_ != vyron::audio::Error::None) return beginError_;
    if (!input.valid() || !output.valid()) {
      return vyron::audio::Error::InvalidFormat;
    }
    initialized_ = true;
    return vyron::audio::Error::None;
  }

  vyron::audio::Error capture(int16_t* output, size_t capacity,
                              size_t& sampleCount) override {
    sampleCount = 0;
    if (!initialized_) return vyron::audio::Error::DeviceFailure;
    if (!capabilities_.microphone) return vyron::audio::Error::InputUnavailable;
    if (captureError_ != vyron::audio::Error::None) return captureError_;
    if (!output || capacity == 0) return vyron::audio::Error::InvalidArgument;
    for (size_t i = 0; i < capacity; ++i) output[i] = 0;
    sampleCount = capacity;
    return vyron::audio::Error::None;
  }

  vyron::audio::Error playback(const int16_t*, size_t sampleCount) override {
    if (!initialized_) return vyron::audio::Error::DeviceFailure;
    if (!capabilities_.speaker) return vyron::audio::Error::OutputUnavailable;
    if (playbackError_ != vyron::audio::Error::None) return playbackError_;
    return sampleCount ? vyron::audio::Error::None
                       : vyron::audio::Error::InvalidArgument;
  }

  void shutdown() override { initialized_ = false; }

  vyron::audio::Error beginError_;
  vyron::audio::Error captureError_;
  vyron::audio::Error playbackError_;

 private:
  vyron::audio::Capabilities capabilities_;
  bool initialized_;
};

void testAudioSubsystem() {
  using namespace vyron::audio;

  AudioFormat mono;
  mono.sampleRateHz = 16000;
  mono.channels = 1;
  mono.frameDurationMs = 20;
  CHECK(mono.valid());
  CHECK_EQ(mono.frameSamples(), static_cast<size_t>(320));

  AudioFormat unsupportedRate = mono;
  unsupportedRate.sampleRateHz = 11025;
  CHECK(!unsupportedRate.valid());
  CHECK(!mono.matches(unsupportedRate));

  const int16_t stereo[] = {1000, 2000, -1000, -2000};
  int16_t mixed[2] = {0, 0};
  size_t mixedCount = 0;
  PcmFrame frame = {stereo, 4, 16000, 2};
  CHECK(downmixToMono(frame, 16000, mixed, 2, mixedCount) == Error::None);
  CHECK_EQ(mixedCount, static_cast<size_t>(2));
  CHECK_EQ(mixed[0], static_cast<int16_t>(1500));
  CHECK_EQ(mixed[1], static_cast<int16_t>(-1500));
  CHECK(downmixToMono(frame, 8000, mixed, 2, mixedCount) ==
        Error::SampleRateMismatch);
  CHECK(downmixToMono(frame, 16000, mixed, 1, mixedCount) ==
        Error::OutputTooSmall);

  PcmRingBuffer<4> buffer;
  const int16_t first[] = {1, 2, 3};
  const int16_t second[] = {4, 5, 6};
  CHECK(buffer.push(first, 3));
  int16_t drained[4] = {0, 0, 0, 0};
  size_t drainedCount = 0;
  CHECK(buffer.pop(drained, 2, drainedCount));
  CHECK_EQ(drainedCount, static_cast<size_t>(2));
  CHECK_EQ(drained[0], static_cast<int16_t>(1));
  CHECK_EQ(drained[1], static_cast<int16_t>(2));
  CHECK(buffer.push(second, 3));
  CHECK(!buffer.push(second, 1));
  CHECK_EQ(buffer.overflowCount(), 1u);
  CHECK(buffer.pop(drained, 4, drainedCount));
  CHECK_EQ(drainedCount, static_cast<size_t>(4));
  CHECK_EQ(drained[0], static_cast<int16_t>(3));
  CHECK_EQ(drained[1], static_cast<int16_t>(4));
  CHECK_EQ(drained[2], static_cast<int16_t>(5));
  CHECK_EQ(drained[3], static_cast<int16_t>(6));

  EnergyVad vad(900, 2, 2);
  const int16_t quiet[] = {0, 0, 0, 0};
  const int16_t loud[] = {1200, -1200, 1200, -1200};
  CHECK(!vad.update(loud, 4));
  CHECK(vad.update(loud, 4));
  CHECK(vad.update(quiet, 4));
  CHECK(!vad.update(quiet, 4));
  vad.reset();
  CHECK(!vad.speaking());

  Capabilities unavailable;
  VoiceSession session;
  CHECK(!session.start(unavailable));
  CHECK(session.state() == SessionState::Failed);
  CHECK(session.error() == Error::InputUnavailable);

  Capabilities noCodec;
  noCodec.microphone = true;
  CHECK(!session.start(noCodec));
  CHECK(session.error() == Error::CodecUnavailable);

  Capabilities inputOnly;
  inputOnly.microphone = true;
  inputOnly.codec = true;
  CHECK(session.start(inputOnly));
  CHECK(session.stopCapture());
  CHECK(!session.startPlayback());
  CHECK(session.error() == Error::OutputUnavailable);

  Capabilities duplex;
  duplex.microphone = true;
  duplex.speaker = true;
  duplex.codec = true;
  CHECK(session.start(duplex));
  CHECK(session.stopCapture());
  CHECK(session.startPlayback());
  session.networkLost();
  CHECK(session.state() == SessionState::Failed);
  CHECK(session.error() == Error::NetworkUnavailable);

  CHECK(session.start(duplex));
  session.cancel();
  CHECK(session.state() == SessionState::Cancelled);
  CHECK(session.error() == Error::Cancelled);

  MockAudioDevice mock(duplex);
  CHECK(mock.capabilities().microphone);
  CHECK(mock.begin(mono, mono) == Error::None);
  int16_t captured[4] = {1, 1, 1, 1};
  size_t capturedCount = 0;
  CHECK(mock.capture(captured, 4, capturedCount) == Error::None);
  CHECK_EQ(capturedCount, static_cast<size_t>(4));
  CHECK_EQ(captured[0], static_cast<int16_t>(0));
  CHECK(mock.playback(captured, capturedCount) == Error::None);
  mock.shutdown();
  CHECK(mock.capture(captured, 4, capturedCount) == Error::DeviceFailure);

  MockAudioDevice unplugged(inputOnly);
  CHECK(unplugged.begin(mono, mono) == Error::None);
  CHECK(unplugged.playback(captured, 1) == Error::OutputUnavailable);
  Capabilities speakerOnly;
  speakerOnly.speaker = true;
  speakerOnly.codec = true;
  MockAudioDevice unpluggedMic(speakerOnly);
  CHECK(unpluggedMic.begin(mono, mono) == Error::None);
  CHECK(unpluggedMic.capture(captured, 4, capturedCount) ==
        Error::InputUnavailable);
  MockAudioDevice codecFailure(duplex);
  codecFailure.beginError_ = Error::CodecUnavailable;
  CHECK(codecFailure.begin(mono, mono) == Error::CodecUnavailable);
}

void testPhoneNumberRules() {
  using namespace vyron;
  CHECK(!cfg::validPhoneNumber(""));
  CHECK(!cfg::validPhoneNumber("+8801XXXXXXXXX"));
  CHECK(!cfg::validPhoneNumber("8801712345678"));
  CHECK(!cfg::validPhoneNumber("+88017abc"));
  CHECK(cfg::validPhoneNumber("+8801712345678"));
  CHECK(cfg::isPlaceholder("CHANGE_ME_SSID"));
  CHECK(!cfg::isPlaceholder("Home_Network"));
}

}  // namespace

int main() {
  printf("VYRON-X host unit tests\n");
  testStateMachine();
  testEventLog();
  testFlameSensors();
  testGasSensor();
  testSuppression();
  testNavigator();
  testSafety();
  testSafetyFailClosed();
  testGsm();
  testGsmIncoming();
  testCapabilityRegistry();
  testDiagnostics();
  testFeatureCompileFlags();
  testPinMapValidation();
  testMotorPwmDirections();
  testHeldCommandTimeout();
  testSensorValidation();
  testNozzleServo();
  testAudioSubsystem();
  testPhoneNumberRules();

  printf("%d checks, %d failure(s)\n", g_checks, g_failures);
  return g_failures == 0 ? 0 : 1;
}
