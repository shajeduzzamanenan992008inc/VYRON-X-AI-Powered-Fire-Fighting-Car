#pragma once
#include <Arduino.h>
#include <stdint.h>

#include "../core/Types.h"

namespace vyron {

enum class CheckResult : uint8_t { Pass = 0, Warn, Fail, Skipped };

struct DiagnosticItem {
  const char* code = "";
  const char* name = "";
  CheckResult result = CheckResult::Skipped;
};

struct SelfTestInputs {
  bool pinMapValid = false;
  bool flamePinsConfigured = false;
  bool gasPinConfigured = false;
  bool motorOutputsSafe = false;
  bool servoAttached = false;
  bool pumpOutputSafe = false;
  bool gsmReady = false;
  bool gsmRegistered = false;
  bool gsmNumberValid = false;
  bool batteryValid = false;
  float batteryVoltage = 0.0f;
  bool tankValid = false;
  bool tankLow = false;
  bool ultrasonicAvailable = false;
  bool dashboardEnabled = false;
  uint32_t faults = 0;
};

/*
 * Startup self-test. Results describe the software command path and the modem
 * responses only. A PASS never proves that an actuator physically moved.
 */
class Diagnostics {
 public:
  void run(const SelfTestInputs& inputs, uint32_t nowMs);
  void print(Stream& out) const;

  uint8_t failures() const { return failures_; }
  uint8_t warnings() const { return warnings_; }
  uint8_t count() const { return count_; }
  const DiagnosticItem& item(uint8_t index) const { return items_[index]; }
  uint32_t ranAt() const { return ranAt_; }

 private:
  void add(const char* code, const char* name, CheckResult result);
  static const char* resultName(CheckResult result);

  DiagnosticItem items_[13];
  uint8_t count_ = 0;
  uint8_t failures_ = 0;
  uint8_t warnings_ = 0;
  uint32_t ranAt_ = 0;
};

}  // namespace vyron
