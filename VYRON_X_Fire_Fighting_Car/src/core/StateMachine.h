#pragma once
#include <stdint.h>

#include "Types.h"

namespace vyron {

/*
 * Operational state machine. Every transition is validated against a static
 * table. Emergency stop and fault entry use force(), which overrides the table
 * but is still counted.
 */
class StateMachine {
 public:
  explicit StateMachine(SystemState initial = SystemState::Boot);

  SystemState state() const { return state_; }
  uint32_t enteredAt() const { return enteredAt_; }
  uint32_t transitionCount() const { return transitions_; }
  uint32_t rejectedCount() const { return rejected_; }

  bool request(SystemState next, uint32_t nowMs);
  void force(SystemState next, uint32_t nowMs);

  static bool isAllowed(SystemState from, SystemState to);
  static bool isCritical(SystemState state);

 private:
  void apply(SystemState next, uint32_t nowMs);

  SystemState state_;
  uint32_t enteredAt_ = 0;
  uint32_t transitions_ = 0;
  uint32_t rejected_ = 0;
};

}  // namespace vyron
