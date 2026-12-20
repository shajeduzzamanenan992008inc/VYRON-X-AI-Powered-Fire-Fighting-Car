#include "SuppressionController.h"

#include "../core/Text.h"

namespace vyron {

const char* suppressionPhaseName(SuppressionPhase phase) {
  static char buffer[12];
  switch (phase) {
    case SuppressionPhase::Spraying: return text::copy(PSTR("SPRAYING"), buffer, sizeof(buffer));
    case SuppressionPhase::Verifying: return text::copy(PSTR("VERIFYING"), buffer, sizeof(buffer));
    case SuppressionPhase::Cooldown: return text::copy(PSTR("COOLDOWN"), buffer, sizeof(buffer));
    case SuppressionPhase::Blocked: return text::copy(PSTR("BLOCKED"), buffer, sizeof(buffer));
    default: return text::copy(PSTR("IDLE"), buffer, sizeof(buffer));
  }
}

void SuppressionController::begin(const SuppressionConfig& config,
                                  uint32_t nowMs) {
  config_ = config;
  phase_ = SuppressionPhase::Idle;
  pumpOn_ = false;
  overrun_ = false;
  tankBlocked_ = false;
  manual_ = false;
  enteredAt_ = nowMs;
  runStartedAt_ = 0;
  totalSprayMs_ = 0;
  lastStopAt_ = 0;
}

void SuppressionController::enter(SuppressionPhase next, uint32_t nowMs) {
  phase_ = next;
  enteredAt_ = nowMs;
}

bool SuppressionController::start(uint32_t nowMs, bool tankLow, bool blocked) {
  if (tankLow) {
    tankBlocked_ = true;
    pumpOn_ = false;
    enter(SuppressionPhase::Blocked, nowMs);
    return false;
  }
  // Critical fault: pump stays off and the request is refused.
  if (blocked) {
    pumpOn_ = false;
    return false;
  }
  // Cooldown protects the pump driver after a run.
  if (lastStopAt_ != 0 && nowMs - lastStopAt_ < config_.cooldownMs) return false;

  pumpOn_ = true;
  overrun_ = false;
  tankBlocked_ = false;
  runStartedAt_ = nowMs;
  enter(SuppressionPhase::Spraying, nowMs);
  return true;
}

void SuppressionController::stop(uint32_t nowMs) {
  if (pumpOn_) {
    totalSprayMs_ += nowMs - runStartedAt_;
    pumpOn_ = false;
    lastStopAt_ = nowMs;
  }
  manual_ = false;
  if (phase_ != SuppressionPhase::Blocked) enter(SuppressionPhase::Idle, nowMs);
}

void SuppressionController::update(uint32_t nowMs, bool flameConfirmed,
                                   bool tankLow, bool blocked) {
  if (tankLow && phase_ != SuppressionPhase::Blocked) {
    tankBlocked_ = true;
    if (pumpOn_) {
      totalSprayMs_ += nowMs - runStartedAt_;
      lastStopAt_ = nowMs;
    }
    pumpOn_ = false;
    enter(SuppressionPhase::Blocked, nowMs);
  }
  if (tankLow) return;

  if (blocked) {
    if (pumpOn_) stop(nowMs);
    return;
  }

  switch (phase_) {
    case SuppressionPhase::Spraying:
      // Hard limit: a pump must never run without a bound.
      if (nowMs - runStartedAt_ >= config_.maxRunMs) {
        overrun_ = true;
        stop(nowMs);
        enter(SuppressionPhase::Cooldown, nowMs);
        break;
      }
      if (!flameConfirmed) {
        stop(nowMs);
        enter(SuppressionPhase::Verifying, nowMs);
      }
      break;

    case SuppressionPhase::Verifying:
      // Re-ignition is handled by the state machine, which requires a new
      // FIRE_CONFIRMED cycle and a fresh cooldown. The pump stays off here.
      pumpOn_ = false;
      if (!flameConfirmed && nowMs - enteredAt_ >= config_.verifyMs) {
        enter(SuppressionPhase::Idle, nowMs);
      }
      break;

    case SuppressionPhase::Cooldown:
      if (nowMs - enteredAt_ >= config_.cooldownMs) {
        enter(SuppressionPhase::Idle, nowMs);
      }
      break;

    case SuppressionPhase::Idle:
      if (manual_) {
        start(nowMs, tankLow, blocked);
      }
      break;

    case SuppressionPhase::Blocked:
    default:
      pumpOn_ = false;
      break;
  }
}

}  // namespace vyron
