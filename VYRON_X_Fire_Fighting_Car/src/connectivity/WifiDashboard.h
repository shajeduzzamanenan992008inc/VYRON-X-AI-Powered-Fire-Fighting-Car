#pragma once
#include "../config/BoardConfig.h"

// No HTTP server is compiled on boards without the dashboard feature.
#if VYRON_HAS_DASHBOARD

#include <stdint.h>

#include "../core/Types.h"

namespace vyron {

enum class ControlAction : uint8_t {
  None = 0,
  Forward,
  Backward,
  TurnLeft,
  TurnRight,
  Stop,
  EmergencyStop,
  PumpTest,
  Calibrate,
  Diagnostics
};

struct ControlCommand {
  ControlAction action = ControlAction::None;
  uint16_t arg = 0;
};

/*
 * Optional local Wi-Fi dashboard. Monitoring plus supervised commands, never a
 * replacement for the physical safety chain. Every command needs the token,
 * and commands are refused during a latched emergency stop or critical fault.
 * On boards without Wi-Fi every method is a safe no-op.
 */
class WifiDashboard {
 public:
  bool begin(const char* ssid, const char* password, const char* token,
             uint16_t port);
  bool configure(const char* ssid, const char* password, const char* token);
  void update();
  void publish(const SystemSnapshot& snapshot) { snapshot_ = snapshot; }
  bool popCommand(ControlCommand& command);

  bool enabled() const { return enabled_; }
  bool online() const { return online_; }
  const char* lastReason() const { return lastReason_; }
  static ControlAction actionFromName(const char* name);

 private:
  void enqueue(ControlAction action, uint16_t arg);

  bool enabled_ = false;
  bool online_ = false;
  const char* lastReason_ = "DISABLED";
  char ssid_[33] = {};
  char password_[65] = {};
  char token_[65] = {};
  SystemSnapshot snapshot_;
  ControlCommand queue_[4];
  uint8_t queueHead_ = 0;
  uint8_t queueCount_ = 0;
};

}  // namespace vyron

#endif  // VYRON_HAS_DASHBOARD
