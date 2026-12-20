#include "GsmModule.h"

#if VYRON_HAS_GSM

#include <stdio.h>
#include <string.h>

#include "../config/FeatureConfig.h"

namespace vyron {

const char* gsmStateName(GsmState state) {
  switch (state) {
    case GsmState::Boot: return "BOOT";
    case GsmState::At: return "AT";
    case GsmState::TextMode: return "TEXT_MODE";
    case GsmState::Signal: return "SIGNAL";
    case GsmState::Registration: return "REGISTRATION";
    case GsmState::Ready: return "READY";
    case GsmState::SendingNumber: return "SENDING_NUMBER";
    case GsmState::AwaitingPrompt: return "AWAITING_PROMPT";
    case GsmState::AwaitingResult: return "AWAITING_RESULT";
    case GsmState::Dialing: return "DIALING";
    case GsmState::InCall: return "IN_CALL";
    case GsmState::Ringing: return "RINGING";
    case GsmState::Answering: return "ANSWERING";
    case GsmState::Backoff: return "BACKOFF";
    default: return "OFF";
  }
}

void GsmModule::begin(Stream* io, const char* phone, const GsmConfig& config) {
  io_ = io;
  phone_ = phone;
  config_ = config;
  phoneValid_ = cfg::validPhoneNumber(phone);
  snprintf(callNumber_, sizeof(callNumber_), "%s", phoneValid_ ? phone : "");
  state_ = GsmState::Boot;
  stateSince_ = 0;
  commandAt_ = 0;
  retries_ = 0;
  failures_ = 0;
  ready_ = false;
  registered_ = false;
  ok_ = error_ = prompt_ = cmsgs_ = false;
  hasAlert_ = false;
  callQueued_ = false;
  callActive_ = false;
  incomingCall_ = false;
  ringTimerActive_ = false;
  ringStartedAt_ = 0;
  callerId_[0] = '\0';
  lastDtmf_ = 0;
  lineLength_ = 0;
  lastError_ = "";
  if (!phoneValid_) lastError_ = "PHONE_PLACEHOLDER";
}

void GsmModule::enter(GsmState next, uint32_t nowMs) {
  state_ = next;
  stateSince_ = nowMs;
}

void GsmModule::armCommand(uint32_t nowMs, uint16_t timeoutMs) {
  commandAt_ = nowMs;
  commandTimeoutMs_ = timeoutMs;
  ok_ = error_ = prompt_ = cmsgs_ = false;
}

void GsmModule::sendCommand(const char* command, uint32_t nowMs,
                            uint16_t timeoutMs) {
  if (io_ == nullptr) return;
  io_->print(command);
  io_->print("\r\n");
  armCommand(nowMs, timeoutMs);
}

bool GsmModule::timedOut(uint32_t nowMs) const {
  return commandTimeoutMs_ > 0 &&
         (nowMs - commandAt_) >= commandTimeoutMs_;
}

void GsmModule::retryOrBackoff(uint32_t nowMs, const char* command) {
  ++retries_;
  if (retries_ < config_.maxRetries && command != nullptr) {
    sendCommand(command, nowMs, config_.atTimeoutMs);
    return;
  }
  ++failures_;
  ready_ = false;
  lastError_ = "INIT_FAILED";
  enter(GsmState::Backoff, nowMs);
}

void GsmModule::readSerial(uint32_t nowMs) {
  if (io_ == nullptr) return;
  while (io_->available() > 0) {
    const int value = io_->read();
    if (value < 0) break;
    const char c = static_cast<char>(value);
    if (c == '\n' || c == '\r') {
      if (lineLength_ > 0) {
        line_[lineLength_] = '\0';
        handleLine(line_, nowMs);
        lineLength_ = 0;
      }
      continue;
    }
    if (lineLength_ < sizeof(line_) - 1) {
      line_[lineLength_++] = c;
    } else {
      lineLength_ = 0;  // drop an oversized line, never overflow
    }
  }
}

void GsmModule::handleLine(const char* raw, uint32_t nowMs) {
  char line[96];
  uint8_t n = 0;
  for (; raw[n] != '\0' && n < sizeof(line) - 1; ++n) line[n] = raw[n];
  line[n] = '\0';

  // Trim leading spaces.
  char* text = line;
  while (*text == ' ') ++text;

  if (strcmp(text, "OK") == 0) {
    ok_ = true;
    return;
  }
  if (strncmp(text, "ERROR", 5) == 0) {
    error_ = true;
    return;
  }
  if (strcmp(text, ">") == 0) {
    prompt_ = true;
    return;
  }
  if (strncmp(text, "+CMGS:", 6) == 0) {
    cmsgs_ = true;
    return;
  }
  if (strncmp(text, "+CSQ:", 5) == 0) {
    const char* p = text + 5;
    while (*p == ' ') ++p;
    int value = 0;
    while (*p >= '0' && *p <= '9') {
      value = value * 10 + (*p - '0');
      ++p;
    }
    if (value >= 0 && value <= 31) signal_ = static_cast<int8_t>(value);
    return;
  }
  if (strncmp(text, "+CREG:", 6) == 0) {
    const char* comma = strchr(text, ',');
    if (comma != nullptr) {
      const char* p = comma + 1;
      while (*p == ' ') ++p;
      const int status = (*p >= '0' && *p <= '9') ? (*p - '0') : -1;
      registered_ = (status == 1 || status == 5);
      networkLost_ = (status == 0 || status == 3);
    }
    return;
  }
  if (strcmp(text, "NO CARRIER") == 0 || strcmp(text, "BUSY") == 0) {
    callActive_ = false;
    incomingCall_ = false;
    ringTimerActive_ = false;
    ringStartedAt_ = 0;
    callEnded_ = true;
    lastError_ = (text[0] == 'B') ? "CALL_BUSY" : "CALL_ENDED";
    return;
  }
  if (strcmp(text, "NO ANSWER") == 0) {
    callEnded_ = true;
    incomingCall_ = false;
    ringTimerActive_ = false;
    ringStartedAt_ = 0;
    lastError_ = "CALL_NO_ANSWER";
    return;
  }
  if (strcmp(text, "RING") == 0) {
    if (!incomingCall_) {
      callerId_[0] = '\0';
      ringStartedAt_ = nowMs;
      ringTimerActive_ = true;
    }
    incomingCall_ = true;
    lastError_ = "";
    return;
  }
  if (strncmp(text, "+CLIP:", 6) == 0) {
    if (!incomingCall_) {
      callerId_[0] = '\0';
      ringStartedAt_ = nowMs;
      ringTimerActive_ = true;
    }
    const char* p = strchr(text, '"');
    if (p != nullptr) {
      ++p;
      uint8_t i = 0;
      while (p[i] != '"' && p[i] != '\0' && i < sizeof(callerId_) - 1) {
        callerId_[i] = p[i];
        ++i;
      }
      callerId_[i] = '\0';
    }
    incomingCall_ = true;
    return;
  }
  if (strncmp(text, "+DTMF:", 6) == 0) {
    const char* p = text + 6;
    while (*p == ' ') ++p;
    if (*p != '\0') lastDtmf_ = *p;
    return;
  }
  if (strcmp(text, "CONNECT") == 0 || strcmp(text, "VOICE CALL: BEGIN") == 0) {
    callActive_ = true;
    incomingCall_ = false;
    callEnded_ = false;
    return;
  }
  (void)nowMs;
}

bool GsmModule::queueAlert(const char* message, uint32_t nowMs) {
  if (message == nullptr || !phoneValid_) {
    lastError_ = phoneValid_ ? "EMPTY_MESSAGE" : "PHONE_PLACEHOLDER";
    return false;
  }
  if (hasAlert_ || callActive_) return false;
  if (lastSmsAt_ != 0 && nowMs - lastSmsAt_ < config_.smsCooldownMs) return false;

  uint8_t i = 0;
  for (; message[i] != '\0' && i < sizeof(pendingMessage_) - 1; ++i) {
    pendingMessage_[i] = message[i];
  }
  pendingMessage_[i] = '\0';
  hasAlert_ = true;
  return true;
}

bool GsmModule::requestCall(uint32_t nowMs) {
  return requestCall(phone_, nowMs);
}

bool GsmModule::requestCall(const char* number, uint32_t nowMs) {
  if (!config_.callEnabled || !cfg::validPhoneNumber(number) ||
      callActive_ || callQueued_ || incomingCall_ ||
      state_ == GsmState::InCall || state_ == GsmState::Dialing ||
      state_ == GsmState::Answering) {
    return false;
  }
  if (lastCallAt_ != 0 && nowMs - lastCallAt_ < config_.callCooldownMs) {
    return false;
  }
  snprintf(callNumber_, sizeof(callNumber_), "%s", number);
  callQueued_ = true;
  return true;
}

void GsmModule::hangUp(uint32_t nowMs) {
  if (io_ == nullptr) return;
  if (!callActive_ && state_ != GsmState::InCall &&
      state_ != GsmState::Dialing && state_ != GsmState::Answering &&
      !incomingCall_) return;
  sendCommand("ATH", nowMs, config_.atTimeoutMs);
  callActive_ = false;
  callQueued_ = false;
  incomingCall_ = false;
  ringTimerActive_ = false;
  ringStartedAt_ = 0;
  callEnded_ = false;
  enter(GsmState::Ready, nowMs);
}

bool GsmModule::answerCall(uint32_t nowMs) {
  if (!incomingCall_ || io_ == nullptr) return false;
  sendCommand("ATA", nowMs, config_.atTimeoutMs);
  incomingCall_ = false;
  ringTimerActive_ = false;
  ringStartedAt_ = 0;
  callActive_ = false;
  lastError_ = "";
  enter(GsmState::Answering, nowMs);
  return true;
}

void GsmModule::rejectCall(uint32_t nowMs) {
  if (!incomingCall_) return;
  if (io_ != nullptr) {
    io_->print("ATH\r\n");
    armCommand(nowMs, config_.atTimeoutMs);
  }
  incomingCall_ = false;
  ringTimerActive_ = false;
  ringStartedAt_ = 0;
  lastError_ = "CALL_REJECTED";
  enter(GsmState::Ready, nowMs);
}

void GsmModule::startSms(uint32_t nowMs) {
  if (io_ == nullptr) return;
  if (lastSmsAt_ != 0 && nowMs - lastSmsAt_ < config_.smsCooldownMs) {
    hasAlert_ = false;
    lastError_ = "SMS_COOLDOWN";
    return;
  }

  char command[48];
  int written = snprintf(command, sizeof(command), "AT+CMGS=\"%s\"", phone_);
  if (written <= 0 || written >= static_cast<int>(sizeof(command))) {
    hasAlert_ = false;
    lastError_ = "BAD_PHONE";
    ++failures_;
    return;
  }

  io_->print(command);
  io_->print("\r\n");
  armCommand(nowMs, 5000);
  enter(GsmState::SendingNumber, nowMs);
}

void GsmModule::smsFailed(uint32_t nowMs) {
  ++retries_;
  ++smsFailCount_;
  ++failures_;
  lastError_ = "SMS_FAILED";
  if (retries_ < config_.maxRetries) {
    hasAlert_ = true;
    startSms(nowMs);
    return;
  }
  hasAlert_ = false;
  // Enter the cooldown window so a failed event cannot flood the modem.
  lastSmsAt_ = nowMs;
  ready_ = false;
  enter(GsmState::Backoff, nowMs);
}

void GsmModule::startCall(uint32_t nowMs) {
  if (io_ == nullptr) return;
  char command[40];
  const char* destination = callNumber_[0] ? callNumber_ : phone_;
  int written = snprintf(command, sizeof(command), "ATD%s;", destination);
  if (written <= 0 || written >= static_cast<int>(sizeof(command))) {
    callQueued_ = false;
    lastError_ = "BAD_PHONE";
    return;
  }
  callEnded_ = false;
  io_->print(command);
  io_->print("\r\n");
  armCommand(nowMs, 5000);
  enter(GsmState::Dialing, nowMs);
}

void GsmModule::update(uint32_t nowMs) {
  readSerial(nowMs);

  if (state_ == GsmState::Off) return;

  switch (state_) {
    case GsmState::Boot:
      if (nowMs - stateSince_ >= config_.bootMs) {
        retries_ = 0;
        sendCommand("AT", nowMs, config_.atTimeoutMs);
        enter(GsmState::At, nowMs);
      }
      break;

    case GsmState::At:
      if (ok_) {
        ok_ = false;
        retries_ = 0;
        sendCommand("AT+CMGF=1", nowMs, config_.atTimeoutMs);
        enter(GsmState::TextMode, nowMs);
      } else if (error_ || timedOut(nowMs)) {
        error_ = false;
        retryOrBackoff(nowMs, "AT");
      }
      break;

    case GsmState::TextMode:
      if (ok_) {
        ok_ = false;
        sendCommand("AT+CSQ", nowMs, config_.atTimeoutMs);
        enter(GsmState::Signal, nowMs);
      } else if (error_ || timedOut(nowMs)) {
        error_ = false;
        retryOrBackoff(nowMs, "AT+CMGF=1");
      }
      break;

    case GsmState::Signal:
      if (ok_) {
        ok_ = false;
        retries_ = 0;
        sendCommand("AT+CREG?", nowMs, config_.atTimeoutMs);
        enter(GsmState::Registration, nowMs);
      } else if (error_ || timedOut(nowMs)) {
        error_ = false;
        retryOrBackoff(nowMs, "AT+CSQ");
      }
      break;

    case GsmState::Registration:
      if (ok_) {
        ok_ = false;
        ready_ = true;
        lastError_ = registered_ ? "" : "NOT_REGISTERED";
        enter(GsmState::Ready, nowMs);
      } else if (error_ || timedOut(nowMs)) {
        error_ = false;
        retryOrBackoff(nowMs, "AT+CREG?");
      }
      break;

    case GsmState::Ready:
      ready_ = true;
      if (incomingCall_) {
        if (config_.autoAnswer) {
          incomingCall_ = false;
          ringTimerActive_ = false;
          ringStartedAt_ = 0;
          sendCommand("ATA", nowMs, config_.atTimeoutMs);
          callActive_ = false;
          lastError_ = "";
          enter(GsmState::Answering, nowMs);
          break;
        }
        if (ringTimerActive_ && nowMs - ringStartedAt_ >= config_.ringTimeoutMs) {
          incomingCall_ = false;
          ringTimerActive_ = false;
          ringStartedAt_ = 0;
          lastError_ = "CALL_NO_ANSWER";
          // fall through to normal ready handling
        } else {
          enter(GsmState::Ringing, nowMs);
          break;
        }
      }
      if (networkLost_) {
        networkLost_ = false;
        ready_ = false;
        lastError_ = "NETWORK_LOST";
        enter(GsmState::Signal, nowMs);
        sendCommand("AT+CSQ", nowMs, config_.atTimeoutMs);
        break;
      }
      if (hasAlert_) {
        startSms(nowMs);
      } else if (callQueued_) {
        callQueued_ = false;
        lastCallAt_ = nowMs;
        startCall(nowMs);
      }
      break;

    case GsmState::SendingNumber:
      if (prompt_) {
        prompt_ = false;
        io_->print(pendingMessage_);
        io_->write(26);  // Ctrl+Z sends the SMS body
        armCommand(nowMs, config_.smsTimeoutMs);
        enter(GsmState::AwaitingResult, nowMs);
      } else if (error_ || timedOut(nowMs)) {
        error_ = false;
        smsFailed(nowMs);
      }
      break;

    case GsmState::AwaitingResult:
      if (ok_) {
        ok_ = false;
        // Some SIM800L clones omit +CMGS. "OK" after the body is the modem
        // acknowledgement. This does not prove human delivery.
        ++sentCount_;
        hasAlert_ = false;
        lastSmsAt_ = nowMs;
        retries_ = 0;
        cmsgs_ = false;
        enter(GsmState::Ready, nowMs);
      } else if (error_ || timedOut(nowMs)) {
        error_ = false;
        smsFailed(nowMs);
      }
      break;

    case GsmState::Dialing:
      // ATD's immediate OK only acknowledges the command. CONNECT means
      // that the remote call was actually established.
      if (callActive_) {
        ++callCount_;
        callStartedAt_ = nowMs;
        callQueued_ = false;
        lastError_ = "";
        enter(GsmState::InCall, nowMs);
      } else if (ok_) {
        ok_ = false;
        commandTimeoutMs_ = 0;
      } else if (error_ || callEnded_) {
        error_ = false;
        callEnded_ = false;
        callQueued_ = false;
        callActive_ = false;
        if (lastError_[0] == '\0') lastError_ = "CALL_FAILED";
        enter(GsmState::Ready, nowMs);
      } else if (commandTimeoutMs_ > 0 && timedOut(nowMs)) {
        callQueued_ = false;
        callActive_ = false;
        lastError_ = "CALL_DIAL_TIMEOUT";
        enter(GsmState::Ready, nowMs);
      } else if (nowMs - stateSince_ >= config_.ringTimeoutMs) {
        callQueued_ = false;
        callActive_ = false;
        lastError_ = "CALL_NO_ANSWER";
        enter(GsmState::Ready, nowMs);
      }
      break;

    case GsmState::Answering:
      if (callActive_ || ok_) {
        ok_ = false;
        callActive_ = true;
        ++callCount_;
        callStartedAt_ = nowMs;
        lastError_ = "";
        enter(GsmState::InCall, nowMs);
      } else if (error_ || timedOut(nowMs)) {
        error_ = false;
        callActive_ = false;
        lastError_ = "CALL_ANSWER_FAILED";
        enter(GsmState::Ready, nowMs);
      }
      break;

    case GsmState::Ringing:
      ready_ = true;
      if (!incomingCall_) {
        enter(GsmState::Ready, nowMs);
        break;
      }
      if (ringTimerActive_ && nowMs - ringStartedAt_ >= config_.ringTimeoutMs) {
        incomingCall_ = false;
        ringTimerActive_ = false;
        ringStartedAt_ = 0;
        lastError_ = "CALL_NO_ANSWER";
        enter(GsmState::Ready, nowMs);
        break;
      }
      break;

    case GsmState::InCall:
      if (!callActive_ || callEnded_) {
        callEnded_ = false;
        callActive_ = false;
        enter(GsmState::Ready, nowMs);
      } else if (nowMs - callStartedAt_ >= config_.callMaxMs) {
        hangUp(nowMs);
      }
      break;

    case GsmState::Backoff:
      if (nowMs - stateSince_ >= config_.reinitMs) {
        retries_ = 0;
        enter(GsmState::At, nowMs);
        sendCommand("AT", nowMs, config_.atTimeoutMs);
      }
      break;

    default:
      break;
  }
}

}  // namespace vyron

#endif  // VYRON_HAS_GSM
