// Host preview of the Elon Man 1.5 LCD face. Builds the real face_anim.h and
// face_draw.h against a stub canvas, runs the engine on a fake clock and writes
// raw RGB565 frames: eyeL 240x240, eyeR 240x240, mouth 320x172.
// stdin lines:  M <t> <mood> [job]  |  E <t> <d> <dt> <o,o,..> <w,..>  |  F <t> <name>  (dump a frame)
// Output files: <outdir>/<name>_{L,R,M}.565 ; stats on stdout.
#include <Arduino.h>
#include <Arduino_GFX_Library.h>
#include <cstdio>
#include <iostream>
#include <sstream>
#include <string>
#include <vector>
#include "face_draw.h"

static std::vector<int> csv(const std::string &s) { std::vector<int> v; std::stringstream ss(s); std::string x; while (std::getline(ss, x, ',')) if (!x.empty()) v.push_back(atoi(x.c_str())); return v; }
static void dump(const Arduino_GFX &g, const std::string &p) { FILE *f = fopen(p.c_str(), "wb"); fwrite(g.fb.data(), 2, g.fb.size(), f); fclose(f); }

int main(int argc, char **argv) {
  std::string out = argc > 1 ? argv[1] : "/tmp";
  Arduino_GFX L(240, 240), R(240, 240), M(320, 172);
  gFace.begin(12345, 0);
  uint32_t now = 0; std::string line; long clipE = 0, clipM = 0;
  while (std::getline(std::cin, line)) {
    std::stringstream ss(line); char k; uint32_t t; ss >> k >> t;
    for (; now < t; now += 15) gFace.tick(now);   // FACE_FRAME_MS-ish steps
    gFace.tick(now);
    if (k == 'M') { std::string m, j; ss >> m; ss >> j; FaceMood fm; if (parseMood(m.c_str(), fm)) gFace.setMood(fm, j == "job", now); }
    else if (k == 'E') { uint32_t d, dt; std::string o, w; ss >> d >> dt >> o >> w; auto vo = csv(o), vw = csv(w);
      for (size_t i = 0; i < vo.size(); i++) gFace.mouthPush(now + d + i * dt, vo[i], i < vw.size() ? vw[i] : 50); }
    else if (k == 'F') { std::string name; ss >> name;
      gBlPct = gFace.mood == FACE_SLEEP ? STANDBY_BACKLIGHT_PCT : BACKLIGHT_PCT;
      L.clip = R.clip = M.clip = 0;
      drawEye(&L, true, now); drawEye(&R, false, now); drawMouth(&M, 320, 172, now);
      clipE += L.clip + R.clip; clipM += M.clip;
      long outside = 0; for (int y = 0; y < 240; y++) for (int x = 0; x < 240; x++) { int dx = x - 120, dy = y - 120; if (dx * dx + dy * dy > 120 * 120 && (L.fb[y * 240 + x] || R.fb[y * 240 + x])) outside++; }
      long lit = 0; for (auto c : M.fb) if (c) lit++;
      printf("%s mood=%s clipEye=%ld clipMouth=%ld eyeOutsideGlass=%ld mouthLit=%ld\n", name.c_str(), moodName(gFace.mood), L.clip + R.clip, M.clip, outside, lit);
      dump(L, out + "/" + name + "_L.565"); dump(R, out + "/" + name + "_R.565"); dump(M, out + "/" + name + "_M.565"); }
  }
  printf("TOTAL clipEye=%ld clipMouth=%ld\n", clipE, clipM);
  return 0;
}
