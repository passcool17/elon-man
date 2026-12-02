#pragma once
// Face API used by elonman_body.ino:
//   faceBegin, faceSet(name, job), faceTick, faceMoodName,
//   faceMouthPush, faceMouthStop, faceEnvLive, faceMouthLevel (+ faceStats on OLED3).
// FACE_KIND in config.h selects the hardware:
//   FACE_OLED3  three SSD1306s, expressions + mouth sync from face_anim.h (default)
//   FACE_OLED4  four SSD1306s, the older simple animation (kept as an option)
//   FACE_GC9A01 original round colour panel, the older simple animation

#include <Arduino.h>
#include "config.h"
#include "face_mood.h"

#if FACE_KIND == FACE_OLED3

#include <Wire.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>
#include "face_anim.h"

// If a panel is blank or has a 2-column shift, it is likely SH1106, not SSD1306.
// Swap the constructor (Adafruit_SH1106G / U8g2 SH1106) and keep these addresses.
static Adafruit_SSD1306 eyeL(OLED_W, OLED_H, &Wire, -1);
static Adafruit_SSD1306 eyeR(OLED_W, OLED_H, &Wire, -1);
static Adafruit_SSD1306 mouth(OLED_W, OLED_H, &Wire1, -1);
static ElonFace gFace;
static bool gFaceOk = false;
static uint32_t gFrameAt = 0;

// A panel is sent over I2C only when its picture changed since the last send.
// One 128x64 frame is ~25 ms at 400 kHz, so a still face costs no bus time and
// a talking mouth (own bus) can run at ~30 fps.
static uint8_t gLast[3][OLED_W * OLED_H / 8];
static bool gLastValid[3] = {false, false, false};

struct FaceStatsT {
  uint32_t frames = 0, flushEye = 0, flushMouth = 0;  // since the last 2 s window
  uint32_t eyeUs = 0, mouthUs = 0, drawUs = 0;        // moving averages
  uint32_t winAt = 0;
  float fps = 0, eyeFlushPerS = 0, mouthFlushPerS = 0;
};
static FaceStatsT gStats;

static FlushGate gGate;

static bool flushIfChanged(Adafruit_SSD1306 &d, FacePanel slot, uint32_t &avgUs) {
  const uint32_t now = millis();  // re-read: the earlier panel's flush took time
  if (gLastValid[slot] && !gGate.ready(slot, now, gFace.mouthBusy())) return false;
  uint8_t *buf = d.getBuffer();
  if (gLastValid[slot] && !memcmp(buf, gLast[slot], sizeof(gLast[slot]))) return false;
  const uint32_t t = micros();
  d.display();
  const uint32_t us = micros() - t;
  memcpy(gLast[slot], buf, sizeof(gLast[slot]));
  gLastValid[slot] = true;
  gGate.mark(slot, now);
  avgUs = avgUs ? (avgUs * 7 + us) / 8 : us;
  return true;
}

