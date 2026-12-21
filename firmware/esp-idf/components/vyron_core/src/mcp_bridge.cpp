#include "vyron/mcp_bridge.hpp"

#include <algorithm>
#include <cctype>
#include <sstream>

namespace vyron::mcp {
namespace {

std::string jsonEscape(const std::string& value) {
  std::string out;
  out.reserve(value.size() + 8);
  for (const char ch : value) {
    switch (ch) {
      case '"': out += "\\\""; break;
      case '\\': out += "\\\\"; break;
      case '\n': out += "\\n"; break;
      case '\r': out += "\\r"; break;
      case '\t': out += "\\t"; break;
      default:
        if (static_cast<unsigned char>(ch) < 0x20) {
          out += ' ';
        } else {
          out += ch;
        }
    }
  }
  return out;
}

std::string quote(const std::string& value) { return "\"" + jsonEscape(value) + "\""; }

bool constantTimeEquals(const std::string& a, const std::string& b) {
  if (a.size() != b.size()) return false;
  unsigned char diff = 0;
  for (std::size_t i = 0; i < a.size(); ++i) {
    diff |= static_cast<unsigned char>(a[i]) ^ static_cast<unsigned char>(b[i]);
  }
  return diff == 0;
}

bool validCommandId(const std::string& value) {
  if (value.empty() || value.size() > kCommandIdMaxLength) return false;
  for (const char ch : value) {
    const bool ok = std::isalnum(static_cast<unsigned char>(ch)) || ch == '.' || ch == '_' ||
                    ch == ':' || ch == '-';
    if (!ok) return false;
  }
  return true;
}

std::string noArgSchema() {
  return R"({"type":"object","properties":{},"additionalProperties":false})";
}

std::string submitCommandSchema() {
  std::string one_of = "[";
  bool first = true;
  for (int index = 0; index < 12; ++index) {
    const CommandType type = static_cast<CommandType>(index);
    std::string args_props;
    std::string args_required;
    if (type == CommandType::MotionForward || type == CommandType::MotionBackward ||
        type == CommandType::MotionLeft || type == CommandType::MotionRight) {
      args_props = R"("speed":{"type":"integer","minimum":0,"maximum":100})";
    } else if (type == CommandType::NozzleSet) {
      args_props = R"("angle":{"type":"integer","minimum":50,"maximum":110})";
      args_required = R"(,"required":["angle"])";
    } else if (type == CommandType::ModeSet) {
      args_props = R"("mode":{"type":"string","enum":["manual","assisted","autonomous"]})";
      args_required = R"(,"required":["mode"])";
    }
    if (!first) one_of += ",";
    first = false;
    one_of += R"({"type":"object","properties":{"command_id":{"type":"string","minLength":1,"maxLength":64},"type":{"const":)";
    one_of += quote(commandTypeName(type));
    one_of += R"(},"args":{"type":"object","properties":{)" + args_props +
              R"(},"additionalProperties":false)" + args_required + R"(}},"required":["command_id","type"],"additionalProperties":false})";
  }
  one_of += "]";
  return R"({"type":"object","oneOf":)" + one_of + "}";
}

ToolResponse errorResponse(const std::string& request_id, int code, const std::string& message) {
  ToolResponse response;
  response.ok = false;
  response.request_id = request_id;
  response.error_code = code;
  response.error_message = message;
  return response;
}

ToolResponse textResponse(const std::string& request_id, const std::string& text, bool is_error) {
  ToolResponse response;
  response.ok = true;
  response.is_error = is_error;
  response.request_id = request_id;
  response.content_text = text;
  return response;
}

ToolResponse ackResponse(const std::string& request_id, const std::string& command_id,
                         bool accepted, const std::string& reason, const std::string& detail,
                         const std::string& state, const TelemetrySnapshot& telemetry) {
  return textResponse(request_id,
                      McpBridge::ackJson(command_id, accepted, reason, detail, state,
                                         telemetry.estop, telemetry.faults),
                      !accepted);
}

}  // namespace

McpBridge::McpBridge(std::string device_token, CommandSink* sink, TelemetrySource* telemetry)
    : device_token_(std::move(device_token)), sink_(sink), telemetry_(telemetry) {
  tools_.push_back(ToolDescriptor{
      "vehicle.get_status",
      "Read the current VYRON-X telemetry and safety state.",
      noArgSchema(),
  });
  tools_.push_back(ToolDescriptor{
      "vehicle.get_health",
      "Read connection, state, critical-fault and uptime telemetry.",
      noArgSchema(),
  });
  tools_.push_back(ToolDescriptor{
      "sensors.get_all",
      "Read current sensor telemetry and the firmware validity flags.",
      noArgSchema(),
  });
  tools_.push_back(ToolDescriptor{
      "vehicle.submit_command",
      "Submit one typed vehicle command. A unique command_id is required; "
      "SafetyGate remains authoritative.",
      submitCommandSchema(),
  });
}

std::string McpBridge::initializeResultJson() const {
  return std::string(R"({"protocolVersion":")") + kProtocolVersion +
         R"(","capabilities":{"tools":{"listChanged":false}},"serverInfo":{"name":"vyron-x-esp32s3","version":"phase12"}})";
}

