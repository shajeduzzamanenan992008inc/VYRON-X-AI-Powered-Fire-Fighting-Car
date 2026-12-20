#include "Diagnostics.h"

#include "../config/FeatureConfig.h"

namespace vyron {

namespace {

void printCount(Stream& out, uint8_t value) {
  if (value >= 10) out.print(static_cast<char>('0' + value / 10));
  out.print(static_cast<char>('0' + value % 10));
}

void printResult(Stream& out, CheckResult result) {
  switch (result) {
    case CheckResult::Pass: out.print(F("PASS")); break;
    case CheckResult::Warn: out.print(F("WARN")); break;
    case CheckResult::Fail: out.print(F("FAIL")); break;
    default: out.print(F("SKIP")); break;
  }
}

void printName(Stream& out, uint8_t index) {
  switch (index) {
    case 0: out.print(F(" Controller boot")); break;
    case 1: out.print(F(" Pin map valid")); break;
    case 2: out.print(F(" Flame inputs configured")); break;
    case 3: out.print(F(" Gas input configured")); break;
    case 4: out.print(F(" Motor outputs at safe stop")); break;
    case 5: out.print(F(" Pump output commanded OFF")); break;
    case 6: out.print(F(" Servo attach")); break;
    case 7: out.print(F(" GSM modem responds")); break;
    case 8: out.print(F(" GSM network registration")); break;
    case 9: out.print(F(" Emergency contact configured")); break;
    case 10: out.print(F(" Battery sense")); break;
    case 11: out.print(F(" Water tank")); break;
    default: out.print(F(" Fault register clear")); break;
  }
}

}  // namespace

void Diagnostics::add(CheckResult result) {
  if (count_ >= 13) return;
  items_[count_++] = result;
  if (result == CheckResult::Fail) ++failures_;
  if (result == CheckResult::Warn) ++warnings_;
}

void Diagnostics::run(const SelfTestInputs& in, uint32_t nowMs) {
  count_ = 0;
  failures_ = 0;
  warnings_ = 0;
  ranAt_ = nowMs;

  add(CheckResult::Pass);
  add(in.pinMapValid ? CheckResult::Pass : CheckResult::Fail);
  add(in.flamePinsConfigured ? CheckResult::Pass : CheckResult::Fail);
  add(in.gasPinConfigured ? CheckResult::Pass : CheckResult::Fail);
  add(in.motorOutputsSafe ? CheckResult::Pass : CheckResult::Fail);
  add(in.pumpOutputSafe ? CheckResult::Pass : CheckResult::Fail);
  add(in.servoAttached ? CheckResult::Pass : CheckResult::Warn);
  add(in.gsmReady ? CheckResult::Pass : CheckResult::Warn);
  add(in.gsmRegistered ? CheckResult::Pass : CheckResult::Warn);
  add(in.gsmNumberValid ? CheckResult::Pass : CheckResult::Warn);
  add(in.batteryValid
          ? (in.batteryVoltage < cfg::BATTERY_WARN_V ? CheckResult::Warn
                                                     : CheckResult::Pass)
          : CheckResult::Skipped);
  add(!in.tankValid ? CheckResult::Skipped
                    : (in.tankLow ? CheckResult::Warn : CheckResult::Pass));
  add(in.faults == 0 ? CheckResult::Pass : CheckResult::Warn);
}

void Diagnostics::print(Stream& out) const {
  out.print(F("SELFTEST: "));
  printCount(out, count_);
  out.print(F(" item(s), "));
  printCount(out, failures_);
  out.print(F(" fail, "));
  printCount(out, warnings_);
  out.println(F(" warn"));
  for (uint8_t i = 0; i < count_; ++i) {
    out.print(F("  [D"));
    out.print(static_cast<char>('0' + (i + 1) / 10));
    out.print(static_cast<char>('0' + (i + 1) % 10));
    out.print(F("] "));
    printResult(out, items_[i]);
    printName(out, i);
    out.println();
  }
}

}  // namespace vyron
