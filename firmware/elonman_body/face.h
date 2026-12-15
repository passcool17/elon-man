#pragma once
// Face API used by elonman_body.ino: faceBegin, faceSet, faceTick, faceMoodName.
// FACE_KIND in config.h selects three monochrome OLEDs or the original GC9A01.

#include <Arduino.h>
#include "config.h"

enum FaceMood : uint8_t { FACE_SLEEP, FACE_IDLE, FACE_LISTEN, FACE_THINK, FACE_TALK, FACE_HAPPY, FACE_ALERT };

static FaceMood gMood = FACE_SLEEP;
static uint32_t gMoodAt = 0;

static const char *moodName(FaceMood m) {
  switch (m) {
    case FACE_SLEEP:  return "sleep";
    case FACE_IDLE:   return "idle";
    case FACE_LISTEN: return "listen";
    case FACE_THINK:  return "think";
    case FACE_TALK:   return "talk";
    case FACE_HAPPY:  return "happy";
    case FACE_ALERT:  return "alert";
  }
  return "?";
}

static bool parseMood(const char *s, FaceMood &out) {
  if (!strcmp(s, "sleep"))  { out = FACE_SLEEP;  return true; }
  if (!strcmp(s, "idle"))   { out = FACE_IDLE;   return true; }
  if (!strcmp(s, "listen")) { out = FACE_LISTEN; return true; }
  if (!strcmp(s, "think"))  { out = FACE_THINK;  return true; }
  if (!strcmp(s, "talk"))   { out = FACE_TALK;   return true; }
  if (!strcmp(s, "happy"))  { out = FACE_HAPPY;  return true; }
  if (!strcmp(s, "alert"))  { out = FACE_ALERT;  return true; }
  return false;
}

#if FACE_KIND == FACE_OLED3 || FACE_KIND == FACE_OLED4

#include <Wire.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>
#if FACE_KIND == FACE_OLED4
#include <string.h>
#endif

// If a panel is blank or has a 2-column shift, it is likely SH1106, not SSD1306.
// Swap the constructor (Adafruit_SH1106G / U8g2 SH1106) and keep these addresses.

static Adafruit_SSD1306 eyeL(OLED_W, OLED_H, &Wire, -1);
static Adafruit_SSD1306 eyeR(OLED_W, OLED_H, &Wire, -1);
#if FACE_KIND == FACE_OLED4
static Adafruit_SSD1306 mouthL(OLED_W, OLED_H, &Wire1, -1);
static Adafruit_SSD1306 mouthR(OLED_W, OLED_H, &Wire1, -1);
static GFXcanvas1 mouthCanvas(OLED_MOUTH_W, OLED_H);
#else
static Adafruit_SSD1306 mouth(OLED_W, OLED_H, &Wire1, -1);
#endif
static bool gFaceOk = false;
static uint8_t gBlink = 0;   // 0 open, 1 closing, 2 closed, 3 opening
static uint32_t gAnimAt = 0;
static uint8_t gTalkFrame = 0;

#if FACE_KIND == FACE_OLED3
// ---- burn-in protection (config.h OLED_*_AFTER_MS) ----
enum BurnPanel : uint8_t { BURN_NORMAL, BURN_DIM, BURN_OFF };
static bool gBurnArmed = false;       // mood is sleep or idle
static uint32_t gBurnAt = 0;          // millis() when the timer (re)started
static uint8_t gBurnPanel = BURN_NORMAL;
static int8_t gShiftX = 0, gShiftY = 0;
static const int8_t BURN_SHIFT[4][2] = {{0, 0}, {1, 0}, {1, 1}, {0, 1}};

// Each object keeps its own bus and address: eyeL Wire 0x3C, eyeR Wire 0x3D,
// mouth Wire1 0x3C (no mux), so one call per object reaches all 3 panels.
static void oledContrastAll(uint8_t v) {
  eyeL.ssd1306_command(SSD1306_SETCONTRAST);  eyeL.ssd1306_command(v);
  eyeR.ssd1306_command(SSD1306_SETCONTRAST);  eyeR.ssd1306_command(v);
  mouth.ssd1306_command(SSD1306_SETCONTRAST); mouth.ssd1306_command(v);
}
static void oledOnOffAll(uint8_t cmd) {
  eyeL.ssd1306_command(cmd);
  eyeR.ssd1306_command(cmd);
  mouth.ssd1306_command(cmd);
}