std::string McpBridge::toolListJson() const {
  std::string json = R"({"tools":[)";
  for (std::size_t i = 0; i < tools_.size(); ++i) {
    if (i != 0) json += ",";
    json += R"({"name":)" + quote(tools_[i].name) + R"(,"description":)" +
            quote(tools_[i].description) + R"(,"inputSchema":)" + tools_[i].input_schema_json + "}";
  }
  json += "]}";
  return json;
}

ToolResponse McpBridge::openSession(const std::string& token, uint32_t now_ms) {
  if (device_token_.empty() || !constantTimeEquals(token, device_token_)) {
    return errorResponse("", -32001, "Unauthorized session");
  }
  std::lock_guard<std::mutex> lock(mutex_);
  ++session_counter_;
  Session session;
  session.id = "vyron-" + std::to_string(now_ms) + "-" + std::to_string(session_counter_);
  session.last_seen_ms = now_ms;
  sessions_[session.id] = session;
  ++stats_.sessions_opened;
  ToolResponse response;
  response.ok = true;
  response.content_text = session.id;
  return response;
}

ToolResponse McpBridge::closeSession(const std::string& session_id, uint32_t /*now_ms*/) {
  std::lock_guard<std::mutex> lock(mutex_);
  const auto erased = sessions_.erase(session_id);
  ToolResponse response;
  response.ok = erased != 0;
  response.content_text = erased != 0 ? "session closed" : "";
  if (erased == 0) {
    response.error_code = -32001;
    response.error_message = "Unknown or expired session";
  }
  return response;
}

bool McpBridge::sessionValid(const std::string& session_id, uint32_t now_ms) {
  std::lock_guard<std::mutex> lock(mutex_);
  const auto it = sessions_.find(session_id);
  if (it == sessions_.end()) return false;
  if (now_ms < it->second.last_seen_ms ||
      now_ms - it->second.last_seen_ms > kSessionTtlMs) {
    sessions_.erase(it);
    return false;
  }
  it->second.last_seen_ms = now_ms;
  return true;
}

std::string McpBridge::ackJson(const std::string& command_id, bool accepted,
                               const std::string& reason, const std::string& detail,
                               const std::string& state, bool estop, uint32_t faults) {
  const bool critical = (faults & kCriticalFaultMask) != 0;
  std::string json = "{";
  json += "\"command_id\":" + quote(command_id);
  json += ",\"accepted\":" + std::string(accepted ? "true" : "false");
  json += ",\"reason\":" + quote(reason);
  json += ",\"detail\":" + quote(detail);
  json += ",\"source\":\"mcp\"";
  json += ",\"state\":" + quote(state);
  json += ",\"safety\":{\"estop\":" + std::string(estop ? "true" : "false");
  json += ",\"faults\":" + std::to_string(faults);
  json += ",\"fault_names\":[";
  const auto names = faultNames(faults);
  for (std::size_t i = 0; i < names.size(); ++i) {
    if (i != 0) json += ",";
    json += quote(names[i]);
  }
  json += "],\"critical\":" + std::string(critical ? "true" : "false") + "},\"device\":{}}";
  return json;
}

McpBridge::Stats McpBridge::stats() const {
  std::lock_guard<std::mutex> lock(mutex_);
  return stats_;
}

bool McpBridge::reserveCommandId(const std::string& command_id) {
  if (replay_set_.find(command_id) != replay_set_.end()) return false;
  if (replay_order_.size() >= kReplayCacheLimit) {
    const std::string oldest = replay_order_.front();
    replay_order_.pop_front();
    replay_set_.erase(oldest);
  }
  replay_order_.push_back(command_id);
  replay_set_[command_id] = true;
  return true;
}

bool McpBridge::checkRate(Session& session, bool control, uint32_t now_ms) {
  auto& window = control ? session.control_calls : session.read_calls;
  const int limit = control ? kControlCallsPerWindow : kReadCallsPerWindow;
  while (!window.empty() &&
         (now_ms < window.front() || now_ms - window.front() >= kRateWindowMs)) {
    window.pop_front();
  }
  if (static_cast<int>(window.size()) >= limit) return false;
  window.push_back(now_ms);
  return true;
}

