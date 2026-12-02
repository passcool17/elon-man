// Host simulator for the FACE_OLED3 face. Builds the real face_anim.h (same
// engine as the firmware) against the real Adafruit_GFX, runs it on a fake
// clock, and writes what each of the three panels would show.
//
// Input (stdin), one command per line, times in ms on the simulated clock:
//   M <t> <mood> [job]              face command arrives
//   E <t> <d> <dt> <o,o,..> <w,..>  mouth chunk arrives, first sample due d ms later
//   S <t>                           mouth stop
//   X <t>                           end of the run
// Output (stdout, binary): per panel flush event
//   u32 t_ms, u8 panel_mask(bit0 eyeL, bit1 eyeR, bit2 mouth), then 1024 bytes
//   for every panel in the mask (visual orientation, 128x64 bits, row-major MSB first).
// Stats go to stderr as JSON.
//
// The loop below mirrors faceTick() in face.h: frame gap, mouth flushed first,
// a panel is only "sent" when its picture changed, and each send costs I2C
// time (I2C_MS_PER_PANEL). Draw time on the PC is measured but is not an ESP32 figure.
#include <Arduino.h>
#include <Adafruit_GFX.h>
#include <chrono>
#include <cstdio>
#include <iostream>
#include <sstream>
#include <vector>
#include "face_anim.h"

#ifndef I2C_MS_PER_PANEL
#define I2C_MS_PER_PANEL 26.0   // 1024 data bytes + 64 address/control bytes at 400 kHz
#endif
#ifndef LOOP_DELAY_MS
#define LOOP_DELAY_MS 4
#endif

struct Cmd { uint32_t t; char kind; std::string mood; bool job; uint32_t d, dt; std::vector<int> o, w; };

static std::vector<int> csv(const std::string &s) {
  std::vector<int> v; std::stringstream ss(s); std::string x;
  while (std::getline(ss, x, ',')) if (!x.empty()) v.push_back(atoi(x.c_str()));
  return v;
}

static void pack(GFXcanvas1 &c, uint8_t *out) {   // visual orientation (rotation applied)
  memset(out, 0, 1024);
  for (int y = 0; y < OLED_H; y++)
    for (int x = 0; x < OLED_W; x++)
      if (c.getPixel(x, y)) out[y * 16 + x / 8] |= (uint8_t)(0x80 >> (x & 7));
}

