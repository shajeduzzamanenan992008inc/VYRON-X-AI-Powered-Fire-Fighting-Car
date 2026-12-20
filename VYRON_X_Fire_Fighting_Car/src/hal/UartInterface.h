#pragma once
/*
 * VYRON-X HAL: serial port for the GSM modem.
 *
 * The board decides which transport is used: HardwareSerial where the board
 * has a free UART, SoftwareSerial only on AVR targets. Shared code only sees a
 * Stream, so the GSM driver is identical on every board.
 */

#include <Arduino.h>

#include "../config/BoardConfig.h"

namespace vyron {
namespace hal {
namespace uart {

// Opens the modem port. Returns false when the build has no GSM transport.
bool begin(uint32_t baud);
Stream* stream();
int available();
int read();
bool ready();

}  // namespace uart
}  // namespace hal
}  // namespace vyron
