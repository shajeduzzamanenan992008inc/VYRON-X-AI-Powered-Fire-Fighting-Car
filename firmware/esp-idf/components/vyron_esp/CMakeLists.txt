idf_component_register(
  SRCS "src/i2s_audio_device.cc" "src/serial_bridge_sink.cc" "src/https_mcp_server.cc"
  INCLUDE_DIRS "include"
  REQUIRES vyron_core driver json esp_https_server esp_http_server esp_wifi esp_event nvs_flash esp_timer mbedtls
)
