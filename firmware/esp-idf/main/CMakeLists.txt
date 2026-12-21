idf_component_register(
  SRCS "main.cc"
  INCLUDE_DIRS "."
  REQUIRES vyron_core vyron_esp esp_wifi esp_event nvs_flash esp_netif driver json esp_https_server esp_system esp_timer
)