// Panel commands only when the panel state changes.
static void burnSetPanel(uint8_t want) {
  if (!gFaceOk || want == gBurnPanel) return;
  if (gBurnPanel == BURN_OFF) oledOnOffAll(SSD1306_DISPLAYON);
  if (want == BURN_OFF) {
    oledOnOffAll(SSD1306_DISPLAYOFF);
  } else {
    oledContrastAll(want == BURN_DIM ? OLED_DIM_CONTRAST : OLED_NORMAL_CONTRAST);
  }
  gBurnPanel = want;
}

// Restart the timer; wake panels and clear the shift now if needed.
// Returns true if the picture must be redrawn (shift was not 0, or panels off).
static bool burnRestart() {
  bool redraw = (gShiftX != 0 || gShiftY != 0 || gBurnPanel == BURN_OFF);
  gShiftX = 0;
  gShiftY = 0;
  burnSetPanel(BURN_NORMAL);
  gBurnArmed = (gMood == FACE_SLEEP || gMood == FACE_IDLE);
  gBurnAt = millis();
  return redraw;
}
#endif

#if FACE_KIND == FACE_OLED3
// Black out pixels outside a window so PETG around the cutout stays dark.
static void maskOutsideWindow(Adafruit_SSD1306 &d, int x, int y, int w, int h) {
  if (y > 0) d.fillRect(0, 0, OLED_W, y, SSD1306_BLACK);
  int y1 = y + h;
  if (y1 < OLED_H) d.fillRect(0, y1, OLED_W, OLED_H - y1, SSD1306_BLACK);
  if (x > 0) d.fillRect(0, y, x, h, SSD1306_BLACK);
  int x1 = x + w;
  if (x1 < OLED_W) d.fillRect(x1, y, OLED_W - x1, h, SSD1306_BLACK);
}
#endif

static void drawOneEye(Adafruit_SSD1306 &d, int lookY, uint8_t lid) {
  d.clearDisplay();
#if FACE_KIND == FACE_OLED3
  // Window-centred. lookY moves the iris only, so the lid stays in the cutout.
  // Burn-in shift: 0 or 1 px, art keeps >= 1 px inside the window.
  const int cx = OLED_EYE_WIN_CX + gShiftX;
  const int cy = OLED_EYE_WIN_CY + gShiftY;
  d.invertDisplay(false);
  const bool alert = (gMood == FACE_ALERT);
  const uint16_t fg = alert ? SSD1306_BLACK : SSD1306_WHITE;
  const uint16_t bg = alert ? SSD1306_WHITE : SSD1306_BLACK;
  if (alert) {
    d.fillRect(OLED_EYE_WIN_X, OLED_EYE_WIN_Y, OLED_EYE_WIN_W, OLED_EYE_WIN_H, bg);
  }

  if (gMood == FACE_SLEEP || lid >= 2) {
    d.fillRoundRect(cx - OLED_EYE_EW / 2, cy - 3, OLED_EYE_EW, 6, 3, fg);
  } else if (gMood == FACE_HAPPY) {
    for (int t = 0; t < 3; t++) {
      d.drawLine(cx - 50, cy + 8 + t, cx, cy - 16 + t, fg);
      d.drawLine(cx, cy - 16 + t, cx + 50, cy + 8 + t, fg);
    }
  } else {
    int eh = OLED_EYE_EH;
    if (lid == 1 || lid == 3) eh = OLED_EYE_BLINK_H;
    const int ew = OLED_EYE_EW;
    d.fillRoundRect(cx - ew / 2, cy - eh / 2, ew, eh, eh / 2, fg);
    int iris = (gMood == FACE_LISTEN) ? OLED_EYE_IRIS_LISTEN : OLED_EYE_IRIS;
    int ix = cx;
    int iy = cy + lookY;
    d.fillCircle(ix, iy, iris, bg);
    d.fillCircle(ix - OLED_EYE_GLINT, iy - OLED_EYE_GLINT, OLED_EYE_GLINT, fg);
  }
  maskOutsideWindow(d, OLED_EYE_WIN_X, OLED_EYE_WIN_Y, OLED_EYE_WIN_W, OLED_EYE_WIN_H);
#else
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
#endif
}