inline void faceBegin() {
  Wire.begin(OLED_I2C0_SDA, OLED_I2C0_SCL, OLED_I2C_HZ);
  Wire1.begin(OLED_I2C1_SDA, OLED_I2C1_SCL, OLED_I2C_HZ);
  bool okL = eyeL.begin(SSD1306_SWITCHCAPVCC, OLED_ADDR_EYE_L);
  bool okR = eyeR.begin(SSD1306_SWITCHCAPVCC, OLED_ADDR_EYE_R);
  bool okM = mouth.begin(SSD1306_SWITCHCAPVCC, OLED_ADDR_MOUTH);
  gFaceOk = okL && okR && okM;
  if (!gFaceOk) {
    Serial.printf("oled begin L=%d R=%d M=%d (check 0x3C/0x3D jumper and wiring)\n", okL, okR, okM);
  }
  eyeL.setRotation(OLED_ROT_EYE_L);
  eyeR.setRotation(OLED_ROT_EYE_R);
  mouth.setRotation(OLED_ROT_MOUTH);
  eyeL.invertDisplay(false);
  eyeR.invertDisplay(false);
  mouth.invertDisplay(false);
  gFace.begin(esp_random(), millis());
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
inline const FaceStatsT &faceStats() { return gStats; }
inline uint8_t faceMouthSrc() { return gFace.mouthSrc; }

inline void faceTick() {
  if (!gFaceOk) return;
  const uint32_t now = millis();
  if ((uint32_t)(now - gFrameAt) < FACE_FRAME_MS) return;
  gFrameAt = now;

  const uint32_t t0 = micros();
  gFace.tick(now);
  mouth.clearDisplay();
  gFace.drawMouth(mouth, now);
  eyeL.clearDisplay();
  gFace.drawEye(eyeL, true, now);
  eyeR.clearDisplay();
  gFace.drawEye(eyeR, false, now);
  const uint32_t drawUs = micros() - t0;
  gStats.drawUs = gStats.drawUs ? (gStats.drawUs * 7 + drawUs) / 8 : drawUs;

  // Mouth first: it is the part the ear compares against.
  if (flushIfChanged(mouth, PANEL_MOUTH, gStats.mouthUs)) gStats.flushMouth++;
  const bool a = flushIfChanged(eyeL, PANEL_EYE_L, gStats.eyeUs);
  const bool b = flushIfChanged(eyeR, PANEL_EYE_R, gStats.eyeUs);
  if (a || b) gStats.flushEye++;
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

#elif FACE_KIND == FACE_OLED4

static FaceMood gMood = FACE_SLEEP;
static uint32_t gMoodAt = 0;

#include <Wire.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>
#include <string.h>

// If a panel is blank or has a 2-column shift, it is likely SH1106, not SSD1306.
// Swap the constructor (Adafruit_SH1106G / U8g2 SH1106) and keep these addresses.

static Adafruit_SSD1306 eyeL(OLED_W, OLED_H, &Wire, -1);
static Adafruit_SSD1306 eyeR(OLED_W, OLED_H, &Wire, -1);
static Adafruit_SSD1306 mouthL(OLED_W, OLED_H, &Wire1, -1);
static Adafruit_SSD1306 mouthR(OLED_W, OLED_H, &Wire1, -1);
static GFXcanvas1 mouthCanvas(OLED_MOUTH_W, OLED_H);
static bool gFaceOk = false;
static uint8_t gBlink = 0;   // 0 open, 1 closing, 2 closed, 3 opening
static uint32_t gAnimAt = 0;
static uint8_t gTalkFrame = 0;

static void drawOneEye(Adafruit_SSD1306 &d, int lookY, uint8_t lid) {
  d.clearDisplay();
  const int cx = OLED_W / 2;
  const int cy = OLED_H / 2 + lookY;
  const bool invert = (gMood == FACE_ALERT);
  d.invertDisplay(invert);

  if (gMood == FACE_SLEEP || lid >= 2) {
    d.fillRoundRect(cx - 28, cy - 2, 56, 4, 1, SSD1306_WHITE);
  } else if (gMood == FACE_HAPPY) {
    d.drawLine(cx - 26, cy + 2, cx - 10, cy - 8, SSD1306_WHITE);
    d.drawLine(cx - 10, cy - 8, cx + 6, cy + 2, SSD1306_WHITE);
    d.drawLine(cx - 24, cy + 3, cx - 10, cy - 6, SSD1306_WHITE);
    d.drawLine(cx - 10, cy - 6, cx + 4, cy + 3, SSD1306_WHITE);
    d.drawLine(cx + 8, cy + 2, cx + 24, cy + 2, SSD1306_WHITE);
  } else {
    int eh = (gMood == FACE_LISTEN) ? 36 : 28;
    if (lid == 1 || lid == 3) eh = 8;
    int ew = (gMood == FACE_LISTEN) ? 44 : 40;
    d.fillRoundRect(cx - ew / 2, cy - eh / 2, ew, eh, eh / 2, SSD1306_WHITE);
    int iris = (gMood == FACE_LISTEN) ? 10 : 8;
    d.fillCircle(cx, cy, iris, SSD1306_BLACK);
    d.fillCircle(cx - 2, cy - 2, 2, SSD1306_WHITE);
  }
}

// Split a 256x64 1-bit canvas into the two 128x64 mouth panels.
// Adafruit_GFX and Adafruit_SSD1306 use the same packed row layout.
// Copy 128x64 GFX packing (16 bytes/row, MSB = left). rot 0 = as-is, rot 2 = 180°.
// FACE_OLED4 draws on an unrotated 256x64 canvas then blits, so rotation must
// happen here (setRotation does not affect a raw getBuffer() copy). Each half
// is rotated on its own so the seam stays in the middle.
static void copy128x64(uint8_t *dst, const uint8_t *src, uint8_t rot) {
  if (rot != 2) {
    memcpy(dst, src, 1024);
    return;
  }
  memset(dst, 0, 1024);
  for (int y = 0; y < OLED_H; y++) {
    for (int x = 0; x < OLED_W; x++) {
      if (src[y * 16 + (x / 8)] & (uint8_t)(0x80 >> (x & 7))) {
        int dx = (OLED_W - 1) - x;
        int dy = (OLED_H - 1) - y;
        dst[dy * 16 + (dx / 8)] |= (uint8_t)(0x80 >> (dx & 7));
      }
    }
  }
}

static void blitMouthHalves() {
  const uint8_t *src = mouthCanvas.getBuffer();
  uint8_t leftSrc[1024], rightSrc[1024];
  for (int y = 0; y < OLED_H; y++) {
    memcpy(leftSrc + y * 16, src + y * 32, 16);
    memcpy(rightSrc + y * 16, src + y * 32 + 16, 16);
  }
  copy128x64(mouthL.getBuffer(), leftSrc, OLED_ROT_MOUTH_L);
  copy128x64(mouthR.getBuffer(), rightSrc, OLED_ROT_MOUTH_R);
}

static void drawMouth() {
  mouthCanvas.fillScreen(SSD1306_BLACK);
  const int cx = OLED_MOUTH_W / 2;
  const int cy = OLED_H / 2;
  const bool invert = (gMood == FACE_ALERT);
  mouthL.invertDisplay(invert);
  mouthR.invertDisplay(invert);

  if (gMood == FACE_SLEEP) {
    mouthCanvas.setTextColor(SSD1306_WHITE);
    mouthCanvas.setTextSize(3);
    mouthCanvas.setCursor(cx - 8, cy - 12);
    mouthCanvas.print("z");
  } else if (gMood == FACE_THINK) {
    uint32_t phase = (millis() - gMoodAt) / 280;
    for (int i = 0; i < 3; i++) {
      int r = ((phase % 3) == (uint32_t)i) ? 6 : 3;
      mouthCanvas.fillCircle(cx - 44 + i * 44, cy, r, SSD1306_WHITE);
    }
  } else if (gMood == FACE_TALK) {
    int h = 10 + (gTalkFrame % 4) * 8;
    mouthCanvas.fillRoundRect(cx - 70, cy - h / 2, 140, h, 8, SSD1306_WHITE);
  } else if (gMood == FACE_HAPPY) {
    mouthCanvas.fillCircle(cx, cy - 2, 44, SSD1306_WHITE);
    mouthCanvas.fillCircle(cx, cy - 14, 44, SSD1306_BLACK);
    mouthCanvas.fillRect(0, 0, OLED_MOUTH_W, cy - 2, SSD1306_BLACK);
  } else if (gMood == FACE_ALERT) {
    mouthCanvas.fillRoundRect(cx - 72, cy - 12, 144, 24, 6, SSD1306_WHITE);
  } else if (gMood == FACE_LISTEN) {
    mouthCanvas.fillRoundRect(cx - 56, cy - 6, 112, 12, 4, SSD1306_WHITE);
  } else {
    mouthCanvas.fillRoundRect(cx - 52, cy - 3, 104, 6, 2, SSD1306_WHITE);
  }
  blitMouthHalves();
}

static void flushFace() {
  eyeL.display();
  eyeR.display();
  mouthL.display();
  mouthR.display();
}

static void drawFace() {
  if (!gFaceOk) return;
  int lookY = (gMood == FACE_THINK) ? -8 : 0;
  uint8_t lid = (gMood == FACE_SLEEP) ? 2 : gBlink;
  drawOneEye(eyeL, lookY, lid);
  drawOneEye(eyeR, lookY, lid);
  drawMouth();
  flushFace();
}
inline void faceBegin() {
  Wire.begin(OLED_I2C0_SDA, OLED_I2C0_SCL, OLED_I2C_HZ);
  Wire1.begin(OLED_I2C1_SDA, OLED_I2C1_SCL, OLED_I2C_HZ);
  bool okL = eyeL.begin(SSD1306_SWITCHCAPVCC, OLED_ADDR_EYE_L);
  bool okR = eyeR.begin(SSD1306_SWITCHCAPVCC, OLED_ADDR_EYE_R);
  bool okMl = mouthL.begin(SSD1306_SWITCHCAPVCC, OLED_ADDR_MOUTH);
  bool okMr = mouthR.begin(SSD1306_SWITCHCAPVCC, OLED_ADDR_MOUTH_R);
  gFaceOk = okL && okR && okMl && okMr;
  if (!gFaceOk) {
    Serial.printf("oled begin eyeL=%d eyeR=%d mouthL=%d mouthR=%d (check 0x3C/0x3D jumpers)\n",
                  okL, okR, okMl, okMr);
  }
  mouthL.setRotation(OLED_ROT_MOUTH_L);
  mouthR.setRotation(OLED_ROT_MOUTH_R);
  eyeL.setRotation(OLED_ROT_EYE_L);
  eyeR.setRotation(OLED_ROT_EYE_R);
  gMoodAt = millis();
  drawFace();
}

inline bool faceSet(const char *name, bool = false) {
  FaceMood m;
  if (!parseMood(name, m)) return false;
  gMood = m;
  gMoodAt = millis();
  gBlink = 0;
  gTalkFrame = 0;
  gAnimAt = millis();
  drawFace();
  return true;
}

inline const char *faceMoodName() { return moodName(gMood); }

inline void faceTick() {
  if (!gFaceOk) return;
  uint32_t now = millis();
  if (gMood != FACE_SLEEP && now - gAnimAt > 140) {
    gAnimAt = now;
    if (gMood == FACE_IDLE || gMood == FACE_LISTEN || gMood == FACE_HAPPY) {
      gBlink = (gBlink + 1) & 3;
    } else {
      gBlink = 0;
    }
    if (gMood == FACE_TALK) gTalkFrame++;
    drawFace();
  } else if (gMood == FACE_THINK && now - gAnimAt > 140) {
    gAnimAt = now;
    drawFace();
  }
}

// Older faces have no mouth sync: accept the calls and ignore them.
inline bool faceMouthPush(uint32_t, uint8_t, uint8_t) { return false; }
inline void faceMouthStop() {}
inline bool faceEnvLive() { return false; }
inline float faceMouthLevel() { return 0; }

#else  // FACE_GC9A01

static FaceMood gMood = FACE_SLEEP;
static uint32_t gMoodAt = 0;


#include <Arduino_GFX_Library.h>

static Arduino_DataBus *bus = new Arduino_ESP32SPI(TFT_DC, TFT_CS, TFT_SCK, TFT_MOSI, GFX_NOT_DEFINED);
static Arduino_GFX *gfx = new Arduino_GC9A01(bus, TFT_RST, 0, true);

static uint16_t COL_BG, COL_FACE, COL_EYE, COL_MOUTH, COL_RING, COL_GOLD, COL_ALERT;
static uint8_t gBlink = 0;
static uint32_t gAnimAt = 0;
static uint8_t gTalkFrame = 0;

static void palette() {
  COL_BG    = gfx->color565(8, 10, 16);
  COL_FACE  = gfx->color565(28, 36, 52);
  COL_EYE   = gfx->color565(220, 235, 255);
  COL_MOUTH = gfx->color565(180, 200, 220);
  COL_RING  = gfx->color565(80, 200, 255);
  COL_GOLD  = gfx->color565(230, 190, 80);
  COL_ALERT = gfx->color565(220, 50, 40);
}

static void drawEye(int cx, int cy, int lookX, int lookY) {
  int r = 22;
  if (gMood == FACE_SLEEP || gBlink == 2) {
    gfx->fillCircle(cx, cy, r, COL_FACE);
    gfx->fillRoundRect(cx - 18, cy - 2, 36, 4, 2, COL_EYE);
    return;
  }
  int irisR = (gMood == FACE_LISTEN) ? 10 : 8;
  int lid = (gBlink == 1 || gBlink == 3) ? r / 2 : r;
  gfx->fillCircle(cx, cy, r, COL_FACE);
  gfx->fillCircle(cx, cy, lid, COL_EYE);
  gfx->fillCircle(cx + lookX, cy + lookY, irisR, COL_BG);
  gfx->fillCircle(cx + lookX - 2, cy + lookY - 2, 2, COL_EYE);
}

static void drawMouth() {
  int cx = 120, cy = 168;
  if (gMood == FACE_SLEEP) {
    gfx->setTextColor(COL_MOUTH);
    gfx->setTextSize(3);
    gfx->setCursor(cx - 8, cy - 10);
    gfx->print("z");
  } else if (gMood == FACE_THINK) {
    uint32_t phase = (millis() - gMoodAt) / 280;
    for (int i = 0; i < 3; i++) {
      int r = ((phase % 3) == (uint32_t)i) ? 6 : 3;
      gfx->fillCircle(cx - 22 + i * 22, cy, r, COL_GOLD);
    }
  } else if (gMood == FACE_TALK) {
    int h = 8 + (gTalkFrame % 4) * 6;
    gfx->fillRoundRect(cx - 28, cy - h / 2, 56, h, 8, COL_MOUTH);
  } else if (gMood == FACE_HAPPY) {
    gfx->fillCircle(cx, cy - 4, 22, COL_MOUTH);
    gfx->fillCircle(cx, cy - 10, 22, COL_FACE);
  } else if (gMood == FACE_ALERT) {
    gfx->fillRoundRect(cx - 30, cy - 8, 60, 16, 4, COL_ALERT);
  } else {
    gfx->fillRoundRect(cx - 22, cy - 3, 44, 6, 3, COL_MOUTH);
  }
}

static void drawFace() {
  gfx->fillScreen(COL_BG);
  gfx->fillCircle(120, 120, 100, COL_FACE);
  uint16_t ring = COL_RING;
  if (gMood == FACE_LISTEN) ring = COL_RING;
  else if (gMood == FACE_ALERT) ring = COL_ALERT;
  else if (gMood == FACE_HAPPY) ring = COL_GOLD;
  else ring = gfx->color565(40, 50, 70);
  if (gMood == FACE_LISTEN || gMood == FACE_ALERT || gMood == FACE_HAPPY)
    gfx->drawCircle(120, 120, 108, ring);

  int lookX = 0, lookY = 0;
  if (gMood == FACE_THINK) lookY = -6;

  drawEye(78, 108, lookX, lookY);
  drawEye(162, 108, lookX, lookY);
  drawMouth();
}

inline void faceBegin() {
  if (TFT_BL >= 0) {
    pinMode(TFT_BL, OUTPUT);
    digitalWrite(TFT_BL, HIGH);
  }
  gfx->begin();
  palette();
  gMoodAt = millis();
  drawFace();
}

inline bool faceSet(const char *name, bool = false) {
  FaceMood m;
  if (!parseMood(name, m)) return false;
  gMood = m;
  gMoodAt = millis();
  gBlink = 0;
  gTalkFrame = 0;
  gAnimAt = millis();
  drawFace();
  return true;
}

inline const char *faceMoodName() { return moodName(gMood); }

inline void faceTick() {
  uint32_t now = millis();
  if (gMood != FACE_SLEEP && now - gAnimAt > 140) {
    gAnimAt = now;
    if (gMood == FACE_IDLE || gMood == FACE_LISTEN || gMood == FACE_HAPPY) {
      gBlink = (gBlink + 1) & 3;
    } else {
      gBlink = 0;
    }
    if (gMood == FACE_TALK) gTalkFrame++;
    drawFace();
  } else if (gMood == FACE_THINK && now - gAnimAt > 140) {
    gAnimAt = now;
    drawFace();
  }
}


// Older faces have no mouth sync: accept the calls and ignore them.
inline bool faceMouthPush(uint32_t, uint8_t, uint8_t) { return false; }
inline void faceMouthStop() {}
inline bool faceEnvLive() { return false; }
inline float faceMouthLevel() { return 0; }

#endif
