#pragma once
#include <cstdint>
#include <mutex>
#include <string>

#include "vyron/mcp_bridge.hpp"

namespace vyron::esp {

// UART bridge to the VYRON-X Arduino firmware.
//
// The firmware serial bridge accepts:
//   !<id> DRIVE FORWARD|BACKWARD|LEFT|RIGHT [speed]
//   !<id> SPEED_SET <10..100> | NOZZLE_SET <50..110>
//   !<id> STOP | ESTOP | RESET | PUMP_ON | PUMP_OFF | DIAGNOSTICS
//   !<id> MODE MANUAL|ASSISTED|AUTONOMOUS
// and answers:  VX_ACK <id> OK|ERR <detail>
//
// The Arduino firmware remains the final safety authority. Telemetry lines
// ("T=...") update the snapshot used by the embedded SafetyGate. When the
// telemetry is stale, connected=false makes the gate refuse actuation.
class SerialBridgeSink : public vyron::mcp::CommandSink, public vyron::mcp::TelemetrySource {
 public:
  bool begin(int tx_gpio, int rx_gpio, uint32_t baud = 115200);
  vyron::mcp::SinkResult apply(const vyron::CommandRequest& command,
                               const std::string& command_id) override;
  vyron::TelemetrySnapshot telemetry() const override;
  void poll();
  void end();

 private:
  bool sendLine(const std::string& line);
  bool waitForAck(const std::string& command_id, std::string& detail);
  void handleLine(const std::string& line, uint64_t now_ms);
  void parseTelemetryLine(const std::string& line, uint64_t now_ms);

  mutable std::mutex mutex_;
  vyron::TelemetrySnapshot snapshot_;
  uint64_t last_telemetry_ms_ = 0;
  bool started_ = false;
};

}  // namespace vyron::esp
