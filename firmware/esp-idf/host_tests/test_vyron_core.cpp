// Host-side checks for the hardware-independent ESP-IDF voice/MCP core.
// Build and run with host_tests/run_tests.sh (g++). This does not test ESP-IDF
// drivers or physical audio hardware.

#include <cmath>
#include <iostream>
#include <string>
#include <vector>

#include "vyron/audio.hpp"
#include "vyron/mcp_bridge.hpp"
#include "vyron/safety.hpp"

using namespace vyron;
using namespace vyron::audio;
using namespace vyron::mcp;

static int g_checks = 0;
static int g_failures = 0;

#define CHECK(condition)                                                          \
  do {                                                                            \
    ++g_checks;                                                                   \
    if (!(condition)) {                                                           \
      ++g_failures;                                                               \
      std::cerr << __FILE__ << ":" << __LINE__ << " failed: " #condition << "\n"; \
    }                                                                             \
  } while (0)

namespace {

class FakeSink : public CommandSink {
 public:
  SinkResult apply(const CommandRequest& command, const std::string& command_id) override {
    commands.push_back(command);
    command_ids.push_back(command_id);
    if (fail) return SinkResult{false, "firmware rejected", "FAULT"};
    return SinkResult{true, "accepted by fake sink", "NAVIGATION"};
  }
  std::vector<CommandRequest> commands;
  std::vector<std::string> command_ids;
  bool fail = false;
};

class FakeTelemetry : public TelemetrySource {
 public:
  TelemetrySnapshot telemetry() const override { return snapshot; }
  TelemetrySnapshot snapshot;
};

TelemetrySnapshot safeTelemetry() {
  TelemetrySnapshot snapshot;
  snapshot.state = "IDLE";
  snapshot.connected = true;
  snapshot.fire_class = "A";
  snapshot.tank_valid = true;
  snapshot.battery_valid = true;
  snapshot.battery_v = 12.2;
  snapshot.temperature_c = 31.0;
  return snapshot;
}

CommandRequest command(CommandType type) {
  CommandRequest request;
  request.type = type;
  return request;
}

void testAudioFormatAndProfile() {
  AudioFormat valid;
  valid.sample_rate_hz = 16000;
  valid.channels = 1;
  valid.frame_ms = 30;
  CHECK(valid.valid());
  CHECK(valid.frameSamples() == 480);

  AudioFormat bad_rate;
  bad_rate.sample_rate_hz = 44100;
  CHECK(!bad_rate.valid());
  CHECK(bad_rate.frameSamples() == 0);

  AudioFormat bad_channels;
  bad_channels.channels = 3;
  CHECK(!bad_channels.valid());

  AudioFormat bad_frame;
  bad_frame.frame_ms = 5;
  CHECK(!bad_frame.valid());

  AudioFormat stereo;
  stereo.channels = 2;
  CHECK(stereo.valid());
  CHECK(stereo.frameSamples() == 960);

  BoardAudioProfile profile;
  CHECK(!profile.configured());
  CHECK(profile.validationError().find("microphone") != std::string::npos);

  profile.board_name = "test-board";
  profile.mic_i2s_port = 0;
  profile.mic_bclk_pin = 1;
  profile.mic_ws_pin = 2;
  profile.mic_sdin_pin = 3;
  profile.spk_i2s_port = 1;
  profile.spk_bclk_pin = 4;
  profile.spk_ws_pin = 5;
  profile.spk_dout_pin = 6;
  profile.codec_name = "test-codec";
  CHECK(profile.configured());
  CHECK(profile.validationError().empty());

  profile.dma_buffer_count = 0;
  CHECK(!profile.configured());
}

void testRingBufferAndChunker() {
  PcmRingBuffer ring(8);
  CHECK(ring.capacity() == 8);
  const int16_t input[] = {1, 2, 3, 4, 5};
  CHECK(ring.push(input, 5));
  CHECK(ring.size() == 5);
  int16_t out[4] = {0, 0, 0, 0};
  CHECK(ring.pop(out, 3) == 3);
  CHECK(out[0] == 1 && out[1] == 2 && out[2] == 3);
  CHECK(ring.size() == 2);

  const int16_t overflow[] = {1, 2, 3, 4, 5, 6, 7};
  CHECK(!ring.push(overflow, 7));
  CHECK(ring.overflows() == 1);
  CHECK(ring.pop(out, 4) == 2);
  CHECK(out[0] == 4 && out[1] == 5);
  ring.clear();
  CHECK(ring.size() == 0);
  CHECK(ring.pop(out, 4) == 0);

  const int16_t stereo[] = {100, 300, -100, -300};
  const auto mono = downmixToMono(stereo, 4, 2);
  CHECK(mono.size() == 2);
  CHECK(mono[0] == 200 && mono[1] == -200);
  CHECK(downmixToMono(stereo, 4, 1).size() == 4);
  CHECK(downmixToMono(stereo, 4, 3).empty());

  FrameChunker chunker(4);
  const int16_t samples[] = {0, 1, 2, 3, 4, 5, 6, 7, 8, 9};
  auto frames = chunker.push(samples, 10);
  CHECK(frames.size() == 2);
  CHECK(frames[0].size() == 4 && frames[0][0] == 0 && frames[0][3] == 3);
  CHECK(frames[1][0] == 4 && frames[1][3] == 7);
  CHECK(chunker.buffered() == 2);
  const int16_t tail[] = {10, 11};
  auto tail_frames = chunker.push(tail, 2);
  CHECK(tail_frames.size() == 1);
  CHECK(tail_frames[0][0] == 8 && tail_frames[0][3] == 11);
  CHECK(chunker.buffered() == 0);
}

void testVadSessionAndReconnect() {
  EnergyVad vad(900, 2, 4);
  CHECK(!vad.speaking());
  std::vector<int16_t> quiet(160, 0);
  std::vector<int16_t> loud(160, 1500);
  CHECK(!vad.update(quiet.data(), quiet.size()));
  CHECK(!vad.update(loud.data(), loud.size()));
  CHECK(vad.update(loud.data(), loud.size()));
  CHECK(vad.speaking());
  CHECK(vad.lastRms() >= 900.0);
  // Hangover keeps speech active for three quiet frames.
  for (int i = 0; i < 3; ++i) {
    CHECK(vad.update(quiet.data(), quiet.size()));
  }
  CHECK(!vad.update(quiet.data(), quiet.size()));
  CHECK(!vad.speaking());
  vad.reset();
  CHECK(!vad.speaking());

  VoiceSession session;
  CHECK(session.state() == SessionState::Idle);
  CHECK(!session.stopCaptureAndProcess());
  CHECK(!session.startPlayback());
  CHECK(session.startCapture());
  CHECK(!session.startCapture());
  CHECK(session.stopCaptureAndProcess());
  CHECK(session.startPlayback());
  CHECK(session.complete());
  CHECK(session.state() == SessionState::Idle);
  CHECK(session.startCapture());
  session.cancel();
  CHECK(session.state() == SessionState::Cancelled);
  CHECK(session.startCapture());
  session.networkLost();
  CHECK(session.state() == SessionState::Failed);
  CHECK(session.error() == "network_unavailable");
  CHECK(session.reset());
  CHECK(session.startCapture());
  session.deviceFailed("i2s read failed");
  CHECK(session.state() == SessionState::Failed);
  CHECK(session.error() == "i2s read failed");

  ReconnectPolicy policy(1000, 8000);
  CHECK(policy.nextDelayMs() == 1000);
  CHECK(policy.nextDelayMs() == 2000);
  CHECK(policy.nextDelayMs() == 4000);
  CHECK(policy.nextDelayMs() == 8000);
  CHECK(policy.nextDelayMs() == 8000);
  policy.reset();
  CHECK(policy.nextDelayMs() == 1000);
}

void testSafetyMirror() {
  const TelemetrySnapshot safe = safeTelemetry();

  TelemetrySnapshot latched = safe;
  latched.state = "EMERGENCY_STOP";
  latched.estop = true;
  latched.faults = kFaultEstop;
  CHECK(authorizeCommand(command(CommandType::Estop), latched).accepted);
  CHECK(authorizeCommand(command(CommandType::MotionStop), latched).accepted);
  CHECK(authorizeCommand(command(CommandType::PumpOff), latched).accepted);
  auto decision = authorizeCommand(command(CommandType::MotionForward), latched);
  CHECK(!decision.accepted && decision.reason == "ESTOP_ACTIVE");

  TelemetrySnapshot pressed = latched;
  pressed.estop_input = true;
  decision = authorizeCommand(command(CommandType::Reset), pressed);
  CHECK(!decision.accepted && decision.reason == "ESTOP_ACTIVE");
  TelemetrySnapshot released = latched;
  released.estop_input = false;
  CHECK(authorizeCommand(command(CommandType::Reset), released).accepted);
  TelemetrySnapshot offline_reset = safe;
  offline_reset.connected = false;
  CHECK(!authorizeCommand(command(CommandType::Reset), offline_reset).accepted);

  TelemetrySnapshot faulted = safe;
  faulted.faults = kFaultMotor;
  decision = authorizeCommand(command(CommandType::MotionForward), faulted);
  CHECK(!decision.accepted && decision.reason == "SAFETY_INTERLOCK");
  CHECK(decision.detail.find("MOTOR") != std::string::npos);
  TelemetrySnapshot tank_warn = safe;
  tank_warn.faults = kFaultTankLow;
  CHECK(authorizeCommand(command(CommandType::MotionForward), tank_warn).accepted);

  TelemetrySnapshot offline = safe;
  offline.connected = false;
  CHECK(!authorizeCommand(command(CommandType::MotionForward), offline).accepted);
  CHECK(!authorizeCommand(command(CommandType::PumpOn), offline).accepted);
  CHECK(authorizeCommand(command(CommandType::MotionStop), offline).accepted);
  CHECK(authorizeCommand(command(CommandType::Estop), offline).accepted);

  CHECK(authorizeCommand(command(CommandType::PumpOn), safe).accepted);
  for (const char* fire_class : {"UNKNOWN", "B", "C", "D", "K"}) {
    TelemetrySnapshot other = safe;
    other.fire_class = fire_class;
    decision = authorizeCommand(command(CommandType::PumpOn), other);
    CHECK(!decision.accepted && decision.reason == "PUMP_BLOCKED");
  }
  TelemetrySnapshot low_tank = safe;
  low_tank.tank_low = true;
  CHECK(!authorizeCommand(command(CommandType::PumpOn), low_tank).accepted);
  TelemetrySnapshot low_battery = safe;
  low_battery.battery_v = 10.0;
  CHECK(!authorizeCommand(command(CommandType::PumpOn), low_battery).accepted);
  TelemetrySnapshot hot = safe;
  hot.temperature_c = 75.0;
  CHECK(!authorizeCommand(command(CommandType::PumpOn), hot).accepted);
  TelemetrySnapshot pumping = safe;
  pumping.pump = true;
  CHECK(!authorizeCommand(command(CommandType::PumpOn), pumping).accepted);

  CommandRequest auto_mode = command(CommandType::ModeSet);
  auto_mode.mode = "autonomous";
  decision = authorizeCommand(auto_mode, safe);
  CHECK(!decision.accepted && decision.reason == "NOT_IMPLEMENTED");
  CommandRequest assisted = command(CommandType::ModeSet);
  assisted.mode = "assisted";
  CHECK(authorizeCommand(assisted, safe).accepted);

  CommandRequest nozzle = command(CommandType::NozzleSet);
  nozzle.angle = 40;
  CHECK(!authorizeCommand(nozzle, safe).accepted);
  nozzle.angle = 90;
  CHECK(authorizeCommand(nozzle, safe).accepted);
  CommandRequest fast = command(CommandType::MotionForward);
  fast.speed = 101;
  CHECK(!authorizeCommand(fast, safe).accepted);

  CommandType parsed = CommandType::Diagnostics;
  CHECK(parseCommandType("pump.on", parsed) && parsed == CommandType::PumpOn);
  CHECK(parseCommandType("mode.set", parsed) && parsed == CommandType::ModeSet);
  CHECK(!parseCommandType("reactor.start", parsed));
  CHECK(std::string(commandTypeName(CommandType::Diagnostics)) == "system.diagnostics");
}

void testMcpBridge() {
  FakeSink sink;
  FakeTelemetry telemetry;
  telemetry.snapshot = safeTelemetry();
  McpBridge bridge("device-secret", &sink, &telemetry);

  auto unauthorized = bridge.openSession("wrong", 1000);
  CHECK(!unauthorized.ok && unauthorized.error_code == -32001);
  auto opened = bridge.openSession("device-secret", 1000);
  CHECK(opened.ok);
  CHECK(opened.content_text.rfind("vyron-", 0) == 0);
  const std::string session = opened.content_text;

  CHECK(bridge.sessionValid(session, 1000));
  CHECK(!bridge.sessionValid(session, 500));
  const auto expiring = bridge.openSession("device-secret", 3000);
  CHECK(expiring.ok);
  CHECK(!bridge.sessionValid(expiring.content_text, 3000 + kSessionTtlMs + 1));
  const auto sliding = bridge.openSession("device-secret", 4000);
  CHECK(sliding.ok);
  CHECK(bridge.sessionValid(sliding.content_text, 4000 + kSessionTtlMs));
  CHECK(bridge.sessionValid(sliding.content_text, 4000 + kSessionTtlMs + 10));

  // Re-open a session for tool tests.
  opened = bridge.openSession("device-secret", 2000);
  CHECK(opened.ok);
  const std::string sid = opened.content_text;

  CHECK(bridge.tools().size() == 4);
  const std::string tool_list = bridge.toolListJson();
  CHECK(tool_list.find("vehicle.get_status") != std::string::npos);
  CHECK(tool_list.find("vehicle.get_health") != std::string::npos);
  CHECK(tool_list.find("sensors.get_all") != std::string::npos);
  CHECK(tool_list.find("vehicle.submit_command") != std::string::npos);
  CHECK(tool_list.find("motion.forward") != std::string::npos);
  CHECK(tool_list.find("\"minimum\":50") != std::string::npos);
  CHECK(bridge.initializeResultJson().find(kProtocolVersion) != std::string::npos);

  ToolCall call;
  call.request_id = "1";
  call.session_token = "missing";
  call.tool_name = "vehicle.get_status";
  CHECK(bridge.callTool(call, 2000).error_code == -32001);

  call.session_token = sid;
  auto read = bridge.callTool(call, 2000);
  CHECK(read.ok && !read.is_error);
  CHECK(read.content_text.find("\"state\":\"IDLE\"") != std::string::npos);
  call.arguments["unexpected"] = std::string("x");
  CHECK(!bridge.callTool(call, 2000).ok);
  call.arguments.clear();

  call.tool_name = "no.such.tool";
  CHECK(bridge.callTool(call, 2000).error_code == -32602);

  auto make_call = [&](const std::string& id, const std::string& type) {
    ToolCall submit;
    submit.request_id = "2";
    submit.session_token = sid;
    submit.tool_name = "vehicle.submit_command";
    submit.arguments["command_id"] = id;
    submit.arguments["type"] = type;
    return submit;
  };

  // Pump on with unknown fire class must be blocked before the sink.
  telemetry.snapshot.fire_class = "UNKNOWN";
  auto submit = make_call("cmd-pump-0", "pump.on");
  auto response = bridge.callTool(submit, 2000);
  CHECK(response.ok && response.is_error);
  CHECK(response.content_text.find("PUMP_BLOCKED") != std::string::npos);
  CHECK(sink.commands.empty());

  // Confirmed class A allows the pump command once.
  telemetry.snapshot.fire_class = "A";
  submit = make_call("cmd-pump-1", "pump.on");
  response = bridge.callTool(submit, 2000);
  CHECK(response.ok && !response.is_error);
  CHECK(response.content_text.find("\"accepted\":true") != std::string::npos);
  CHECK(sink.commands.size() == 1 && sink.command_ids[0] == "cmd-pump-1");

  // Replaying the same command_id is refused.
  response = bridge.callTool(submit, 2000);
  CHECK(response.ok && response.is_error);
  CHECK(response.content_text.find("REPLAYED_COMMAND") != std::string::npos);
  CHECK(sink.commands.size() == 1);

  // Argument and range validation.
  submit = make_call("bad id", "motion.stop");
  CHECK(!bridge.callTool(submit, 2000).ok);
  submit = make_call("cmd-unknown", "reactor.start");
  CHECK(!bridge.callTool(submit, 2000).ok);
  submit = make_call("cmd-speed", "motion.forward");
  submit.arguments["args.speed"] = 150;
  response = bridge.callTool(submit, 2000);
  CHECK(response.ok && response.is_error);
  CHECK(response.content_text.find("OUT_OF_RANGE") != std::string::npos);
  submit = make_call("cmd-speed2", "motion.forward");
  submit.arguments["args.speed"] = std::string("fast");
  CHECK(!bridge.callTool(submit, 2000).ok);
  submit = make_call("cmd-nozzle", "nozzle.set");
  CHECK(!bridge.callTool(submit, 2000).ok);
  submit = make_call("cmd-extra", "motion.stop");
  submit.arguments["args.speed"] = 50;
  CHECK(!bridge.callTool(submit, 2000).ok);

  // Autonomous mode is refused by the embedded SafetyGate too.
  submit = make_call("cmd-auto", "mode.set");
  submit.arguments["args.mode"] = std::string("autonomous");
  response = bridge.callTool(submit, 2000);
  CHECK(response.ok && response.is_error);
  CHECK(response.content_text.find("NOT_IMPLEMENTED") != std::string::npos);
  CHECK(sink.commands.size() == 1);

  // E-stop latched: motion blocked, stop accepted and forwarded.
  telemetry.snapshot.estop = true;
  telemetry.snapshot.state = "EMERGENCY_STOP";
  telemetry.snapshot.faults = kFaultEstop;
  submit = make_call("cmd-move-estop", "motion.forward");
  response = bridge.callTool(submit, 2000);
  CHECK(response.ok && response.is_error);
  CHECK(response.content_text.find("ESTOP_ACTIVE") != std::string::npos);
  submit = make_call("cmd-stop-estop", "motion.stop");
  response = bridge.callTool(submit, 2000);
  CHECK(response.ok && !response.is_error);
  CHECK(sink.commands.size() == 2);

  // Sink failure maps to DEVICE_ERROR without claiming success.
  telemetry.snapshot = safeTelemetry();
  sink.fail = true;
  submit = make_call("cmd-fail", "nozzle.set");
  submit.arguments["args.angle"] = 75;
  response = bridge.callTool(submit, 2000);
  CHECK(response.ok && response.is_error);
  CHECK(response.content_text.find("DEVICE_ERROR") != std::string::npos);
  sink.fail = false;

  // Session close invalidates further calls.
  CHECK(bridge.closeSession(sid, 2000).ok);
  submit = make_call("cmd-after-close", "motion.stop");
  CHECK(bridge.callTool(submit, 2000).error_code == -32001);
}

void testMcpRateLimits() {
  FakeSink sink;
  FakeTelemetry telemetry;
  telemetry.snapshot = safeTelemetry();
  McpBridge bridge("token", &sink, &telemetry);
  const auto opened = bridge.openSession("token", 0);
  CHECK(opened.ok);
  const std::string sid = opened.content_text;

  ToolCall read;
  read.request_id = "r";
  read.session_token = sid;
  read.tool_name = "sensors.get_all";
  for (int i = 0; i < kReadCallsPerWindow; ++i) {
    CHECK(bridge.callTool(read, 1000).ok);
  }
  CHECK(!bridge.callTool(read, 1000).ok);
  // A new window allows reads again.
  const uint32_t control_now = 1000 + kRateWindowMs;
  CHECK(bridge.callTool(read, control_now).ok);

  for (int i = 0; i < kControlCallsPerWindow; ++i) {
    ToolCall submit;
    submit.request_id = "c";
    submit.session_token = sid;
    submit.tool_name = "vehicle.submit_command";
    submit.arguments["command_id"] = "rate-" + std::to_string(i);
    submit.arguments["type"] = std::string("nozzle.set");
    submit.arguments["args.angle"] = 90;
    CHECK(bridge.callTool(submit, control_now).ok);
  }
  ToolCall limited;
  limited.request_id = "c";
  limited.session_token = sid;
  limited.tool_name = "vehicle.submit_command";
  limited.arguments["command_id"] = std::string("rate-over");
  limited.arguments["type"] = std::string("nozzle.set");
  limited.arguments["args.angle"] = 90;
  auto response = bridge.callTool(limited, control_now);
  CHECK(response.is_error);
  CHECK(response.content_text.find("RATE_LIMITED") != std::string::npos);
  CHECK(bridge.stats().rate_limited == 2);
}

}  // namespace

int main() {
  testAudioFormatAndProfile();
  testRingBufferAndChunker();
  testVadSessionAndReconnect();
  testSafetyMirror();
  testMcpBridge();
  testMcpRateLimits();
  std::cout << g_checks << " checks, " << g_failures << " failure(s)\n";
  return g_failures == 0 ? 0 : 1;
}
