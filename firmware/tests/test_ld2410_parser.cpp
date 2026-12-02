// Host test for ld2410_parser.h. Build and run:
//   g++ -std=c++11 -Wall -Wextra -I../elonman_body test_ld2410_parser.cpp -o /tmp/t && /tmp/t
#include <cstdio>
#include <vector>
#include "ld2410_parser.h"

static int fails = 0;
#define CHECK(c) do { if (!(c)) { printf("FAIL line %d: %s\n", __LINE__, #c); fails++; } } while (0)

typedef std::vector<uint8_t> Bytes;

static Bytes dataFrame(uint8_t state, uint16_t mv, uint8_t me, uint16_t sv, uint8_t se, uint16_t d) {
  Bytes f = {0xF4, 0xF3, 0xF2, 0xF1, 0x0D, 0x00, 0x02, 0xAA, state,
             (uint8_t)mv, (uint8_t)(mv >> 8), me, (uint8_t)sv, (uint8_t)(sv >> 8), se,
             (uint8_t)d, (uint8_t)(d >> 8), 0x55, 0x00, 0xF8, 0xF7, 0xF6, 0xF5};
  return f;
}

static Bytes engFrame() {
  Bytes f = {0xF4, 0xF3, 0xF2, 0xF1, 0x23, 0x00, 0x01, 0xAA, 0x03,
             0x37, 0x00, 0x40, 0x42, 0x00, 0x30, 0x40, 0x00, 0x08, 0x08};
  for (int i = 0; i < 9; i++) f.push_back(10 + i);   // moving gates
  for (int i = 0; i < 9; i++) f.push_back(20 + i);   // static gates
  f.push_back(0x00); f.push_back(0x00);              // spare
  f.push_back(0x55); f.push_back(0x00);
  f.push_back(0xF8); f.push_back(0xF7); f.push_back(0xF6); f.push_back(0xF5);
  return f;
}

static Ld2410Parser::Kind feedAll(Ld2410Parser &p, const Bytes &b) {
  Ld2410Parser::Kind last = Ld2410Parser::NONE;
  for (uint8_t x : b) { Ld2410Parser::Kind k = p.feed(x); if (k) last = k; }
  return last;
}

