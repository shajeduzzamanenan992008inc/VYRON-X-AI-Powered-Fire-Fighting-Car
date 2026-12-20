#include "Telemetry.h"

namespace vyron {

void Telemetry::begin(Stream* out, uint32_t intervalMs) {
  out_ = out;
  intervalMs_ = intervalMs;
  lastPrintAt_ = 0;
}

void Telemetry::printSnapshot(const SystemSnapshot& s) {
  if (out_ == nullptr) return;
  char line[192];
  snprintf(line, sizeof(line),
           "T=%lu state=%s flame=%d%d%d conf=%u gas=%d motor=%s speed=%u "
           "mode=%s pump=%d servo=%u faults=0x%lx batt=%.2f dist=%u distv=%d",
           static_cast<unsigned long>(s.uptimeMs), stateName(s.state),
           s.flameLeft ? 1 : 0, s.flameRight ? 1 : 0, s.flameFront ? 1 : 0,
           s.flameConfidence, s.gasActive ? 1 : 0,
           motorCommandName(s.motor), s.speedPct,
           driveModeName(s.driveMode), s.pumpOn ? 1 : 0, s.servoAngle,
           static_cast<unsigned long>(s.faults),
           static_cast<double>(s.batteryVoltage), s.distanceCm,
           s.distanceValid ? 1 : 0);
  out_->println(line);
}

void Telemetry::printEvents(const EventLog& events, uint8_t limit) {
  if (out_ == nullptr) return;
  const uint8_t total = static_cast<uint8_t>(events.size());
  const uint8_t start = total > limit ? static_cast<uint8_t>(total - limit) : 0;
  char line[80];
  for (uint8_t i = start; i < total; ++i) {
    const Event& e = events.atOldest(i);
    snprintf(line, sizeof(line), "EVT %lu %s %d",
             static_cast<unsigned long>(e.tsMs), eventName(e.code), e.value);
    out_->println(line);
  }
}

void Telemetry::update(uint32_t nowMs, const SystemSnapshot& snapshot,
                       EventLog& events) {
  if (out_ == nullptr) return;
  if (nowMs - lastPrintAt_ < intervalMs_) return;
  lastPrintAt_ = nowMs;
  printSnapshot(snapshot);
  (void)events;
}

}  // namespace vyron
