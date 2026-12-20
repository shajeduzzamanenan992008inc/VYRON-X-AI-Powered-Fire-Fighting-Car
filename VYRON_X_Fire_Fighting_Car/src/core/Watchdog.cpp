#include "Watchdog.h"

#include <Arduino.h>

#if defined(ARDUINO_ARCH_ESP32)
#include <esp_task_wdt.h>
#if __has_include(<esp_arduino_version.h>)
#include <esp_arduino_version.h>
#endif
#elif defined(ARDUINO_ARCH_AVR)
#include <avr/wdt.h>
#endif

namespace vyron {
namespace watchdog {
namespace {
bool g_active = false;
}

bool begin(uint32_t timeoutMs) {
#if defined(ARDUINO_ARCH_ESP32)
  // The Arduino core may already own the task watchdog. Reconfigure it first
  // and fall back to a fresh init when it is not running yet.
#if defined(ESP_ARDUINO_VERSION_MAJOR) && (ESP_ARDUINO_VERSION_MAJOR >= 3)
  esp_task_wdt_config_t config = {};
  config.timeout_ms = timeoutMs;
  config.idle_core_mask = 0;
  config.trigger_panic = true;
  if (esp_task_wdt_reconfigure(&config) != ESP_OK) {
    if (esp_task_wdt_init(&config) != ESP_OK) return false;
  }
#else
  if (esp_task_wdt_init(timeoutMs / 1000U, true) != ESP_OK) {
    // Already initialised is acceptable; keep going.
  }
#endif
  esp_err_t err = esp_task_wdt_add(NULL);
  if (err != ESP_OK && err != ESP_ERR_INVALID_STATE) return false;
  g_active = true;
  return true;

#elif defined(ARDUINO_ARCH_AVR)
  // WDT may still be running from a previous reset.
  MCUSR = 0;
  wdt_disable();
  wdt_enable(WDTO_8S);
  (void)timeoutMs;  // AVR prescalers are fixed; 8 s is the closest safe step.
  g_active = true;
  return true;

#else
  (void)timeoutMs;
  return false;
#endif
}

void feed() {
#if defined(ARDUINO_ARCH_ESP32)
  if (g_active) esp_task_wdt_reset();
#elif defined(ARDUINO_ARCH_AVR)
  if (g_active) wdt_reset();
#endif
}

bool active() { return g_active; }

}  // namespace watchdog
}  // namespace vyron