ToolResponse McpBridge::handleReadTool(const ToolCall& call, const std::string& name) {
  const TelemetrySnapshot telemetry = telemetry_ != nullptr ? telemetry_->telemetry()
                                                            : TelemetrySnapshot{};
  std::string text;
  if (name == "vehicle.get_status") {
    text = R"({"revision":0,"server_ms":0,"telemetry":{"state":)" + quote(telemetry.state) +
           R"(,"connected":)" + std::string(telemetry.connected ? "true" : "false") +
           R"(,"fire_class":)" + quote(telemetry.fire_class) +
           R"(,"motor":"UNKNOWN","pump":)" + std::string(telemetry.pump ? "true" : "false") +
           R"(,"battery_v":)" + std::to_string(telemetry.battery_v) +
           R"(},"safety":{"gate":"active","estop":)" +
           std::string(telemetry.estop ? "true" : "false") +
           R"(,"faults":)" + std::to_string(telemetry.faults) +
           R"(,"critical":)" +
           std::string((telemetry.faults & kCriticalFaultMask) != 0 ? "true" : "false") +
           R"(},"device_link":"serial-bridge","last_event_seq":0})";
  } else if (name == "vehicle.get_health") {
    text = R"({"state":)" + quote(telemetry.state) +
           R"(,"connected":)" + std::string(telemetry.connected ? "true" : "false") +
           R"(,"critical":)" +
           std::string((telemetry.faults & kCriticalFaultMask) != 0 ? "true" : "false") +
           R"(,"fault_names":[)";
    const auto names = faultNames(telemetry.faults);
    for (std::size_t i = 0; i < names.size(); ++i) {
      if (i != 0) text += ",";
      text += quote(names[i]);
    }
    text += R"(],"uptime_ms":0})";
  } else {
    text = R"({"flame":[false,false,false],"gas":false,"fire_class":)" + quote(telemetry.fire_class) +
           R"(,"battery_v":)" + std::to_string(telemetry.battery_v) +
           R"(,"battery_valid":)" + std::string(telemetry.battery_valid ? "true" : "false") +
           R"(,"tank_valid":)" + std::string(telemetry.tank_valid ? "true" : "false") +
           R"(,"tank_low":)" + std::string(telemetry.tank_low ? "true" : "false") +
           R"(,"distance_cm":0,"distance_valid":false,"temperature_c":)" +
           std::to_string(telemetry.temperature_c) +
           R"(,"connected":)" + std::string(telemetry.connected ? "true" : "false") +
           R"(,"simulated":false})";
  }
  return textResponse(call.request_id, text, false);
}

