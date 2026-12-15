#pragma once
// Elon Man 1.5 face (FW 0.3.1-face15).
//   2x GC9A01 1.28in round 240x240 = eyes, 1x ST7789 1.47in 172x320 = mouth
//   (landscape 320x172). One shared SPI bus, one CS per panel, shared DC and RST.
// Expressions, blinks, saccades, idle look-around, error face and the mouth
// envelope come from face_anim.h (the FW 0.2.0 engine). This file scales its
// OLED-unit numbers to the LCDs, draws into one PSRAM canvas per panel, and
// sends only the rows that changed since the last push.
// LCDs do not burn in: no pixel shift, no display off. In "sleep" (standby) the
// mouth backlight PWM drops to STANDBY_BACKLIGHT_PCT; the 7-pin eyes have no BLK
// pin, so their colours are dimmed by the same ratio instead.
//
// Face API used by elonman_body.ino:
//   faceBegin, faceSet(name, job), faceTick, faceMoodName, faceMouthPush,
//   faceMouthStop, faceEnvLive, faceMouthLevel, faceMouthSrc, faceStats, faceOk.

#include <Arduino.h>
#include <Arduino_GFX_Library.h>
#include <esp_heap_caps.h>
#include "config.h"
#include "face_mood.h"
#include "face_anim.h"
#include "face_draw.h"

struct FacePanelHw {
  Arduino_ESP32SPI *bus = nullptr;
  Arduino_TFT *tft = nullptr;
  Arduino_Canvas *cv = nullptr;
  uint16_t *prev = nullptr;   // last picture sent, for the row diff
  int16_t w = 0, h = 0;
  bool ok = false, valid = false;
  const char *err = nullptr;   // why begin failed (null = ok)
};

struct FaceStatsT {
  uint32_t frames = 0, flushEye = 0, flushMouth = 0;  // since the last 2 s window
  uint32_t eyeUs = 0, mouthUs = 0, drawUs = 0;        // moving averages
  uint32_t eyeRows = 0, mouthRows = 0;                // rows sent in the last push
  uint32_t winAt = 0;
  float fps = 0, eyeFlushPerS = 0, mouthFlushPerS = 0;
};

static FacePanelHw gP[3];
static FlushGate gGate;
static FaceStatsT gStats;
static bool gFaceOk = false;
static uint32_t gFrameAt = 0;
static float gBlTarget = BACKLIGHT_PCT;
static bool gBlInv = BL_ACTIVE_LOW;            // runtime polarity, {"cmd":"bl","inv":0|1}
static void (*gFaceYield)() = nullptr;          // called between SPI chunks (servo stepping)
static inline void faceYieldNow() { if (gFaceYield) gFaceYield(); }
static uint32_t gBlAt = 0;

// ------------------------------------------------------------------ backlight
static void blWritePin(int pin, float pct) {
  if (pin < 0) return;
  const uint32_t maxd = (1u << BL_PWM_BITS) - 1u;
  if (pct < 0) pct = 0;
  if (pct > 100) pct = 100;
  uint32_t d = (uint32_t)(pct * (float)maxd / 100.f + 0.5f);
  if (gBlInv) d = maxd - d;
  ledcWrite(pin, d);
}

static void blBegin() {
  for (int pin : {PIN_BL_MOUTH, PIN_BL_EYES}) {
    if (pin < 0) continue;
    if (!ledcAttach(pin, BL_PWM_HZ, BL_PWM_BITS)) {
      Serial.printf("backlight ledcAttach failed on GPIO %d\n", pin);
      pinMode(pin, OUTPUT);
      digitalWrite(pin, gBlInv ? LOW : HIGH);  // at least keep it lit
      continue;
    }
    blWritePin(pin, gBlPct);
  }
}

static void blTick(uint32_t now) {
  gBlTarget = (gFace.mood == FACE_SLEEP) ? STANDBY_BACKLIGHT_PCT : BACKLIGHT_PCT;
  const float dt = (float)(uint32_t)(now - gBlAt);
  gBlAt = now;
  if (gBlPct == gBlTarget) return;
  const float step = (float)(BACKLIGHT_PCT > STANDBY_BACKLIGHT_PCT ? BACKLIGHT_PCT - STANDBY_BACKLIGHT_PCT : 1) *
                     dt / (float)(BL_FADE_MS > 0 ? BL_FADE_MS : 1);
  if (gBlPct < gBlTarget) gBlPct = (gBlPct + step > gBlTarget) ? gBlTarget : gBlPct + step;
  else gBlPct = (gBlPct - step < gBlTarget) ? gBlTarget : gBlPct - step;
  blWritePin(PIN_BL_MOUTH, gBlPct);
  blWritePin(PIN_BL_EYES, gBlPct);
}

