#include "Diagnostics.h"

#include "../config/FeatureConfig.h"

namespace vyron {

const char* Diagnostics::resultName(CheckResult result) {
  switch (result) {
    case CheckResult::Pass: return "PASS";
    case CheckResult::Warn: return "WARN";
    case CheckResult::Fail: return "FAIL";
    default: return "SKIP";
  }
}

void Diagnostics::add(const char* code, const char* name, CheckResult result) {
  if (count_ >= 13) return;
  items_[count_].code = code;
  items_[count_].name = name;
  items_[count_].result = result;
  ++count_;
  if (result == CheckResult::Fail) ++failures_;
  if (result == CheckResult::Warn) ++warnings_;
}

void Diagnostics::run(const SelfTestInputs& in, uint32_t nowMs) {
  count_ = 0;
  failures_ = 0;
  warnings_ = 0;
  ranAt_ = nowMs;

  add("D01", "Controller boot", CheckResult::Pass);
  add("D02", "Pin map valid",
      in.pinMapValid ? CheckResult::Pass : CheckResult::Fail);
  add("D03", "Flame inputs configured",
      in.flamePinsConfigured ? CheckResult::Pass : CheckResult::Fail);
  add("D04", "Gas input configured",
      in.gasPinConfigured ? CheckResult::Pass : CheckResult::Fail);
  add("D05", "Motor outputs at safe stop",
      in.motorOutputsSafe ? CheckResult::Pass : CheckResult::Fail);
  add("D06", "Pump output commanded OFF",
      in.pumpOutputSafe ? CheckResult::Pass : CheckResult::Fail);
  add("D07", "Servo attach", in.servoAttached ? CheckResult::Pass
                                             : CheckResult::Warn);
  add("D08", "GSM modem responds", in.gsmReady ? CheckResult::Pass
                                              : CheckResult::Warn);
  add("D09", "GSM network registration",
      in.gsmRegistered ? CheckResult::Pass : CheckResult::Warn);
  add("D10", "Emergency contact configured",
      in.gsmNumberValid ? CheckResult::Pass : CheckResult::Warn);
  add("D11", "Battery sense",
      in.batteryValid
          ? (in.batteryVoltage < cfg::BATTERY_WARN_V ? CheckResult::Warn
                                                     : CheckResult::Pass)
          : CheckResult::Skipped);
  add("D12", "Water tank", !in.tankValid ? CheckResult::Skipped
                            : (in.tankLow ? CheckResult::Warn
                                          : CheckResult::Pass));
  add("D13", "Fault register clear",
      in.faults == 0 ? CheckResult::Pass : CheckResult::Warn);
}

void Diagnostics::print(Stream& out) const {
  char line[72];
  snprintf(line, sizeof(line), "SELFTEST: %u item(s), %u fail, %u warn",
           static_cast<unsigned>(count_), static_cast<unsigned>(failures_),
           static_cast<unsigned>(warnings_));
  out.println(line);
  for (uint8_t i = 0; i < count_; ++i) {
    snprintf(line, sizeof(line), "  [%s] %s %s", items_[i].code,
             resultName(items_[i].result), items_[i].name);
    out.println(line);
  }
}

}  // namespace vyron
