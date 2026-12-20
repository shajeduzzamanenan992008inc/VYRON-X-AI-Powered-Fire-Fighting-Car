#include "UartInterface.h"

#if VYRON_HAS_GSM && !VYRON_HAS_HW_UART
#include <SoftwareSerial.h>
#endif

namespace vyron {
namespace hal {
namespace uart {
namespace {

bool g_ready = false;

#if VYRON_HAS_GSM

#if VYRON_HAS_HW_UART
#if defined(ARDUINO_ARCH_ESP32)
HardwareSerial g_hwSerial(1);
HardwareSerial& g_serial = g_hwSerial;
#else
// mbed (GIGA) exposes fixed Serial1..Serial4 objects, not a numbered ctor.
HardwareSerial& g_serial = Serial1;
#endif
#else
SoftwareSerial g_serial(board::GSM_RX_PIN, board::GSM_TX_PIN);
#endif

#endif  // VYRON_HAS_GSM

}  // namespace

bool begin(uint32_t baud) {
#if VYRON_HAS_GSM
#if VYRON_HAS_HW_UART && defined(ARDUINO_ARCH_ESP32)
  g_serial.begin(baud, SERIAL_8N1, board::GSM_RX_PIN, board::GSM_TX_PIN);
#else
  g_serial.begin(baud);
#endif
  g_ready = true;
  return true;
#else
  (void)baud;
  g_ready = false;
  return false;
#endif
}

Stream* stream() {
#if VYRON_HAS_GSM
  return &g_serial;
#else
  return nullptr;
#endif
}

int available() {
#if VYRON_HAS_GSM
  return g_serial.available();
#else
  return 0;
#endif
}

int read() {
#if VYRON_HAS_GSM
  return g_serial.read();
#else
  return -1;
#endif
}

bool ready() { return g_ready; }

}  // namespace uart
}  // namespace hal
}  // namespace vyron