// ------------------------------------------------------------------ push
// Send only the rows that differ from the last push. Runs closer than 6 rows
// are merged so one address window covers them.
static bool pushChanged(FacePanelHw &p, uint32_t &avgUs, uint32_t &rowsOut) {
  uint16_t *cur = p.cv->getFramebuffer();
  const int W = p.w, H = p.h;
  const size_t rowB = (size_t)W * 2;
  const uint32_t t = micros();
  uint32_t rows = 0;
  int y = 0;
  while (y < H) {
    if (p.valid && !memcmp(cur + y * W, p.prev + y * W, rowB)) { y++; continue; }
    const int y0 = y;
    int gap = 0, yEnd = y + 1;
    for (y = y + 1; y < H; y++) {
      if (!p.valid || memcmp(cur + y * W, p.prev + y * W, rowB)) { yEnd = y + 1; gap = 0; }
      else if (++gap >= 6) break;
    }
    const int n = yEnd - y0;
    for (int c = 0; c < n; c += FACE_PUSH_ROWS) {   // chunks, servos stepped in between
      const int cn = (n - c) < FACE_PUSH_ROWS ? (n - c) : FACE_PUSH_ROWS;
      p.tft->draw16bitRGBBitmap(0, y0 + c, cur + (y0 + c) * W, W, cn);
      faceYieldNow();
    }
    memcpy(p.prev + y0 * W, cur + y0 * W, rowB * n);
    rows += n;
    y = yEnd;
  }
  if (!rows) { rowsOut = 0; return false; }
  p.valid = true;
  const uint32_t us = micros() - t;
  avgUs = avgUs ? (avgUs * 7 + us) / 8 : us;
  rowsOut = rows;
  return true;
}

// ------------------------------------------------------------------ setup
static void panelFree(FacePanelHw &p) {
  delete p.cv;            // frees the canvas frame buffer
  p.cv = nullptr;
  if (p.prev) free(p.prev);
  p.prev = nullptr;
  delete p.tft;
  p.tft = nullptr;
  // p.bus is kept: Arduino_ESP32SPI has no virtual destructor, and it is only a few bytes.
  p.ok = p.valid = false;
}

// Note: the panels are write-only (no MISO), so a missing or miswired panel
// cannot be detected here. Only bus and memory failures show up.
static bool panelBegin(FacePanelHw &p, int cs, bool mouth) {
  p.err = nullptr;
  p.bus = new Arduino_ESP32SPI(PIN_TFT_DC, cs, PIN_TFT_SCK, PIN_TFT_MOSI, GFX_NOT_DEFINED, FSPI);
  if (mouth) {
    p.tft = new Arduino_ST7789(p.bus, GFX_NOT_DEFINED, MOUTH_ROT, MOUTH_IPS, 172, 320,
                               MOUTH_COL_OFFSET, MOUTH_ROW_OFFSET, MOUTH_COL_OFFSET, MOUTH_ROW_OFFSET);
  } else {
    p.tft = new Arduino_GC9A01(p.bus, GFX_NOT_DEFINED, cs == PIN_CS_EYE_L ? EYE_ROT_L : EYE_ROT_R, EYE_IPS);
  }
  if (!p.tft->begin(FACE_SPI_HZ)) { panelFree(p); p.err = "spi_begin"; return false; }
  p.tft->fillScreen(C_BG);
  p.w = p.tft->width();
  p.h = p.tft->height();
  p.cv = new Arduino_Canvas(p.w, p.h, p.tft);
  if (!p.cv->begin(GFX_SKIP_OUTPUT_BEGIN)) { panelFree(p); p.err = "no_mem_canvas"; return false; }  // PSRAM when > 4 KB
  const size_t bytes = (size_t)p.w * p.h * 2;
  p.prev = (uint16_t *)heap_caps_malloc(bytes, MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);
  if (!p.prev) p.prev = (uint16_t *)malloc(bytes);
  if (!p.prev) { panelFree(p); p.err = "no_mem_prev"; return false; }
  p.valid = false;
  p.ok = true;
  return true;
}

inline void faceBegin() {
  // All CS high first, so no panel listens while another one is set up.
  for (int cs : {PIN_CS_EYE_L, PIN_CS_EYE_R, PIN_CS_MOUTH}) { pinMode(cs, OUTPUT); digitalWrite(cs, HIGH); }
  // One hardware reset for the three panels (shared RST), before any init.
  pinMode(PIN_TFT_RST, OUTPUT);
  digitalWrite(PIN_TFT_RST, HIGH); delay(5);
  digitalWrite(PIN_TFT_RST, LOW);  delay(20);
  digitalWrite(PIN_TFT_RST, HIGH); delay(150);
  blBegin();
  const bool okL = panelBegin(gP[PANEL_EYE_L], PIN_CS_EYE_L, false);
  const bool okR = panelBegin(gP[PANEL_EYE_R], PIN_CS_EYE_R, false);
  const bool okM = panelBegin(gP[PANEL_MOUTH], PIN_CS_MOUTH, true);
  gFaceOk = okL && okR && okM;
  if (!gFaceOk) {
    Serial.printf("face begin L=%s R=%s M=%s psram=%u free_psram=%u (PSRAM must be OPI enabled)\n",
                  okL ? "ok" : gP[PANEL_EYE_L].err, okR ? "ok" : gP[PANEL_EYE_R].err, okM ? "ok" : gP[PANEL_MOUTH].err,
                  (unsigned)ESP.getPsramSize(), (unsigned)ESP.getFreePsram());
  }
  gFace.begin(esp_random(), millis());
  gBlAt = millis();
}

