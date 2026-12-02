#pragma once
// HLK-LD2410C frame parser and presence debouncer. Pure C++ (no Arduino
// headers), so firmware/tests/test_ld2410_parser.cpp can build it on a PC.
//
// Frames (little endian, UART 256000 8N1 by default):
//   data  : F4 F3 F2 F1 | len(2) | data[len] | F8 F7 F6 F5
//   ack   : FD FC FB FA | len(2) | data[len] | 04 03 02 01
// Target data (type 0x02 basic, 0x01 engineering):
//   type, 0xAA, state, move_cm(2), move_energy, static_cm(2), static_energy,
//   detect_cm(2), [engineering: max_move_gate, max_static_gate,
//   move_gate_energy[max+1], static_gate_energy[max+1], 2 spare], 0x55, check
// state: 0 none, 1 moving, 2 static, 3 moving + static.
// Source: HLK-LD2410C data sheet V1.00 / V1.09 (serial protocol section).
#include <stdint.h>
#include <string.h>

struct Ld2410Frame {
  bool     eng;            // engineering frame
  uint8_t  state;          // 0 none, 1 moving, 2 static, 3 both
  uint16_t moveCm;
  uint8_t  moveEnergy;
  uint16_t staticCm;
  uint8_t  staticEnergy;
  uint16_t detectCm;
  bool     hasGates;       // engineering gate energies below are valid
  uint8_t  maxMoveGate, maxStaticGate;
  uint8_t  moveGate[9];
  uint8_t  staticGate[9];
};

struct Ld2410Ack {
  uint16_t cmd;            // command word with the 0x0100 ack bit removed
  uint16_t status;         // 0 = success
};

class Ld2410Parser {
 public:
  enum Kind { NONE = 0, DATA = 1, ACK = 2 };
  Ld2410Frame frame;
  Ld2410Ack   ack;
  uint32_t    framesOk = 0, framesBad = 0;

  // Feed one byte. Returns DATA or ACK when a whole valid frame was decoded.
  Kind feed(uint8_t b) {
    for (;;) {
      switch (st_) {
        case HDR:
          if (matched_ > 0) {
            if (b == HDRS[which_][matched_]) {
              if (++matched_ == 4) { st_ = LEN; lenIdx_ = 0; len_ = 0; }
              return NONE;
            }
            matched_ = 0;       // broken header: retry this byte as a first byte
            continue;
          }
          if (b == HDRS[0][0]) { which_ = 0; matched_ = 1; }
          else if (b == HDRS[1][0]) { which_ = 1; matched_ = 1; }
          return NONE;
        case LEN:
          len_ |= (uint16_t)b << (8 * lenIdx_);
          if (++lenIdx_ == 2) {
            if (len_ < 2 || len_ > MAXLEN) { framesBad++; reset(); }
            else { st_ = BODY; idx_ = 0; }
          }
          return NONE;
        case BODY:
          buf_[idx_++] = b;
          if (idx_ == len_) { st_ = TAIL; tailIdx_ = 0; }
          return NONE;
        case TAIL:
          if (b != TAILS[which_][tailIdx_]) { framesBad++; reset(); continue; }
          if (++tailIdx_ == 4) {
            int w = which_;
            reset();
            Kind k = w == 0 ? decodeData() : decodeAck();
            if (k == NONE) framesBad++; else framesOk++;
            return k;
          }
          return NONE;
      }
    }
  }

  void reset() { st_ = HDR; matched_ = 0; }

  // Build a command frame into out (>= 12 bytes). Returns length.
  static size_t buildCmd(uint8_t *out, uint16_t cmd, const uint8_t *val, uint8_t valLen) {
    size_t n = 0;
    out[n++] = 0xFD; out[n++] = 0xFC; out[n++] = 0xFB; out[n++] = 0xFA;
    uint16_t l = 2 + valLen;
    out[n++] = l & 0xFF; out[n++] = l >> 8;
    out[n++] = cmd & 0xFF; out[n++] = cmd >> 8;
    for (uint8_t i = 0; i < valLen; i++) out[n++] = val[i];
    out[n++] = 0x04; out[n++] = 0x03; out[n++] = 0x02; out[n++] = 0x01;
    return n;
  }

