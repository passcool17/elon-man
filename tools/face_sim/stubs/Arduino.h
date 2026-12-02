#pragma once
// Just enough Arduino for Adafruit_GFX and face_anim.h to build on a PC.
#include <stdint.h>
#include <stddef.h>
#include <string.h>
#include <stdlib.h>
#include <math.h>
#include <algorithm>
#include <string>

#ifndef ARDUINO
#define ARDUINO 100
#endif
#define PROGMEM
#define PSTR(s) (s)
#define pgm_read_byte(a) (*(const uint8_t *)(a))
#define pgm_read_word(a) (*(const uint16_t *)(a))
#define pgm_read_dword(a) (*(const uint32_t *)(a))
#define memcpy_P memcpy
#define radians(d) ((d) * 0.017453292519943295)
#define constrain(a, lo, hi) ((a) < (lo) ? (lo) : ((a) > (hi) ? (hi) : (a)))
#define _swap_int16_t(a, b) { int16_t t = a; a = b; b = t; }
#define _swap_uint16_t(a, b) { uint16_t t = a; a = b; b = t; }

typedef std::string String;
class __FlashStringHelper;
#define F(s) (reinterpret_cast<const __FlashStringHelper *>(s))

#include "Print.h"
