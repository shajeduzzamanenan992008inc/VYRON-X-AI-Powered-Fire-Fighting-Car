#include "WifiDashboard.h"

#if VYRON_HAS_DASHBOARD

#include <stdio.h>
#include <string.h>

#include "../config/BoardConfig.h"
#include "../config/FeatureConfig.h"
#include <WebServer.h>
#include <WiFi.h>

namespace {
const char kPage[] PROGMEM =
    "<!doctype html><html><head><meta charset='utf-8'>"
    "<meta name='viewport' content='width=device-width,initial-scale=1'>"
    "<title>VYRON-X</title><style>"
    "body{background:#070d18;color:#d7e6ff;font-family:system-ui,sans-serif;margin:0;padding:18px}"
    "h1{font-size:20px;letter-spacing:2px;color:#5ee6ff}"
    ".grid{display:grid;grid-template-columns:1fr 1fr;gap:10px;max-width:560px}"
    ".card{background:#101c2f;border:1px solid #1f3a5c;border-radius:10px;padding:10px}"
    ".k{font-size:11px;color:#7f9bc4;text-transform:uppercase}"
    ".v{font-size:18px;margin-top:4px}"
    "button{background:#15314f;color:#d7e6ff;border:1px solid #2b567f;border-radius:8px;"
    "padding:10px;margin:4px;min-width:92px;font-size:14px}"
    "button.red{background:#4a1218;border-color:#8d2630}"
    "</style></head><body><h1>VYRON-X CONTROL</h1>"
    "<div class='grid'>"
    "<div class='card'><div class='k'>State</div><div class='v' id='s'>-</div></div>"
    "<div class='card'><div class='k'>Faults</div><div class='v' id='f'>-</div></div>"
    "<div class='card'><div class='k'>Flame L/R/F</div><div class='v' id='fl'>-</div></div>"
    "<div class='card'><div class='k'>Gas</div><div class='v' id='g'>-</div></div>"
    "<div class='card'><div class='k'>Pump</div><div class='v' id='p'>-</div></div>"
    "<div class='card'><div class='k'>Servo</div><div class='v' id='sv'>-</div></div>"
    "<div class='card'><div class='k'>GSM</div><div class='v' id='gs'>-</div></div>"
    "<div class='card'><div class='k'>Distance</div><div class='v' id='d'>-</div></div>"
    "</div><div style='max-width:560px;margin-top:14px'>"
    "<button onclick=\"c('forward')\">Forward</button>"
    "<button onclick=\"c('backward')\">Back</button>"
    "<button onclick=\"c('left')\">Left</button>"
    "<button onclick=\"c('right')\">Right</button>"
    "<button onclick=\"c('stop')\">Stop</button>"
    "<button class='red' onclick=\"c('estop')\">E-STOP</button>"
    "<button onclick=\"c('pump_test')\">Pump test</button>"
    "<button onclick=\"c('diagnostics')\">Diagnostics</button>"
    "</div><script>"
    "const t=new URLSearchParams(location.search).get('token')||'';"
    "async function r(){const j=await(await fetch('/api/status?token='+encodeURIComponent(t))).json();"
    "document.getElementById('s').textContent=j.state;"
    "document.getElementById('f').textContent=j.faults;"
    "document.getElementById('fl').textContent=j.flame.join('/')+' '+j.confidence+'%';"
    "document.getElementById('g').textContent=j.gas?'ALARM':'clear';"
    "document.getElementById('p').textContent=j.pump?'ON':'off';"
    "document.getElementById('sv').textContent=j.servo+' deg';"
    "document.getElementById('gs').textContent=(j.gsm?'ready':'off')+' '+j.signal;"
    "document.getElementById('d').textContent=j.distance+' cm';}"
    "function c(x){fetch('/api/command?token='+encodeURIComponent(t)+'&cmd='+x,{method:'POST'});}"
    "r();setInterval(r,1500);</script></body></html>";

WebServer* g_server = nullptr;
}  // namespace

