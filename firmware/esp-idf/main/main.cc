// VYRON-X ESP32-S3 voice and embedded MCP application.
//
// Build with ESP-IDF 5.x from this directory:
//   idf.py set-target esp32s3
//   idf.py menuconfig   (set board pins, codec, device token and TLS cert/key)
//   idf.py build flash monitor
//
// Isolation: this ESP-IDF application is separate from the Arduino sketch in
// VYRON_X_Fire_Fighting_Car. The Arduino build path never includes these files.
//
// Status note (Phase 12): the host-testable core, I2S driver and serial bridge
// code are implemented, but this application has NOT been built or run with an
// ESP-IDF toolchain or physical audio hardware in the Phase 12 workspace.
// Physical capture/playback, wake word and voice streaming remain NOT VERIFIED.
#include <cstring>
#include <string>

#include "esp_event.h"
#include "esp_log.h"
#include "esp_netif.h"
#include "esp_system.h"
#include "esp_wifi.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "nvs_flash.h"
#include "sdkconfig.h"

#include "vyron/audio.hpp"
#include "vyron/mcp_bridge.hpp"
#include "vyron_esp/https_mcp_server.hpp"
#include "vyron_esp/i2s_audio_device.hpp"
#include "vyron_esp/serial_bridge_sink.hpp"

namespace {

constexpr const char* kTag = "vyron_voice";

void wifiEventHandler(void*, esp_event_base_t base, int32_t id, void*) {
  if (base == WIFI_EVENT && id == WIFI_EVENT_STA_START) {
    esp_wifi_connect();
  } else if (base == WIFI_EVENT && id == WIFI_EVENT_STA_DISCONNECTED) {
    ESP_LOGW(kTag, "Wi-Fi disconnected; reconnecting");
    esp_wifi_connect();
  } else if (base == IP_EVENT && id == IP_EVENT_STA_GOT_IP) {
    ESP_LOGI(kTag, "Wi-Fi connected");
  }
}

bool startWifi() {
  if (std::strlen(CONFIG_VYRON_WIFI_SSID) == 0) {
    ESP_LOGW(kTag, "Wi-Fi SSID is not configured");
    return false;
  }
  esp_err_t result = nvs_flash_init();
  if (result == ESP_ERR_NVS_NO_FREE_PAGES || result == ESP_ERR_NVS_NEW_VERSION_FOUND) {
    nvs_flash_erase();
    result = nvs_flash_init();
  }
  if (result != ESP_OK) return false;
  if (esp_netif_init() != ESP_OK) return false;
  if (esp_event_loop_create_default() != ESP_OK) return false;
  esp_netif_create_default_wifi_sta();
  wifi_init_config_t init = WIFI_INIT_CONFIG_DEFAULT();
  if (esp_wifi_init(&init) != ESP_OK) return false;
  if (esp_event_handler_register(WIFI_EVENT, ESP_EVENT_ANY_ID, wifiEventHandler, nullptr) !=
      ESP_OK) {
    return false;
  }
  if (esp_event_handler_register(IP_EVENT, IP_EVENT_STA_GOT_IP, wifiEventHandler, nullptr) !=
      ESP_OK) {
    return false;
  }
  wifi_config_t config = {};
  std::strncpy(reinterpret_cast<char*>(config.sta.ssid), CONFIG_VYRON_WIFI_SSID,
               sizeof(config.sta.ssid) - 1);
  std::strncpy(reinterpret_cast<char*>(config.sta.password), CONFIG_VYRON_WIFI_PASSWORD,
               sizeof(config.sta.password) - 1);
  if (esp_wifi_set_mode(WIFI_MODE_STA) != ESP_OK) return false;
  if (esp_wifi_set_config(WIFI_IF_STA, &config) != ESP_OK) return false;
  return esp_wifi_start() == ESP_OK;
}

vyron::audio::BoardAudioProfile boardProfile() {
  vyron::audio::BoardAudioProfile profile;
  profile.board_name = CONFIG_VYRON_BOARD_NAME;
  profile.codec_name = CONFIG_VYRON_CODEC_NAME;
  profile.mic_i2s_port = CONFIG_VYRON_MIC_I2S_PORT;
  profile.mic_bclk_pin = CONFIG_VYRON_MIC_BCLK_PIN;
  profile.mic_ws_pin = CONFIG_VYRON_MIC_WS_PIN;
  profile.mic_sdin_pin = CONFIG_VYRON_MIC_SDIN_PIN;
  profile.spk_i2s_port = CONFIG_VYRON_SPK_I2S_PORT;
  profile.spk_bclk_pin = CONFIG_VYRON_SPK_BCLK_PIN;
  profile.spk_ws_pin = CONFIG_VYRON_SPK_WS_PIN;
  profile.spk_dout_pin = CONFIG_VYRON_SPK_DOUT_PIN;
  profile.input.sample_rate_hz = CONFIG_VYRON_AUDIO_SAMPLE_RATE;
  profile.output.sample_rate_hz = CONFIG_VYRON_AUDIO_SAMPLE_RATE;
  profile.input.frame_ms = CONFIG_VYRON_AUDIO_FRAME_MS;
  profile.output.frame_ms = CONFIG_VYRON_AUDIO_FRAME_MS;
  return profile;
}

void voiceTask(void* argument) {
  auto* device = static_cast<vyron::esp::I2sAudioDevice*>(argument);
  vyron::audio::EnergyVad vad;
  vyron::audio::VoiceSession session;
  vyron::audio::PcmRingBuffer ring(16000 * 2);  // 1 second of 16 kHz mono PCM
  constexpr std::size_t kSamplesPerRead = 480;
  int16_t pcm[kSamplesPerRead];
  session.startCapture();
  while (true) {
    std::size_t count = 0;
    if (!device->read(pcm, kSamplesPerRead, count) || count == 0) {
      vTaskDelay(pdMS_TO_TICKS(10));
      continue;
    }
    ring.push(pcm, count);
    const bool speaking = vad.update(pcm, count);
    if (speaking && session.state() == vyron::audio::SessionState::Capturing) {
      ESP_LOGI(kTag, "speech detected (rms=%.0f); streaming transport is not configured",
               vad.lastRms());
      // Voice streaming to a speech/AI backend is a separate transport item.
      // No audio is uploaded and no command is issued from this task.
      session.stopCaptureAndProcess();
    } else if (!speaking && session.state() == vyron::audio::SessionState::Processing) {
      // No network voice backend is configured in this build; reset safely.
      session.reset();
      session.startCapture();
    }
    vTaskDelay(pdMS_TO_TICKS(5));
  }
}

}  // namespace