inline bool faceSet(const char *name, bool job = false) {
  FaceMood m;
  if (!parseMood(name, m)) return false;
  gFace.setMood(m, job, millis());
  gFrameAt = 0;  // redraw on the next pass, do not wait out the frame gap
  return true;
}

inline const char *faceMoodName() { return moodName(gFace.mood); }
// Mouth envelope from the PC. delayMs = how long from now until this sample shows.
inline bool faceMouthPush(uint32_t delayMs, uint8_t open, uint8_t spread) {
  return gFace.mouthPush(millis() + delayMs, open, spread);
}
inline void faceMouthStop() { gFace.mouthStop(); }
inline bool faceEnvLive() { return gFace.envLive(); }
inline float faceMouthLevel() { return gFace.mouthOpen; }
inline uint8_t faceMouthSrc() { return gFace.mouthSrc; }
inline const FaceStatsT &faceStats() { return gStats; }
inline bool faceOk() { return gFaceOk; }
inline uint8_t faceBacklightPct() { return (uint8_t)(gBlPct + 0.5f); }
// Per-panel begin result for ping: null when ok, else a short reason.
inline const char *facePanelErr(uint8_t i) { return i < 3 ? gP[i].err : "bad_panel"; }
inline bool faceBlInvert() { return gBlInv; }
inline void faceSetBlInvert(bool inv) {   // RAM only, back to BL_ACTIVE_LOW on reboot
  gBlInv = inv;
  blWritePin(PIN_BL_MOUTH, gBlPct);
  blWritePin(PIN_BL_EYES, gBlPct);
}
// Called between SPI chunks and between panels, e.g. to step the head servos.
inline void faceSetYield(void (*fn)()) { gFaceYield = fn; }

inline void faceTick() {
  const uint32_t now = millis();
  blTick(now);
  if (!gP[0].ok && !gP[1].ok && !gP[2].ok) return;   // no panel at all: nothing to draw
  if ((uint32_t)(now - gFrameAt) < FACE_FRAME_MS) return;
  gFrameAt = now;
  gFace.tick(now);
  const bool busy = gFace.mouthBusy();
  uint32_t drawUs = 0;

  // A panel is drawn and compared only when its gate is open, and the gate is
  // marked after every draw, pushed or not, so a still face costs one draw and
  // one compare per gap instead of one per loop pass.
  // Mouth first: it is the part the ear compares against.
  FacePanelHw &m = gP[PANEL_MOUTH];
  if (m.ok && (!m.valid || gGate.ready(PANEL_MOUTH, millis(), busy))) {
    const uint32_t t = micros();
    drawMouth(m.cv, m.w, m.h, now);
    drawUs += micros() - t;
    if (pushChanged(m, gStats.mouthUs, gStats.mouthRows)) gStats.flushMouth++;
    gGate.mark(PANEL_MOUTH, millis());
    faceYieldNow();
  }
  bool eyePushed = false;
  for (uint8_t i = PANEL_EYE_L; i <= PANEL_EYE_R; i++) {
    FacePanelHw &e = gP[i];
    if (!e.ok) continue;
    if (e.valid && !gGate.ready((FacePanel)i, millis(), busy)) continue;
    const uint32_t t = micros();
    drawEye(e.cv, i == PANEL_EYE_L, now);
    drawUs += micros() - t;
    if (pushChanged(e, gStats.eyeUs, gStats.eyeRows)) eyePushed = true;
    gGate.mark((FacePanel)i, millis());
    faceYieldNow();
  }
  if (eyePushed) gStats.flushEye++;
  if (drawUs) gStats.drawUs = gStats.drawUs ? (gStats.drawUs * 7 + drawUs) / 8 : drawUs;
  gStats.frames++;
  if ((uint32_t)(now - gStats.winAt) >= 2000) {
    const float s = (float)(now - gStats.winAt) / 1000.f;
    gStats.fps = gStats.frames / s;
    gStats.eyeFlushPerS = gStats.flushEye / s;
    gStats.mouthFlushPerS = gStats.flushMouth / s;
    gStats.frames = gStats.flushEye = gStats.flushMouth = 0;
    gStats.winAt = now;
  }
}