#if FACE_KIND == FACE_OLED4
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
#else
static void drawMouth() {
  mouth.clearDisplay();
  mouth.invertDisplay(false);
  const int cx = OLED_MOUTH_WIN_CX + gShiftX;  // burn-in shift, 0 or 1 px
  const int cy = OLED_MOUTH_WIN_CY + gShiftY;
  const bool alert = (gMood == FACE_ALERT);
  const uint16_t fg = alert ? SSD1306_BLACK : SSD1306_WHITE;
  const uint16_t bg = alert ? SSD1306_WHITE : SSD1306_BLACK;
  if (alert) {
    mouth.fillRect(OLED_MOUTH_WIN_X, OLED_MOUTH_WIN_Y, OLED_MOUTH_WIN_W, OLED_MOUTH_WIN_H, bg);
  }

  if (gMood == FACE_SLEEP) {
    // Wide closed lips plus a Z, all inside the 100x26 window.
    mouth.fillRoundRect(cx - OLED_MOUTH_EW / 2, cy + 4, OLED_MOUTH_EW, 5, 2, fg);
    mouth.drawLine(cx - 10, cy - 8, cx + 10, cy - 8, fg);
    mouth.drawLine(cx + 10, cy - 8, cx - 10, cy + 2, fg);
    mouth.drawLine(cx - 10, cy + 2, cx + 10, cy + 2, fg);
    mouth.drawLine(cx - 10, cy - 7, cx + 10, cy - 7, fg);
    mouth.drawLine(cx + 9, cy - 8, cx - 11, cy + 2, fg);
    mouth.drawLine(cx - 10, cy + 1, cx + 10, cy + 1, fg);
  } else if (gMood == FACE_THINK) {
    uint32_t phase = (millis() - gMoodAt) / 280;
    for (int i = 0; i < 3; i++) {
      int r = ((phase % 3) == (uint32_t)i) ? 8 : 4;
      mouth.fillCircle(cx - 32 + i * 32, cy, r, fg);
    }
  } else if (gMood == FACE_TALK) {
    int h = 8 + (gTalkFrame % 4) * 4;  // 8, 12, 16, 20 — max stays in the window
    int rad = h / 2;
    if (rad > 8) rad = 8;
    mouth.fillRoundRect(cx - OLED_MOUTH_EW / 2, cy - h / 2, OLED_MOUTH_EW, h, rad, fg);
  } else if (gMood == FACE_HAPPY) {
    // Wide shallow crescent, clipped to the window (r from chord 96 x 20).
    const int smile_h = 20;
    const int smile_w = OLED_MOUTH_EW;
    const int r = smile_h / 2 + (smile_w * smile_w) / (8 * smile_h);
    const int y_bottom = cy + smile_h / 2;
    const int y_top = y_bottom - smile_h;
    const int cy_w = y_bottom - r;
    mouth.fillCircle(cx, cy_w, r, fg);
    mouth.fillCircle(cx, cy_w - 8, r, bg);
    mouth.fillRect(0, 0, OLED_W, y_top, bg);
  } else if (gMood == FACE_ALERT) {
    mouth.fillRoundRect(cx - OLED_MOUTH_EW / 2, cy - OLED_MOUTH_EH / 2,
                        OLED_MOUTH_EW, OLED_MOUTH_EH, 6, fg);
  } else if (gMood == FACE_LISTEN) {
    mouth.fillRoundRect(cx - OLED_MOUTH_EW / 2, cy - 6, OLED_MOUTH_EW, 12, 4, fg);
  } else {
    mouth.fillRoundRect(cx - OLED_MOUTH_EW / 2, cy - 4, OLED_MOUTH_EW, 8, 3, fg);
  }
  maskOutsideWindow(mouth, OLED_MOUTH_WIN_X, OLED_MOUTH_WIN_Y, OLED_MOUTH_WIN_W, OLED_MOUTH_WIN_H);
}
#endif

