#pragma once
#include <stdint.h>
#include <stddef.h>
#include <string>
class Print {
 public:
  virtual ~Print() {}
  virtual size_t write(uint8_t) = 0;
  virtual size_t write(const uint8_t *b, size_t n) { size_t k = 0; while (n--) k += write(*b++); return k; }
  size_t print(const char *s) { size_t n = 0; while (*s) n += write((uint8_t)*s++); return n; }
  size_t print(const std::string &s) { return print(s.c_str()); }
  size_t print(char c) { return write((uint8_t)c); }
};