namespace vyron {
namespace {

bool tokensEqual(const char* a, const char* b) {
  if (a == nullptr || b == nullptr) return false;
  size_t i = 0;
  uint8_t diff = 0;
  for (; a[i] != '\0' && b[i] != '\0'; ++i) {
    diff |= static_cast<uint8_t>(a[i] ^ b[i]);
  }
  return diff == 0 && a[i] == '\0' && b[i] == '\0';
}

}  // namespace

ControlAction WifiDashboard::actionFromName(const char* name) {
  if (name == nullptr) return ControlAction::None;
  if (strcmp(name, "forward") == 0) return ControlAction::Forward;
  if (strcmp(name, "backward") == 0) return ControlAction::Backward;
  if (strcmp(name, "left") == 0) return ControlAction::TurnLeft;
  if (strcmp(name, "right") == 0) return ControlAction::TurnRight;
  if (strcmp(name, "stop") == 0) return ControlAction::Stop;
  if (strcmp(name, "estop") == 0) return ControlAction::EmergencyStop;
  if (strcmp(name, "pump_test") == 0) return ControlAction::PumpTest;
  if (strcmp(name, "calibrate") == 0) return ControlAction::Calibrate;
  if (strcmp(name, "diagnostics") == 0) return ControlAction::Diagnostics;
  return ControlAction::None;
}

void WifiDashboard::enqueue(ControlAction action, uint16_t arg) {
  if (queueCount_ >= 4) return;  // bounded queue, drop the newest
  const uint8_t slot = static_cast<uint8_t>((queueHead_ + queueCount_) % 4);
  queue_[slot].action = action;
  queue_[slot].arg = arg;
  ++queueCount_;
}

bool WifiDashboard::popCommand(ControlCommand& command) {
  if (queueCount_ == 0) return false;
  command = queue_[queueHead_];
  queueHead_ = static_cast<uint8_t>((queueHead_ + 1) % 4);
  --queueCount_;
  return true;
}

bool WifiDashboard::begin(const char* ssid, const char* password,
                          const char* token, uint16_t port) {
#if VYRON_HAS_DASHBOARD
  if (cfg::isPlaceholder(ssid) || cfg::isPlaceholder(password) ||
      cfg::isPlaceholder(token)) {
    lastReason_ = "PLACEHOLDER_CONFIG";
    return false;
  }

  WiFi.mode(WIFI_STA);
  WiFi.begin(ssid, password);

  g_server = new WebServer(port);
  if (g_server == nullptr) {
    lastReason_ = "NO_MEMORY";
    return false;
  }

  g_server->on("/", HTTP_GET, [this]() {
    if (!tokensEqual(g_server->arg("token").c_str(), cfg::DASHBOARD_TOKEN)) {
      g_server->send(401, "text/plain", "unauthorized");
      return;
    }
    g_server->send_P(200, "text/html", kPage);
  });

  g_server->on("/api/status", HTTP_GET, [this]() {
    if (!tokensEqual(g_server->arg("token").c_str(), cfg::DASHBOARD_TOKEN)) {
      g_server->send(401, "text/plain", "unauthorized");
      return;
    }
    char body[512];
    const SystemSnapshot& snapshot = snapshot_;
    snprintf(body, sizeof(body),
             "{\"state\":\"%s\",\"flame\":[%d,%d,%d],\"confidence\":%u,"
             "\"gas\":%d,\"motor\":\"%s\",\"pump\":%d,\"servo\":%u,"
             "\"gsm\":%d,\"signal\":%d,\"faults\":%lu,\"battery\":%.2f,"
             "\"battery_valid\":%d,\"tank_low\":%d,\"distance\":%u,"
             "\"uptime\":%lu}",
             stateName(snapshot.state), snapshot.flameLeft ? 1 : 0,
             snapshot.flameRight ? 1 : 0, snapshot.flameFront ? 1 : 0,
             snapshot.flameConfidence, snapshot.gasActive ? 1 : 0,
             motorCommandName(snapshot.motor), snapshot.pumpOn ? 1 : 0,
             snapshot.servoAngle, snapshot.gsmReady ? 1 : 0, snapshot.gsmSignal,
             static_cast<unsigned long>(snapshot.faults),
             static_cast<double>(snapshot.batteryVoltage),
             snapshot.batteryValid ? 1 : 0, snapshot.tankLow ? 1 : 0,
             snapshot.distanceCm,
             static_cast<unsigned long>(snapshot.uptimeMs));
    g_server->send(200, "application/json", body);
  });

  g_server->on("/api/command", HTTP_POST, [this]() {
    if (!tokensEqual(g_server->arg("token").c_str(), cfg::DASHBOARD_TOKEN)) {
      g_server->send(401, "text/plain", "unauthorized");
      return;
    }
    const ControlAction action = actionFromName(g_server->arg("cmd").c_str());
    if (action == ControlAction::None) {
      g_server->send(400, "text/plain", "invalid_command");
      return;
    }
    const bool critical = (snapshot_.faults & FAULT_CRITICAL_MASK) != 0;
    const bool safeAllowed = action == ControlAction::Stop ||
                             action == ControlAction::EmergencyStop ||
                             action == ControlAction::Diagnostics;
    if (critical && !safeAllowed) {
      g_server->send(409, "text/plain", "locked_by_fault");
      return;
    }
    uint16_t arg = 0;
    if (action == ControlAction::PumpTest) {
      long value = g_server->arg("ms").toInt();
      if (value < 200 || value > 3000) value = 1000;
      arg = static_cast<uint16_t>(value);
    }
    enqueue(action, arg);
    g_server->send(200, "text/plain", "queued");
  });

  g_server->begin();
  enabled_ = true;
  online_ = true;
  lastReason_ = "STARTED";
  return true;
#else
  (void)ssid;
  (void)password;
  (void)token;
  (void)port;
  lastReason_ = "NO_WIFI_ON_BOARD";
  return false;
#endif
}

void WifiDashboard::update() {
  if (!enabled_ || g_server == nullptr) return;
  online_ = (WiFi.status() == WL_CONNECTED);
  g_server->handleClient();
}

}  // namespace vyron

#endif  // VYRON_HAS_DASHBOARD