ToolResponse McpBridge::handleSubmitCommand(Session& session, const ToolCall& call,
                                            uint32_t now_ms) {
  const TelemetrySnapshot telemetry = telemetry_ != nullptr ? telemetry_->telemetry()
                                                            : TelemetrySnapshot{};
  const auto id_it = call.arguments.find("command_id");
  const auto type_it = call.arguments.find("type");
  if (id_it == call.arguments.end() || !std::holds_alternative<std::string>(id_it->second)) {
    return errorResponse(call.request_id, -32602, "command_id must be a string");
  }
  if (!validCommandId(std::get<std::string>(id_it->second))) {
    return errorResponse(call.request_id, -32602, "command_id has invalid characters or length");
  }
  const std::string command_id = std::get<std::string>(id_it->second);
  if (type_it == call.arguments.end() || !std::holds_alternative<std::string>(type_it->second)) {
    return errorResponse(call.request_id, -32602, "type must be a string");
  }
  CommandRequest command;
  if (!parseCommandType(std::get<std::string>(type_it->second), command.type)) {
    return errorResponse(call.request_id, -32602, "Unknown command type");
  }

  for (const auto& entry : call.arguments) {
    const std::string& key = entry.first;
    if (key == "command_id" || key == "type") continue;
    bool allowed = false;
    if (key == "args.speed") {
      allowed = command.type == CommandType::MotionForward ||
                command.type == CommandType::MotionBackward ||
                command.type == CommandType::MotionLeft ||
                command.type == CommandType::MotionRight;
    } else if (key == "args.angle") {
      allowed = command.type == CommandType::NozzleSet;
    } else if (key == "args.mode") {
      allowed = command.type == CommandType::ModeSet;
    }
    if (!allowed) {
      return errorResponse(call.request_id, -32602, "Unexpected tool argument: " + key);
    }
  }

  command.speed = kSpeedDefault;
  command.angle = 0;
  if (const auto it = call.arguments.find("args.speed"); it != call.arguments.end()) {
    if (!std::holds_alternative<int>(it->second)) {
      return errorResponse(call.request_id, -32602, "speed must be an integer");
    }
    command.speed = std::get<int>(it->second);
    if (command.speed < kSpeedMin || command.speed > kSpeedMax) {
      return ackResponse(call.request_id, command_id, false, "OUT_OF_RANGE",
                         "speed is outside 0..100", "REJECTED", telemetry);
    }
  }
  if (command.type == CommandType::NozzleSet) {
    const auto it = call.arguments.find("args.angle");
    if (it == call.arguments.end() || !std::holds_alternative<int>(it->second)) {
      return errorResponse(call.request_id, -32602, "angle must be an integer");
    }
    command.angle = std::get<int>(it->second);
    if (command.angle < kNozzleMinAngle || command.angle > kNozzleMaxAngle) {
      return ackResponse(call.request_id, command_id, false, "OUT_OF_RANGE",
                         "angle is outside 50..110", "REJECTED", telemetry);
    }
  }
  if (command.type == CommandType::ModeSet) {
    const auto it = call.arguments.find("args.mode");
    if (it == call.arguments.end() || !std::holds_alternative<std::string>(it->second)) {
      return errorResponse(call.request_id, -32602, "mode must be a string");
    }
    command.mode = std::get<std::string>(it->second);
    if (command.mode != "manual" && command.mode != "assisted" &&
        command.mode != "autonomous") {
      return ackResponse(call.request_id, command_id, false, "OUT_OF_RANGE",
                         "mode is not one of manual, assisted, autonomous", "REJECTED",
                         telemetry);
    }
  }

  if (!reserveCommandId(command_id)) {
    ++stats_.replayed;
    ++stats_.rejected;
    return ackResponse(call.request_id, command_id, false, "REPLAYED_COMMAND",
                       "command_id was already used or replay storage is full", "REJECTED",
                       telemetry);
  }
  if (!checkRate(session, true, now_ms)) {
    ++stats_.rate_limited;
    ++stats_.rejected;
    return ackResponse(call.request_id, command_id, false, "RATE_LIMITED",
                       "control request rate limit exceeded", "REJECTED", telemetry);
  }

  const Decision decision = authorizeCommand(command, telemetry);
  if (!decision.accepted) {
    ++stats_.rejected;
    return ackResponse(call.request_id, command_id, false, decision.reason, decision.detail,
                       "REJECTED", telemetry);
  }

  SinkResult result;
  if (sink_ != nullptr) {
    result = sink_->apply(command, command_id);
  } else {
    result.ok = false;
    result.detail = "command sink is not attached";
    result.state = telemetry.state;
  }
  if (!result.ok) {
    ++stats_.rejected;
    return ackResponse(call.request_id, command_id, false, "DEVICE_ERROR", result.detail,
                       result.state.empty() ? telemetry.state : result.state, telemetry);
  }
  return ackResponse(call.request_id, command_id, true, "", result.detail,
                     result.state.empty() ? telemetry.state : result.state, telemetry);
}

ToolResponse McpBridge::callTool(const ToolCall& call, uint32_t now_ms) {
  std::lock_guard<std::mutex> lock(mutex_);
  ++stats_.calls;
  auto session_it = sessions_.find(call.session_token);
  if (session_it == sessions_.end()) {
    return errorResponse(call.request_id, -32001, "Unauthorized session");
  }
  Session& session = session_it->second;
  if (now_ms < session.last_seen_ms || now_ms - session.last_seen_ms > kSessionTtlMs) {
    sessions_.erase(session_it);
    return errorResponse(call.request_id, -32001, "Session expired");
  }
  session.last_seen_ms = now_ms;

  const bool known = std::any_of(tools_.begin(), tools_.end(), [&](const ToolDescriptor& tool) {
    return tool.name == call.tool_name;
  });
  if (!known) {
    return errorResponse(call.request_id, -32602, "Unknown tool: " + call.tool_name);
  }
  if (call.tool_name == "vehicle.submit_command") {
    return handleSubmitCommand(session, call, now_ms);
  }
  for (const auto& entry : call.arguments) {
    (void)entry;
    return errorResponse(call.request_id, -32602, "This tool takes no arguments");
  }
  if (!checkRate(session, false, now_ms)) {
    ++stats_.rate_limited;
    return errorResponse(call.request_id, -32000, "read request rate limit exceeded");
  }
  return handleReadTool(call, call.tool_name);
}

}  // namespace vyron::mcp