int main() {
  { // basic frame
    Ld2410Parser p;
    CHECK(feedAll(p, dataFrame(1, 87, 45, 0, 0, 87)) == Ld2410Parser::DATA);
    CHECK(p.frame.state == 1 && p.frame.moveCm == 87 && p.frame.moveEnergy == 45);
    CHECK(p.frame.detectCm == 87 && !p.frame.eng && !p.frame.hasGates);
    CHECK(feedAll(p, dataFrame(3, 300, 10, 301, 20, 300)) == Ld2410Parser::DATA);
    CHECK(p.frame.moveCm == 300 && p.frame.staticCm == 301);   // 2-byte distances
  }
  { // garbage before, between and truncated frames
    Ld2410Parser p;
    Bytes junk = {0x00, 0xF4, 0xF3, 0x11, 0xF4, 0xF3, 0xF2, 0xF1, 0xFF, 0xFF};  // header then bad length
    feedAll(p, junk);
    CHECK(feedAll(p, dataFrame(2, 0, 0, 120, 60, 120)) == Ld2410Parser::DATA);
    CHECK(p.frame.state == 2 && p.frame.staticCm == 120);
    Bytes cut = dataFrame(1, 50, 1, 0, 0, 50);
    cut.resize(15);                                  // truncated, next frame follows
    feedAll(p, cut);
    Ld2410Parser::Kind k = feedAll(p, dataFrame(1, 60, 1, 0, 0, 60));
    // the truncated bytes eat part of the next frame; the one after must be fine
    (void)k;
    CHECK(feedAll(p, dataFrame(1, 70, 1, 0, 0, 70)) == Ld2410Parser::DATA);
    CHECK(p.frame.moveCm == 70);
  }
  { // bad tail is rejected and counted
    Ld2410Parser p;
    Bytes f = dataFrame(1, 87, 45, 0, 0, 87);
    f[19] = 0x00;
    CHECK(feedAll(p, f) == Ld2410Parser::NONE);
    CHECK(p.framesBad >= 1 && p.framesOk == 0);
  }
  { // wrong inner marker (not 0xAA) is rejected
    Ld2410Parser p;
    Bytes f = dataFrame(1, 87, 45, 0, 0, 87);
    f[7] = 0xAB;
    CHECK(feedAll(p, f) == Ld2410Parser::NONE);
  }
  { // engineering frame with gate energies
    Ld2410Parser p;
    CHECK(feedAll(p, engFrame()) == Ld2410Parser::DATA);
    CHECK(p.frame.eng && p.frame.hasGates);
    CHECK(p.frame.state == 3 && p.frame.moveCm == 0x37 && p.frame.staticCm == 0x42);
    CHECK(p.frame.maxMoveGate == 8 && p.frame.moveGate[0] == 10 && p.frame.moveGate[8] == 18);
    CHECK(p.frame.staticGate[0] == 20 && p.frame.staticGate[8] == 28);
  }
  { // ack frame: enable config acked OK (cmd 0x01FF, status 0)
    Ld2410Parser p;
    Bytes a = {0xFD, 0xFC, 0xFB, 0xFA, 0x08, 0x00, 0xFF, 0x01, 0x00, 0x00, 0x01, 0x00, 0x40, 0x00, 0x04, 0x03, 0x02, 0x01};
    CHECK(feedAll(p, a) == Ld2410Parser::ACK);
    CHECK(p.ack.cmd == 0x00FF && p.ack.status == 0);
  }
  { // command frame builder: enable config
    uint8_t out[16];
    const uint8_t one[2] = {1, 0};
    size_t n = Ld2410Parser::buildCmd(out, 0x00FF, one, 2);
    const uint8_t want[] = {0xFD, 0xFC, 0xFB, 0xFA, 0x04, 0x00, 0xFF, 0x00, 0x01, 0x00, 0x04, 0x03, 0x02, 0x01};
    CHECK(n == sizeof want);
    CHECK(memcmp(out, want, n) == 0);
    n = Ld2410Parser::buildCmd(out, 0x0062, nullptr, 0);
    CHECK(n == 12 && out[4] == 0x02 && out[6] == 0x62);
  }
  { // presence debounce
    PresenceTracker t;
    t.arriveMs = 1500; t.leaveMs = 5000; t.maxCm = 250; t.deadMs = 3000;
    Ld2410Frame some = {}; some.state = 1; some.detectCm = 100;
    Ld2410Frame none = {};
    uint32_t now = 10000;
    t.update(now, none);
    CHECK(t.ok && !t.present);
    t.takeChanged();
    // blip shorter than arriveMs: no arrival
    t.update(now += 100, some);  t.update(now += 100, some);  t.update(now += 100, none);
    CHECK(!t.present);
    // hold >= arriveMs
    t.update(now += 100, some);
    for (int i = 0; i < 16; i++) t.update(now += 100, some);
    CHECK(t.present && t.takeChanged());
    // short gap does not leave
    for (int i = 0; i < 30; i++) t.update(now += 100, none);   // 3 s
    CHECK(t.present);
    t.update(now += 100, some);                                  // seen again resets the gap
    for (int i = 0; i < 40; i++) t.update(now += 100, none);   // 4 s
    CHECK(t.present);
    for (int i = 0; i < 15; i++) t.update(now += 100, none);   // now > 5 s
    CHECK(!t.present);
    // far target is ignored
    Ld2410Frame far = {}; far.state = 2; far.detectCm = 400;
    for (int i = 0; i < 40; i++) t.update(now += 100, far);
    CHECK(!t.present);
    // silent sensor
    t.takeChanged();
    t.tick(now + 2000, 0);
    CHECK(t.ok);
    t.tick(now + 3500, 0);
    CHECK(!t.ok && t.takeChanged());
  }
  { // never saw a frame: ok stays false, no change event
    PresenceTracker t;
    t.tick(5000, 0);
    CHECK(!t.ok && !t.takeChanged());
  }
  printf(fails ? "%d FAILED\n" : "all ld2410 parser tests passed\n", fails);
  return fails ? 1 : 0;
}