static void flushFace() {
  // Sequential I2C writes. Each 128x64 frame is ~25 ms at 400 kHz, so four
  // panels take ~100 ms (~10 fps), which fits the 140 ms animation tick.
  // The two buses can later flush in parallel (~50 ms, ~20 fps) with two tasks.
  eyeL.display();
  eyeR.display();
#if FACE_KIND == FACE_OLED4
  mouthL.display();
  mouthR.display();
#else
  mouth.display();
#endif
}

static void drawFace() {
  if (!gFaceOk) return;
#if FACE_KIND == FACE_OLED3
  int lookY = (gMood == FACE_THINK) ? OLED_EYE_LOOK_THINK : 0;
#else
  int lookY = (gMood == FACE_THINK) ? -8 : 0;
#endif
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
#if FACE_KIND == FACE_OLED4
  bool okMl = mouthL.begin(SSD1306_SWITCHCAPVCC, OLED_ADDR_MOUTH);
  bool okMr = mouthR.begin(SSD1306_SWITCHCAPVCC, OLED_ADDR_MOUTH_R);
  gFaceOk = okL && okR && okMl && okMr;
  if (!gFaceOk) {
    Serial.printf("oled begin eyeL=%d eyeR=%d mouthL=%d mouthR=%d (check 0x3C/0x3D jumpers)\n",
                  okL, okR, okMl, okMr);
  }
  mouthL.setRotation(OLED_ROT_MOUTH_L);
  mouthR.setRotation(OLED_ROT_MOUTH_R);
#else
  bool okM = mouth.begin(SSD1306_SWITCHCAPVCC, OLED_ADDR_MOUTH);
  gFaceOk = okL && okR && okM;
  if (!gFaceOk) {
    Serial.printf("oled begin L=%d R=%d M=%d (check 0x3C/0x3D jumper and wiring)\n",
                  okL, okR, okM);
  }
  mouth.setRotation(OLED_ROT_MOUTH);
#endif
  eyeL.setRotation(OLED_ROT_EYE_L);
  eyeR.setRotation(OLED_ROT_EYE_R);
  gMoodAt = millis();
  drawFace();
}

// Any parsed serial command: wake now, offset 0, restart timer if sleep/idle.
inline void faceActivity() {
#if FACE_KIND == FACE_OLED3
  if (burnRestart()) drawFace();
#endif
}

inline bool faceSet(const char *name) {
  FaceMood m;
  if (!parseMood(name, m)) return false;
  gMood = m;
#if FACE_KIND == FACE_OLED3
  burnRestart();  // DISPLAYON, normal contrast, shift 0; re-arm if sleep/idle
#endif
  gMoodAt = millis();
  gBlink = 0;
  gTalkFrame = 0;
  gAnimAt = millis();
  drawFace();
  return true;
}

inline const char *faceMoodName() { return moodName(gMood); }

#if FACE_KIND == FACE_OLED3
static void burnTick(uint32_t now) {
  if (!gBurnArmed) return;
  uint32_t el = now - gBurnAt;  // unsigned: safe across millis() rollover
  uint8_t want = BURN_NORMAL;
  if (el >= OLED_OFF_AFTER_MS) want = BURN_OFF;
  else if (el >= OLED_DIM_AFTER_MS) want = BURN_DIM;
  burnSetPanel(want);
  if (want == BURN_OFF) return;  // nothing visible; keep last RAM image

  int8_t sx = 0, sy = 0;
  if (el >= OLED_SHIFT_AFTER_MS) {
    // +1 so the first position after 5 min is (1,0), not (0,0).
    uint32_t k = ((el - OLED_SHIFT_AFTER_MS) / OLED_SHIFT_PERIOD_MS + 1) % 4;
    sx = BURN_SHIFT[k][0];
    sy = BURN_SHIFT[k][1];
  }
  if (sx != gShiftX || sy != gShiftY) {
    gShiftX = sx;
    gShiftY = sy;
    drawFace();  // idle also redraws every 140 ms; sleep never redraws otherwise
  }
}
#endif

inline void faceTick() {
  if (!gFaceOk) return;
  uint32_t now = millis();
#if FACE_KIND == FACE_OLED3
  burnTick(now);
#endif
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

#else  // FACE_GC9A01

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

inline bool faceSet(const char *name) {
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

inline void faceActivity() {}  // burn-in protection is FACE_OLED3 only

#endif
