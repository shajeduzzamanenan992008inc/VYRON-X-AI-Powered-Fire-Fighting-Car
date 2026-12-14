#pragma once
#include <stdint.h>

namespace vyron {
namespace watchdog {

// Starts the hardware watchdog. Returns false when the platform has none.
bool begin(uint32_t timeoutMs);
void feed();
bool active();

}  // namespace watchdog
}  // namespace vyron
