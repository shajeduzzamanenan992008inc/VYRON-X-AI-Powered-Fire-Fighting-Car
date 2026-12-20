#pragma once
#include <stdint.h>

namespace vyron {

enum class SuppressionPhase : uint8_t {
  Idle = 0,
  Spraying,
  Verifying,
  Cooldown,
  Blocked  // low tank or fault; pump is never requested
};

struct SuppressionConfig {
  uint32_t maxRunMs = 8000;
  uint32_t cooldownMs = 2000;
  uint32_t verifyMs = 1500;
};

const char* suppressionPhaseName(SuppressionPhase phase);

/*
 * Pump suppression controller. Owns every pump decision, but never drives the
 * relay itself. The main loop applies pumpOn() to the output. The pump is OFF
 * in every phase except Spraying.
 */
class SuppressionController {
 public:
  void begin(const SuppressionConfig& config, uint32_t nowMs);

  bool start(uint32_t nowMs, bool tankLow, bool blocked);
  void stop(uint32_t nowMs);

  // Call every loop. flameConfirmed is the debounced fire input.
  void update(uint32_t nowMs, bool flameConfirmed, bool tankLow, bool blocked);

  bool pumpOn() const { return pumpOn_; }
  SuppressionPhase phase() const { return phase_; }
  bool overrun() const { return overrun_; }
  bool tankBlocked() const { return tankBlocked_; }
  uint32_t runStartedAt() const { return runStartedAt_; }
  uint32_t totalSprayMs() const { return totalSprayMs_; }
  bool manualOverride() const { return manual_; }
  void setManual(bool manual) { manual_ = manual; }

 private:
  void enter(SuppressionPhase next, uint32_t nowMs);

  SuppressionConfig config_;
  SuppressionPhase phase_ = SuppressionPhase::Idle;
  bool pumpOn_ = false;
  bool overrun_ = false;
  bool tankBlocked_ = false;
  bool manual_ = false;
  uint32_t enteredAt_ = 0;
  uint32_t runStartedAt_ = 0;
  uint32_t totalSprayMs_ = 0;
  uint32_t lastStopAt_ = 0;
};

}  // namespace vyron
