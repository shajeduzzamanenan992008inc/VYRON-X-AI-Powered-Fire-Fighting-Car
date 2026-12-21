#pragma once
/*
 * Embedded MCP bridge core for the VYRON-X ESP-IDF voice application.
 *
 * Protocol contract: MCP 2024-11-05 over a JSON-RPC 2.0 transport. The
 * ESP-IDF adapter (vyron_esp) decodes incoming JSON-RPC into ToolCall and
 * flattens the nested "args" object of vehicle.submit_command into
 * "args.<name>" map keys. This core owns authentication, session expiry,
 * rate limits, replay protection, argument validation and SafetyGate
 * authorization. It never bypasses vyron::authorizeCommand().
 *
 * The shared tool names and limits match platform/vyron/mcp.py and
 * firmware/esp-idf/mcp_contract.json (checked by a Python parity test).
 */
#include <cstddef>
#include <cstdint>
#include <deque>
#include <map>
#include <mutex>
#include <string>
#include <unordered_map>
#include <variant>
#include <vector>

#include "vyron/safety.hpp"

namespace vyron::mcp {

constexpr const char* kProtocolVersion = "2024-11-05";
constexpr uint32_t kSessionTtlMs = 30u * 60u * 1000u;
constexpr uint32_t kRateWindowMs = 60u * 1000u;
constexpr int kControlCallsPerWindow = 30;
constexpr int kReadCallsPerWindow = 120;
constexpr int kVoiceCallsPerWindow = 10;
constexpr std::size_t kReplayCacheLimit = 8192;
constexpr std::size_t kCommandIdMaxLength = 64;

using ArgValue = std::variant<bool, int, double, std::string>;

struct ToolCall {
  std::string request_id;
  std::string session_token;
  std::string tool_name;
  // Top-level tool arguments. Nested vehicle.submit_command "args" values use
  // the keys "args.speed", "args.angle" and "args.mode".
  std::map<std::string, ArgValue> arguments;
  bool user_authorized = false;
};

struct ToolResponse {
  bool ok = false;            // JSON-RPC level success (result vs error)
  bool is_error = false;      // MCP tool-level error flag
  std::string request_id;
  std::string content_text;
  int error_code = 0;
  std::string error_message;
};

struct SinkResult {
  bool ok = false;
  std::string detail;
  std::string state;
};

class CommandSink {
 public:
  virtual ~CommandSink() = default;
  virtual SinkResult apply(const CommandRequest& command, const std::string& command_id) = 0;
};

class TelemetrySource {
 public:
  virtual ~TelemetrySource() = default;
  virtual TelemetrySnapshot telemetry() const = 0;
};

struct ToolDescriptor {
  std::string name;
  std::string description;
  std::string input_schema_json;
};

class McpBridge {
 public:
  McpBridge(std::string device_token, CommandSink* sink, TelemetrySource* telemetry);

  ToolResponse openSession(const std::string& token, uint32_t now_ms);
  ToolResponse closeSession(const std::string& session_id, uint32_t now_ms);
  bool sessionValid(const std::string& session_id, uint32_t now_ms);

  const std::vector<ToolDescriptor>& tools() const { return tools_; }
  std::string initializeResultJson() const;
  std::string toolListJson() const;

  ToolResponse callTool(const ToolCall& call, uint32_t now_ms);

  static std::string ackJson(const std::string& command_id, bool accepted,
                             const std::string& reason, const std::string& detail,
                             const std::string& state, bool estop, uint32_t faults);

  struct Stats {
    uint64_t sessions_opened = 0;
    uint64_t calls = 0;
    uint64_t rejected = 0;
    uint64_t rate_limited = 0;
    uint64_t replayed = 0;
  };
  Stats stats() const;

 private:
  struct Session {
    std::string id;
    uint32_t last_seen_ms = 0;
    std::deque<uint32_t> control_calls;
    std::deque<uint32_t> read_calls;
  };

  bool checkRate(Session& session, bool control, uint32_t now_ms);
  ToolResponse handleSubmitCommand(Session& session, const ToolCall& call, uint32_t now_ms);
  ToolResponse handleReadTool(const ToolCall& call, const std::string& name);
  bool reserveCommandId(const std::string& command_id);

  std::string device_token_;
  CommandSink* sink_;
  TelemetrySource* telemetry_;
  mutable std::mutex mutex_;
  std::unordered_map<std::string, Session> sessions_;
  std::deque<std::string> replay_order_;
  std::unordered_map<std::string, bool> replay_set_;
  uint64_t session_counter_ = 0;
  Stats stats_;
  std::vector<ToolDescriptor> tools_;
};

}  // namespace vyron::mcp
