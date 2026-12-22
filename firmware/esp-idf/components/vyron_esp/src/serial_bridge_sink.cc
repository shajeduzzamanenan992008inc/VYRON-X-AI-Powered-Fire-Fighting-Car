#include "vyron_esp/serial_bridge_sink.hpp"

#include <cstdlib>
#include <cstring>

#if defined(ESP_PLATFORM)
#include <driver/uart.h>
#include <esp_timer.h>

namespace vyron::esp {
namespace {

constexpr uart_port_t kBridgeUart = UART_NUM_1;
constexpr uint64_t kTelemetryFreshMs = 5000;
constexpr int kAckTimeoutMs = 1500;

uint64_t nowMs() { return static_cast<uint64_t>(esp_timer_get_time() / 1000); }

std::string upper(std::string value) {
  for (auto& ch : value) {
    if (ch >= 'a' && ch <= 'z') ch = static_cast<char>(ch - 'a' + 'A');
  }
  return value;
}

std::string wireCommand(const vyron::CommandRequest& command) {
  using vyron::CommandType;
  switch (command.type) {
    case CommandType::MotionForward: return "DRIVE FORWARD " + std::to_string(command.speed);
    case CommandType::MotionBackward: return "DRIVE BACKWARD " + std::to_string(command.speed);
    case CommandType::MotionLeft: return "DRIVE LEFT " + std::to_string(command.speed);
    case CommandType::MotionRight: return "DRIVE RIGHT " + std::to_string(command.speed);
    case CommandType::MotionStop: return "STOP";
    case CommandType::Estop: return "ESTOP";
    case CommandType::Reset: return "RESET";
    case CommandType::PumpOn: return "PUMP_ON";
    case CommandType::PumpOff: return "PUMP_OFF";
    case CommandType::NozzleSet: return "NOZZLE_SET " + std::to_string(command.angle);
    case CommandType::ModeSet: return "MODE " + upper(command.mode);
    case CommandType::Diagnostics: return "DIAGNOSTICS";
  }
  return "DIAGNOSTICS";
}

bool findTokenValue(const std::string& line, const char* key, std::string& out) {
  const std::string needle = std::string(key) + "=";
  const auto position = line.find(needle);
  if (position == std::string::npos) return false;
  const auto start = position + needle.size();
  auto end = line.find_first_of(" \r\n", start);
  if (end == std::string::npos) end = line.size();
  out = line.substr(start, end - start);
  return !out.empty();
}

}  // namespace

bool SerialBridgeSink::begin(int tx_gpio, int rx_gpio, uint32_t baud) {
  if (tx_gpio < 0 || rx_gpio < 0) return false;
  uart_config_t config = {};
  config.baud_rate = static_cast<int>(baud);
  config.data_bits = UART_DATA_8_BITS;
  config.parity = UART_PARITY_DISABLE;
  config.stop_bits = UART_STOP_BITS_1;
  config.flow_ctrl = UART_HW_FLOWCTRL_DISABLE;
  config.source_clk = UART_SCLK_DEFAULT;
  if (uart_driver_install(kBridgeUart, 4096, 0, 0, nullptr, 0) != ESP_OK) return false;
  if (uart_param_config(kBridgeUart, &config) != ESP_OK) return false;
  if (uart_set_pin(kBridgeUart, tx_gpio, rx_gpio, UART_PIN_NO_CHANGE,
                   UART_PIN_NO_CHANGE) != ESP_OK) {
    return false;
  }
  std::lock_guard<std::mutex> lock(mutex_);
  snapshot_ = vyron::TelemetrySnapshot{};
  last_telemetry_ms_ = 0;
  started_ = true;
  return true;
}

bool SerialBridgeSink::sendLine(const std::string& line) {
  if (!started_) return false;
  const std::string payload = line + "\n";
  const int written = uart_write_bytes(kBridgeUart, payload.c_str(), payload.size());
  return written == static_cast<int>(payload.size());
}

void SerialBridgeSink::parseTelemetryLine(const std::string& line, uint64_t now_ms) {
  vyron::TelemetrySnapshot next = snapshot_;
  std::string value;
  if (findTokenValue(line, "state", value)) next.state = value;
  if (findTokenValue(line, "flame", value) && value.size() >= 3) {
    for (std::size_t i = 0; i < 3; ++i) {
      next.flame[i] = value[i] == '1';
    }
  }
  if (findTokenValue(line, "gas", value)) next.gas = value == "1";
  if (findTokenValue(line, "motor", value)) next.motor = value;
  if (findTokenValue(line, "speed", value)) next.speed_pct = std::atoi(value.c_str());
  if (findTokenValue(line, "mode", value)) next.mode = value;
  if (findTokenValue(line, "servo", value)) next.servo_angle = std::atoi(value.c_str());
  if (findTokenValue(line, "dist", value)) next.distance_cm = std::atoi(value.c_str());
  if (findTokenValue(line, "distv", value)) next.distance_valid = value == "1";
  if (findTokenValue(line, "temp", value)) next.temperature_c = std::atof(value.c_str());
  if (findTokenValue(line, "pump", value)) next.pump = value == "1";
  if (findTokenValue(line, "batt", value)) {
    next.battery_v = std::atof(value.c_str());
    next.battery_valid = next.battery_v > 0.0;
  }
  if (findTokenValue(line, "faults", value)) {
    next.faults = static_cast<uint32_t>(std::strtoul(value.c_str(), nullptr, 16));
  }
  next.connected = true;
  next.estop = (next.faults & vyron::kFaultEstop) != 0 || next.state == "EMERGENCY_STOP";
  snapshot_ = next;
  last_telemetry_ms_ = now_ms;
}

void SerialBridgeSink::handleLine(const std::string& line, uint64_t now_ms) {
  if (line.rfind("T=", 0) == 0) {
    parseTelemetryLine(line, now_ms);
  }
}

bool SerialBridgeSink::waitForAck(const std::string& command_id, std::string& detail) {
  const std::string prefix = "VX_ACK " + command_id + " ";
  const uint64_t deadline = nowMs() + kAckTimeoutMs;
  std::string buffer;
  while (nowMs() < deadline) {
    char chunk[128];
    const int read = uart_read_bytes(kBridgeUart, chunk, sizeof(chunk), 20 / portTICK_PERIOD_MS);
    if (read <= 0) continue;
    buffer.append(chunk, static_cast<std::size_t>(read));
    std::size_t newline = 0;
    while ((newline = buffer.find('\n')) != std::string::npos) {
      std::string line = buffer.substr(0, newline);
      buffer.erase(0, newline + 1);
      while (!line.empty() && (line.back() == '\r' || line.back() == ' ')) line.pop_back();
      if (line.rfind(prefix, 0) == 0) {
        const std::string result = line.substr(prefix.size());
        if (result.rfind("OK", 0) == 0) {
          detail = result.size() > 3 ? result.substr(3) : "OK";
          return true;
        }
        detail = result.size() > 4 ? result.substr(4) : "ERR";
        return false;
      }
      std::lock_guard<std::mutex> lock(mutex_);
      handleLine(line, nowMs());
    }
  }
  detail = "ACK_TIMEOUT";
  return false;
}

vyron::mcp::SinkResult SerialBridgeSink::apply(const vyron::CommandRequest& command,
                                               const std::string& command_id) {
  vyron::mcp::SinkResult result;
  if (!started_) {
    result.detail = "serial bridge is not started";
    return result;
  }
  if (!sendLine("!" + command_id + " " + wireCommand(command))) {
    result.detail = "serial write failed";
    return result;
  }
  std::string detail;
  result.ok = waitForAck(command_id, detail);
  result.detail = detail;
  std::lock_guard<std::mutex> lock(mutex_);
  result.state = snapshot_.state;
  return result;
}

vyron::TelemetrySnapshot SerialBridgeSink::telemetry() const {
  std::lock_guard<std::mutex> lock(mutex_);
  vyron::TelemetrySnapshot copy = snapshot_;
  if (!started_ || last_telemetry_ms_ == 0 ||
      nowMs() - last_telemetry_ms_ > kTelemetryFreshMs) {
    copy.connected = false;
  }
  return copy;
}

void SerialBridgeSink::poll() {
  if (!started_) return;
  char chunk[256];
  while (true) {
    const int read = uart_read_bytes(kBridgeUart, chunk, sizeof(chunk), 0);
    if (read <= 0) break;
    std::lock_guard<std::mutex> lock(mutex_);
    std::string line(chunk, static_cast<std::size_t>(read));
    std::size_t newline = 0;
    while ((newline = line.find('\n')) != std::string::npos) {
      std::string item = line.substr(0, newline);
      line.erase(0, newline + 1);
      while (!item.empty() && item.back() == '\r') item.pop_back();
      handleLine(item, nowMs());
    }
  }
}

void SerialBridgeSink::end() {
  if (!started_) return;
  uart_driver_delete(kBridgeUart);
  started_ = false;
}

}  // namespace vyron::esp

#else

namespace vyron::esp {

bool SerialBridgeSink::begin(int, int, uint32_t) { return false; }
vyron::mcp::SinkResult SerialBridgeSink::apply(const vyron::CommandRequest&,
                                               const std::string&) {
  return vyron::mcp::SinkResult{false, "serial bridge requires ESP-IDF", ""};
}
vyron::TelemetrySnapshot SerialBridgeSink::telemetry() const { return {}; }
void SerialBridgeSink::poll() {}
void SerialBridgeSink::end() {}

}  // namespace vyron::esp

#endif
