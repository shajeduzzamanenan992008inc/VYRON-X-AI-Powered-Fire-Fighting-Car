#pragma once
/*
 * VYRON-X text helpers.
 *
 * On AVR every string literal that is reachable at runtime is copied from
 * flash into SRAM at start-up. The name tables would cost about 700 bytes,
 * which no 2 KB board can spare. PSTR() keeps the literal in flash and
 * text::copy() copies it into a small per-caller buffer only when printed.
 *
 * Rule: never pass two values from the same accessor into one expression.
 * Each accessor owns one static buffer (single-threaded firmware).
 */

#include <stddef.h>

#if defined(__AVR__)
#include <avr/pgmspace.h>
#endif

#ifndef PSTR
#define PSTR(text) (text)
#endif

#ifndef PROGMEM
#define PROGMEM
#endif

namespace vyron {
namespace text {

#if defined(__AVR__)
inline const char* copy(const char* src, char* dst, size_t capacity) {
  if (capacity == 0) return dst;
  size_t i = 0;
  for (; i + 1 < capacity; ++i) {
    const char c = static_cast<char>(pgm_read_byte(src + i));
    dst[i] = c;
    if (c == '\0') return dst;
  }
  dst[i] = '\0';
  return dst;
}
#else
inline const char* copy(const char* src, char* /*dst*/, size_t /*capacity*/) {
  return src;
}
#endif

}  // namespace text
}  // namespace vyron
