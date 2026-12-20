#pragma once
#include "../config/BoardConfig.h"

// The whole driver is removed on boards whose profile has no GSM transport.
#if VYRON_HAS_GSM

#include <Arduino.h>
#include <stdint.h>

namespace vyron {

enum class GsmState : uint8_t {
  Off = 0,
  Boot,
  At,
  TextMode,
  Signal,
  Registration,
  Ready,
  SendingNumber,
  AwaitingPrompt,
  AwaitingResult,
  Dialing,
  InCall,
  Ringing,
  Answering,
  Backoff
};

const char* gsmStateName(GsmState state);

struct GsmConfig {
  uint32_t bootMs = 1500;
  uint16_t atTimeoutMs = 1500;
  uint16_t smsTimeoutMs = 20000;
  uint8_t maxRetries = 3;
  uint32_t smsCooldownMs = 60000;
  uint32_t callMaxMs = 20000;
  uint32_t reinitMs = 10000;
  uint32_t callCooldownMs = 60000;
  bool callEnabled = false;
  bool autoAnswer = false;
  uint32_t ringTimeoutMs = 30000;
};

/*
 * SIM800L driver. Fully non-blocking: update() advances one step per call.
 * Delivery is only counted after an "OK" response. A failed send enters the
 * cooldown, so one event never floods the contact.
 */
class GsmModule {
 public:
  void begin(Stream* io, const char* phone, const GsmConfig& config);
  void update(uint32_t nowMs);

  // Queues one alert. Returns false when refused (invalid number, busy,
  // duplicate or inside the cooldown).
  bool queueAlert(const char* message, uint32_t nowMs);
  bool requestCall(uint32_t nowMs);
  bool requestCall(const char* number, uint32_t nowMs);
  void hangUp(uint32_t nowMs);

  // Incoming call handling.
  bool incomingCall() const { return incomingCall_; }
  const char* incomingCaller() const { return callerId_; }
  bool answerCall(uint32_t nowMs);
  void rejectCall(uint32_t nowMs);
  char lastDtmf() const { return lastDtmf_; }
  void clearDtmf() { lastDtmf_ = 0; }

  // Test hook: feed one response line as if the modem sent it.
  void handleLine(const char* line, uint32_t nowMs);

  bool ready() const { return ready_; }
  bool registered() const { return registered_; }
  int8_t signalQuality() const { return signal_; }
  GsmState state() const { return state_; }
  uint16_t failureCount() const { return failures_; }
  uint32_t sentCount() const { return sentCount_; }
  uint32_t callCount() const { return callCount_; }
  uint32_t lastSmsAt() const { return lastSmsAt_; }
  bool callActive() const { return callActive_; }
  bool alertPending() const { return hasAlert_; }
  const char* lastError() const { return lastError_; }

 private:
  void enter(GsmState next, uint32_t nowMs);
  void sendCommand(const char* command, uint32_t nowMs, uint16_t timeoutMs);
  void retryOrBackoff(uint32_t nowMs, const char* command);
  void readSerial(uint32_t nowMs);
  void startSms(uint32_t nowMs);
  void smsFailed(uint32_t nowMs);
  void startCall(uint32_t nowMs);
  void armCommand(uint32_t nowMs, uint16_t timeoutMs);
  bool timedOut(uint32_t nowMs) const;

  Stream* io_ = nullptr;
  const char* phone_ = nullptr;
  GsmConfig config_;
  GsmState state_ = GsmState::Off;
  uint32_t stateSince_ = 0;
  uint32_t commandAt_ = 0;
  uint16_t commandTimeoutMs_ = 0;
  uint8_t retries_ = 0;
  uint16_t failures_ = 0;

  bool ready_ = false;
  bool registered_ = false;
  bool phoneValid_ = false;
  int8_t signal_ = 0;

  bool ok_ = false;
  bool error_ = false;
  bool prompt_ = false;
  bool cmsgs_ = false;
  bool networkLost_ = false;
  bool callEnded_ = false;
  bool callQueued_ = false;
  bool callActive_ = false;
  bool hasAlert_ = false;
  bool incomingCall_ = false;
  bool ringTimerActive_ = false;
  uint32_t ringStartedAt_ = 0;
  char callerId_[32] = {0};
  char lastDtmf_ = 0;

  char line_[96] = {0};
  uint8_t lineLength_ = 0;
  char pendingMessage_[120] = {0};
  char callNumber_[24] = {0};
  const char* lastError_ = "";

  uint32_t lastSmsAt_ = 0;
  uint32_t lastCallAt_ = 0;
  uint32_t callStartedAt_ = 0;
  uint32_t sentCount_ = 0;
  uint32_t callCount_ = 0;
  uint16_t smsFailCount_ = 0;
};

}  // namespace vyron

#endif  // VYRON_HAS_GSM
