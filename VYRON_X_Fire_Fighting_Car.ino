/*
 * VYRON-X Fire Fighting Car
 * Main Arduino firmware
 *
 * Hardware mapping is retained from the uploaded prototype.
 * Verify every pin, motor polarity, sensor polarity and relay polarity
 * against the actual circuit before connecting motors or the pump.
 *
 * Assumptions inherited from the prototype:
 * - Flame sensor outputs are ACTIVE-LOW.
 * - Gas sensor alarm output is ACTIVE-LOW.
 * - Motor driver stops each motor when both inputs are HIGH.
 * - Pump relay is ACTIVE-HIGH.
 * - Servo is connected to pin 13 (not suitable for every Arduino board).
 */

#include <Servo.h>
#include <SoftwareSerial.h>

// ---------- User configuration ----------
const char PHONE_NUMBER[] = "+8801XXXXXXXXX"; // Replace with the emergency number.

// ---------- Pin assignment ----------
const uint8_t GSM_RX_PIN = 2;
const uint8_t GSM_TX_PIN = 3;

const uint8_t FLAME_LEFT_PIN    = 4;
const uint8_t FLAME_RIGHT_PIN   = 5;
const uint8_t FLAME_FRONT_PIN   = 6;
const uint8_t GAS_SENSOR_PIN    = 7;

const uint8_t MOTOR_LEFT_IN1    = 8;
const uint8_t MOTOR_LEFT_IN2    = 9;
const uint8_t MOTOR_RIGHT_IN1   = 10;
const uint8_t MOTOR_RIGHT_IN2   = 11;
const uint8_t PUMP_RELAY_PIN    = 12;
const uint8_t SERVO_PIN         = 13;

// ---------- Tunable timings ----------
const unsigned long SENSOR_SAMPLE_MS = 40;
const unsigned long GAS_ALERT_COOLDOWN_MS = 60000UL;
const unsigned long PUMP_MAX_ON_MS = 8000UL;
const unsigned long SERVO_STEP_MS = 18UL;
const unsigned long CALL_DURATION_MS = 20000UL;
const unsigned long FIRE_CLEAR_CONFIRM_MS = 1500UL;

const int SERVO_MIN_ANGLE = 50;
const int SERVO_MAX_ANGLE = 110;
const int SERVO_HOME_ANGLE = 90;

// ---------- Hardware objects ----------
Servo nozzleServo;
SoftwareSerial sim800L(GSM_RX_PIN, GSM_TX_PIN);

// ---------- Runtime state ----------
bool fireMode = false;
bool pumpRunning = false;
bool callActive = false;
bool servoMovingRight = true;

int servoAngle = SERVO_HOME_ANGLE;

unsigned long lastSensorSample = 0;
unsigned long lastGasAlert = 0;
unsigned long pumpStartedAt = 0;
unsigned long lastServoStep = 0;
unsigned long callStartedAt = 0;
unsigned long fireClearStartedAt = 0;

// ---------- Safe output helpers ----------
void stopMotors() {
  // This stop pattern matches the original prototype.
  digitalWrite(MOTOR_LEFT_IN1, HIGH);
  digitalWrite(MOTOR_LEFT_IN2, HIGH);
  digitalWrite(MOTOR_RIGHT_IN1, HIGH);
  digitalWrite(MOTOR_RIGHT_IN2, HIGH);
}

void moveForward() {
  digitalWrite(MOTOR_LEFT_IN1, HIGH);
  digitalWrite(MOTOR_LEFT_IN2, LOW);
  digitalWrite(MOTOR_RIGHT_IN1, HIGH);
  digitalWrite(MOTOR_RIGHT_IN2, LOW);
}

void turnLeft() {
  digitalWrite(MOTOR_LEFT_IN1, HIGH);
  digitalWrite(MOTOR_LEFT_IN2, LOW);
  digitalWrite(MOTOR_RIGHT_IN1, HIGH);
  digitalWrite(MOTOR_RIGHT_IN2, HIGH);
}

void turnRight() {
  digitalWrite(MOTOR_LEFT_IN1, HIGH);
  digitalWrite(MOTOR_LEFT_IN2, HIGH);
  digitalWrite(MOTOR_RIGHT_IN1, HIGH);
  digitalWrite(MOTOR_RIGHT_IN2, LOW);
}

void stopPump() {
  digitalWrite(PUMP_RELAY_PIN, LOW);
  pumpRunning = false;
}

void startPump() {
  if (!pumpRunning) {
    digitalWrite(PUMP_RELAY_PIN, HIGH);
    pumpRunning = true;
    pumpStartedAt = millis();
    Serial.println(F("Pump started."));
  }
}

bool flameDetected() {
  return digitalRead(FLAME_LEFT_PIN) == LOW ||
         digitalRead(FLAME_RIGHT_PIN) == LOW ||
         digitalRead(FLAME_FRONT_PIN) == LOW;
}

bool frontFlameDetected() {
  return digitalRead(FLAME_FRONT_PIN) == LOW;
}

bool validPhoneNumberConfigured() {
  // Reject the example placeholder until a real number is configured.
  if (PHONE_NUMBER[0] != '+') return false;
  for (size_t i = 0; PHONE_NUMBER[i] != '\\0'; ++i) {
    if (PHONE_NUMBER[i] == 'X' || PHONE_NUMBER[i] == '*') return false;
  }
  return true;
}