 private:
  enum St { HDR, LEN, BODY, TAIL };
  static constexpr uint16_t MAXLEN = 64;
  static constexpr uint8_t HDRS[2][4]  = {{0xF4, 0xF3, 0xF2, 0xF1}, {0xFD, 0xFC, 0xFB, 0xFA}};
  static constexpr uint8_t TAILS[2][4] = {{0xF8, 0xF7, 0xF6, 0xF5}, {0x04, 0x03, 0x02, 0x01}};
  St st_ = HDR;
  uint8_t which_ = 0, matched_ = 0, lenIdx_ = 0, tailIdx_ = 0;
  uint16_t len_ = 0, idx_ = 0;
  uint8_t buf_[MAXLEN];

  static uint16_t u16(const uint8_t *p) { return (uint16_t)p[0] | ((uint16_t)p[1] << 8); }

  Kind decodeData() {
    // minimum: type, 0xAA, 9 target bytes, 0x55, check = 13
    if (len_ < 13) return NONE;
    uint8_t type = buf_[0];
    if ((type != 0x01 && type != 0x02) || buf_[1] != 0xAA) return NONE;
    if (buf_[len_ - 2] != 0x55) return NONE;
    memset(&frame, 0, sizeof(frame));
    frame.eng = type == 0x01;
    frame.state = buf_[2];
    if (frame.state > 3) return NONE;
    frame.moveCm = u16(buf_ + 3);
    frame.moveEnergy = buf_[5];
    frame.staticCm = u16(buf_ + 6);
    frame.staticEnergy = buf_[8];
    frame.detectCm = u16(buf_ + 9);
    if (frame.eng && len_ >= 13 + 2) {
      uint8_t mg = buf_[11], sg = buf_[12];
      if (mg <= 8 && sg <= 8 && len_ >= (uint16_t)(2 + 9 + 2 + (mg + 1) + (sg + 1) + 2)) {
        frame.hasGates = true;
        frame.maxMoveGate = mg;
        frame.maxStaticGate = sg;
        for (uint8_t i = 0; i <= mg; i++) frame.moveGate[i] = buf_[13 + i];
        for (uint8_t i = 0; i <= sg; i++) frame.staticGate[i] = buf_[13 + mg + 1 + i];
      }
    }
    return DATA;
  }

  Kind decodeAck() {
    if (len_ < 4) return NONE;
    uint16_t w = u16(buf_);
    if (!(w & 0x0100)) return NONE;
    ack.cmd = w & ~0x0100;
    ack.status = u16(buf_ + 2);
    return ACK;
  }
};
#ifndef __cpp_inline_variables
constexpr uint8_t Ld2410Parser::HDRS[2][4];
constexpr uint8_t Ld2410Parser::TAILS[2][4];
#endif

// Debounced presence from a stream of frames. All times in milliseconds.
//   arrive: raw "someone within maxCm" must hold arriveMs before present=true
//   leave : raw "nobody" must hold leaveMs before present=false
//   dead  : no frame for deadMs -> sensor counted as missing (ok=false)
struct PresenceTracker {
  uint32_t arriveMs = 1500, leaveMs = 5000, deadMs = 3000;
  uint16_t maxCm = 250;

  bool present = false;     // debounced
  bool ok = false;          // frames are arriving
  bool changed = false;     // set by update()/tick() when present or ok flipped
  Ld2410Frame last;
  uint32_t lastFrameMs = 0;

  void update(uint32_t now, const Ld2410Frame &f) {
    last = f;
    lastFrameMs = now;
    if (!ok) { ok = true; changed = true; }
    bool raw = f.state != 0 && f.detectCm <= maxCm;
    if (raw) {
      offSince_ = 0;
      if (!present) {
        if (!onSince_) onSince_ = now;
        if (now - onSince_ >= arriveMs) { present = true; changed = true; onSince_ = 0; }
      }
    } else {
      onSince_ = 0;
      if (present) {
        if (!offSince_) offSince_ = now;
        if (now - offSince_ >= leaveMs) { present = false; changed = true; offSince_ = 0; }
      }
    }
  }

  // Call regularly. Detects a silent (unplugged or dead) sensor.
  void tick(uint32_t now, uint32_t startedMs) {
    uint32_t ref = lastFrameMs ? lastFrameMs : startedMs;
    if (ok && now - ref >= deadMs) { ok = false; changed = true; }
  }

  bool takeChanged() { bool c = changed; changed = false; return c; }

 private:
  uint32_t onSince_ = 0, offSince_ = 0;
};
