#pragma once
#include <stdint.h>

namespace vyron {

struct FlameConfig {
  bool activeLow = true;
  uint16_t sampleMs = 20;
  uint16_t debounceMs = 150;
  uint16_t confirmMs = 600;
  uint16_t clearMs = 2000;
  uint32_t stuckMs = 600000UL;
};

struct FlameReport {
  bool left = false;
  bool right = false;
  bool front = false;
  bool any = false;
  bool confirmed = false;       // temporal confirmation for fire logic
  bool frontConfirmed = false;
  uint8_t activeCount = 0;
  uint8_t confidence = 0;       // heuristic 0..100, not fire classification
  bool suspect = false;         // all channels stuck for a very long time
};

/*
 * Flame sensor handling: sampling, debounce, temporal confirmation and basic
 * stuck-signal suspicion. A bare flame sensor cannot detect a disconnected
 * sensor reliably; that limitation is documented, not hidden.
 */
class FlameSensors {
 public:
  void begin(uint8_t leftPin, uint8_t rightPin, uint8_t frontPin,
             const FlameConfig& config);
  void update(uint32_t nowMs);
  const FlameReport& report() const { return report_; }
  void setActiveLow(bool activeLow) { config_.activeLow = activeLow; }
  static uint8_t confidenceFor(uint8_t activeCount);

 private:
  struct Channel {
    uint8_t pin = 0xFF;
    bool candidate = false;
    bool stable = false;
    uint32_t candidateAt = 0;
    uint32_t stableSince = 0;
  };

  void sample(Channel& channel, uint32_t nowMs);

  FlameConfig config_;
  Channel left_;
  Channel right_;
  Channel front_;
  FlameReport report_;
  uint32_t lastSampleAt_ = 0;
  uint32_t anyActiveSince_ = 0;
  bool tracking_ = false;
  uint32_t clearSince_ = 0;
  uint32_t allActiveSince_ = 0;
};

}  // namespace vyron
