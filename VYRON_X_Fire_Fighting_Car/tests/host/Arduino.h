#pragma once
/*
 * Minimal Arduino shim for host unit tests. It is not a hardware simulator:
 * it only gives the tested modules stable inputs so the logic can be checked.
 */

#include <stddef.h>
#include <stdint.h>
#include <string.h>

#define HIGH 0x1
#define LOW 0x0
#define INPUT 0x0
#define OUTPUT 0x1
#define INPUT_PULLUP 0x2
#define HEX 16

// Host-only analog pin aliases. Real values differ per board.
#define A0 14
#define A1 15
#define A2 16
#define A3 17
#define A4 18
#define A5 19
#define F(x) x

extern unsigned long g_fakeMillis;
extern uint8_t g_pinState[64];

inline unsigned long millis() { return g_fakeMillis; }
inline void pinMode(uint8_t, uint8_t) {}
inline int digitalRead(uint8_t pin) { return pin < 64 ? g_pinState[pin] : 0; }
inline void digitalWrite(uint8_t pin, uint8_t value) {
  if (pin < 64) g_pinState[pin] = value;
}
inline int analogRead(uint8_t) { return 0; }
inline void analogWrite(uint8_t, int) {}
inline void delayMicroseconds(unsigned int) {}
inline unsigned long pulseIn(uint8_t, uint8_t, unsigned long) { return 0; }

class Print {
 public:
  virtual ~Print() {}
  virtual size_t write(uint8_t) = 0;
  virtual size_t write(const uint8_t* buffer, size_t size) {
    size_t written = 0;
    while (size--) written += write(*buffer++);
    return written;
  }
  size_t print(const char* text) {
    size_t written = 0;
    while (*text) written += write(static_cast<uint8_t>(*text++));
    return written;
  }
  size_t print(char c) { return write(static_cast<uint8_t>(c)); }
  size_t println(const char* text) {
    size_t written = print(text);
    written += write('\r');
    written += write('\n');
    return written;
  }
  size_t println() {
    size_t written = write('\r');
    return written + write('\n');
  }
};

class Stream : public Print {
 public:
  virtual int available() = 0;
  virtual int read() = 0;
};