void sendGasAlert() {
  if (!validPhoneNumberConfigured()) {
    Serial.println(F("Gas alert: configure PHONE_NUMBER before using GSM."));
    return;
  }

  Serial.println(F("Sending gas alert SMS..."));
  sim800L.println(F("AT+CMGF=1"));
  delay(300);
  sim800L.print(F("AT+CMGS=\""));
  sim800L.print(PHONE_NUMBER);
  sim800L.println(F("\""));
  delay(500);
  sim800L.print(F("VYRON-X ALERT: Gas detected. Check the area immediately."));
  sim800L.write(26);
  delay(1200);
}

void startEmergencyCall() {
  if (callActive || !validPhoneNumberConfigured()) {
    if (!validPhoneNumberConfigured()) {
      Serial.println(F("Emergency call skipped: configure PHONE_NUMBER."));
    }
    return;
  }

  sim800L.print(F("ATD"));
  sim800L.print(PHONE_NUMBER);
  sim800L.println(F(";"));
  callStartedAt = millis();
  callActive = true;
  Serial.println(F("Emergency call started."));
}

void updateEmergencyCall() {
  if (callActive && millis() - callStartedAt >= CALL_DURATION_MS) {
    sim800L.println(F("ATH"));
    callActive = false;
    Serial.println(F("Emergency call ended."));
  }
}

void enterFireMode() {
  if (fireMode) return;

  fireMode = true;
  fireClearStartedAt = 0;
  stopMotors();
  startPump();
  startEmergencyCall();
  Serial.println(F("FIRE DETECTED: vehicle stopped; suppression mode active."));
}

void updateNozzleServo() {
  if (!pumpRunning) {
    nozzleServo.write(SERVO_HOME_ANGLE);
    servoAngle = SERVO_HOME_ANGLE;
    return;
  }

  const unsigned long now = millis();
  if (now - lastServoStep < SERVO_STEP_MS) return;
  lastServoStep = now;

  if (servoMovingRight) {
    ++servoAngle;
    if (servoAngle >= SERVO_MAX_ANGLE) {
      servoAngle = SERVO_MAX_ANGLE;
      servoMovingRight = false;
    }
  } else {
    --servoAngle;
    if (servoAngle <= SERVO_MIN_ANGLE) {
      servoAngle = SERVO_MIN_ANGLE;
      servoMovingRight = true;
    }
  }

  nozzleServo.write(servoAngle);
}

void updateFireMode() {
  stopMotors();

  // Hard software limit: never keep the pump energized indefinitely.
  if (pumpRunning && millis() - pumpStartedAt >= PUMP_MAX_ON_MS) {
    stopPump();
    Serial.println(F("Pump safety timeout reached; pump switched OFF."));
  }

  updateNozzleServo();

  if (!flameDetected()) {
    if (fireClearStartedAt == 0) {
      fireClearStartedAt = millis();
    } else if (millis() - fireClearStartedAt >= FIRE_CLEAR_CONFIRM_MS) {
      stopPump();
      fireMode = false;
      fireClearStartedAt = 0;
      Serial.println(F("Flame sensors clear; returning to navigation."));
    }
  } else {
    fireClearStartedAt = 0;
  }
}

void updateNavigation() {
  const bool leftActive = digitalRead(FLAME_LEFT_PIN) == LOW;
  const bool rightActive = digitalRead(FLAME_RIGHT_PIN) == LOW;
  const bool frontActive = frontFlameDetected();

  if (frontActive) {
    stopMotors();
    enterFireMode();
  } else if (leftActive && !rightActive) {
    turnLeft();
  } else if (rightActive && !leftActive) {
    turnRight();
  } else if (leftActive && rightActive) {
    stopMotors();
  } else {
    moveForward();
  }
}

void setup() {
  Serial.begin(115200);
  sim800L.begin(9600);

  pinMode(FLAME_LEFT_PIN, INPUT);
  pinMode(FLAME_RIGHT_PIN, INPUT);
  pinMode(FLAME_FRONT_PIN, INPUT);
  pinMode(GAS_SENSOR_PIN, INPUT);

  pinMode(MOTOR_LEFT_IN1, OUTPUT);
  pinMode(MOTOR_LEFT_IN2, OUTPUT);
  pinMode(MOTOR_RIGHT_IN1, OUTPUT);
  pinMode(MOTOR_RIGHT_IN2, OUTPUT);
  pinMode(PUMP_RELAY_PIN, OUTPUT);

  // Put actuators into their configured safe state before starting peripherals.
  stopMotors();
  stopPump();

  nozzleServo.attach(SERVO_PIN);
  nozzleServo.write(SERVO_HOME_ANGLE);

  sim800L.println(F("AT"));
  delay(300);
  sim800L.println(F("AT+CMGF=1"));
  delay(300);

  Serial.println(F("VYRON-X Fire Fighting Car firmware ready."));
  Serial.println(F("Check sensor polarity, motor driver and pump relay before operation."));
}

void loop() {
  const unsigned long now = millis();

  updateEmergencyCall();

  if (now - lastSensorSample >= SENSOR_SAMPLE_MS) {
    lastSensorSample = now;

    if (digitalRead(GAS_SENSOR_PIN) == LOW &&
        (lastGasAlert == 0 || now - lastGasAlert >= GAS_ALERT_COOLDOWN_MS)) {
      Serial.println(F("Gas detected."));
      sendGasAlert();
      lastGasAlert = millis();
    }

    if (fireMode) {
      updateFireMode();
    } else {
      updateNavigation();
    }
  }

  // A fire detected by any flame sensor should stop the vehicle.
  if (!fireMode && flameDetected()) {
    if (frontFlameDetected()) {
      enterFireMode();
    }
  }
}