extern "C" void app_main(void) {
  startWifi();

  vyron::esp::SerialBridgeSink firmwareLink;
  if (!firmwareLink.begin(CONFIG_VYRON_SERIAL_TX_GPIO, CONFIG_VYRON_SERIAL_RX_GPIO)) {
    ESP_LOGE(kTag,
             "Firmware serial bridge is not configured; telemetry stays disconnected and "
             "actuation commands will be refused");
  }
  auto* bridge = new vyron::mcp::McpBridge(CONFIG_VYRON_DEVICE_TOKEN, &firmwareLink,
                                           &firmwareLink);
  if (std::strlen(CONFIG_VYRON_DEVICE_TOKEN) == 0) {
    ESP_LOGE(kTag, "VYRON_DEVICE_TOKEN is empty; MCP sessions cannot be opened");
  }

  vyron::esp::HttpsMcpServer mcpServer;
  if (!mcpServer.start(bridge, CONFIG_VYRON_TLS_CERT_PEM, CONFIG_VYRON_TLS_KEY_PEM,
                       static_cast<uint16_t>(CONFIG_VYRON_MCP_TLS_PORT))) {
    ESP_LOGE(kTag, "HTTPS MCP server is disabled (missing TLS certificate/key)");
  }

  auto* audioDevice = new vyron::esp::I2sAudioDevice();
  std::string audioError;
  const auto profile = boardProfile();
  TaskHandle_t voiceHandle = nullptr;
  if (audioDevice->begin(profile, audioError)) {
    ESP_LOGI(kTag, "I2S audio started for board %s", profile.board_name.c_str());
    xTaskCreate(voiceTask, "vyron_voice", 8192, audioDevice, 5, &voiceHandle);
  } else {
    ESP_LOGE(kTag, "Audio disabled: %s", audioError.c_str());
  }

  uint32_t lastReportMs = 0;
  while (true) {
    firmwareLink.poll();
    const uint32_t nowMs = static_cast<uint32_t>(esp_log_timestamp());
    if (lastReportMs == 0 || nowMs - lastReportMs >= 30000) {
      lastReportMs = nowMs;
      const uint32_t stackWords = voiceHandle != nullptr
          ? static_cast<uint32_t>(uxTaskGetStackHighWaterMark(voiceHandle)) : 0;
      ESP_LOGI(kTag, "health heap_free=%u heap_min=%u voice_stack_min=%u words",
               static_cast<unsigned>(esp_get_free_heap_size()),
               static_cast<unsigned>(esp_get_minimum_free_heap_size()),
               static_cast<unsigned>(stackWords));
    }
    vTaskDelay(pdMS_TO_TICKS(20));
  }
}