int main() {
  std::vector<Cmd> cmds;
  std::string line; uint32_t endT = 5000;
  while (std::getline(std::cin, line)) {
    std::stringstream ss(line); Cmd c{}; ss >> c.kind >> c.t;
    if (c.kind == 'M') { std::string j; ss >> c.mood; if (ss >> j) c.job = (j == "job" || j == "1"); }
    else if (c.kind == 'E') { std::string o, w; ss >> c.d >> c.dt >> o >> w; c.o = csv(o); c.w = csv(w); }
    else if (c.kind == 'X') endT = c.t;
    cmds.push_back(c);
  }

  GFXcanvas1 eyeL(OLED_W, OLED_H), eyeR(OLED_W, OLED_H), mouth(OLED_W, OLED_H);
  eyeL.setRotation(OLED_ROT_EYE_L); eyeR.setRotation(OLED_ROT_EYE_R); mouth.setRotation(OLED_ROT_MOUTH);
  GFXcanvas1 *panels[3] = {&eyeL, &eyeR, &mouth};
  uint8_t last[3][1024]; bool valid[3] = {false, false, false};

  ElonFace face; FlushGate gate; uint32_t now = 0, frameAt = 0; size_t ci = 0;
  face.begin(12345, 0);
  uint32_t frames = 0, flushEye = 0, flushMouth = 0, maxLoopMs = 0; double drawUsSum = 0, drawUsMax = 0;
  double busyMs = 0;
  uint32_t srcCount[3] = {0, 0, 0}, pushedOk = 0, pushedDrop = 0;

  while (now <= endT) {
    uint32_t loopStart = now;
    while (ci < cmds.size() && cmds[ci].t <= now) {          // serial input, read at the top of loop()
      const Cmd &c = cmds[ci++];
      if (c.kind == 'M') { FaceMood m; if (parseMood(c.mood.c_str(), m)) { face.setMood(m, c.job, now); frameAt = 0; } }
      else if (c.kind == 'E') for (size_t i = 0; i < c.o.size(); i++) {
        bool ok = face.mouthPush(now + c.d + (uint32_t)i * c.dt, (uint8_t)c.o[i], (uint8_t)(i < c.w.size() ? c.w[i] : 50));
        ok ? pushedOk++ : pushedDrop++;
      }
      else if (c.kind == 'S') face.mouthStop();
    }
    uint32_t cost = LOOP_DELAY_MS;
    if ((uint32_t)(now - frameAt) >= FACE_FRAME_MS) {
      frameAt = now;
      auto t0 = std::chrono::steady_clock::now();
      face.tick(now);
      for (auto *p : panels) p->fillScreen(0);
      face.drawMouth(mouth, now); face.drawEye(eyeL, true, now); face.drawEye(eyeR, false, now);
      double us = std::chrono::duration<double, std::micro>(std::chrono::steady_clock::now() - t0).count();
      drawUsSum += us; if (us > drawUsMax) drawUsMax = us;
      uint8_t cur[3][1024]; uint8_t mask = 0; double i2c = 0;
      for (int i = 0; i < 3; i++) {
        pack(*panels[i], cur[i]);
        // mouth is slot 2 here but is flushed first on the real board, as in face.h
      }
      const int order[3] = {2, 0, 1};
      for (int k = 0; k < 3; k++) {
        int i = order[k];
        const uint32_t tNow = now + (uint32_t)(i2c + 0.5);   // time when this panel's turn comes
        if (valid[i] && !gate.ready((FacePanel)i, tNow, face.mouthBusy())) continue;
        if (!valid[i] || memcmp(cur[i], last[i], 1024)) {
          mask |= 1 << i; i2c += I2C_MS_PER_PANEL; memcpy(last[i], cur[i], 1024); valid[i] = true;
          gate.mark((FacePanel)i, tNow);
        }
      }
      if (mask & 4) flushMouth++;
      if (mask & 3) flushEye++;
      frames++; srcCount[face.mouthSrc]++;
      cost += (uint32_t)(i2c + 0.5);
      busyMs += i2c;
      if (mask) {                        // the picture is on the glass when the flush ends
        uint32_t tt = now + (uint32_t)(i2c + 0.5);
        fwrite(&tt, 4, 1, stdout); fwrite(&mask, 1, 1, stdout);
        for (int i = 0; i < 3; i++) if (mask & (1 << i)) fwrite(cur[i], 1, 1024, stdout);
      }
    }
    now += cost;
    if (cost > maxLoopMs) maxLoopMs = cost;
    (void)loopStart;
  }
  double secs = endT / 1000.0;
  fprintf(stderr,
          "{\"sim_s\":%.1f,\"frames\":%u,\"fps\":%.1f,\"eye_flush_s\":%.2f,\"mouth_flush_s\":%.2f,"
          "\"i2c_busy_pct\":%.1f,\"max_loop_ms\":%u,\"host_draw_us_avg\":%.0f,\"host_draw_us_max\":%.0f,"
          "\"mouth_src_frames\":[%u,%u,%u],\"env_pushed\":%u,\"env_dropped\":%u}\n",
          secs, frames, frames / secs, flushEye / secs, flushMouth / secs, 100.0 * busyMs / endT, maxLoopMs,
          frames ? drawUsSum / frames : 0, drawUsMax, srcCount[0], srcCount[1], srcCount[2], pushedOk, pushedDrop);
  return 0;
}
