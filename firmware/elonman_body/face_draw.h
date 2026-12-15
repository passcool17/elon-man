#pragma once
// Elon Man 1.5 face drawing (FW 0.3.0-face15). Hardware-free: only the
// Arduino_GFX drawing calls, so tools/face15_sim can build it on a PC with a
// stub canvas and render preview PNGs. face.h owns the panels and the SPI push.

#include <Arduino.h>
#include <Arduino_GFX_Library.h>
#include "config.h"
#include "face_mood.h"
#include "face_anim.h"

// RGB565 colours
#define C_BG     0x0000
#define C_WHITE  0xFFFF
#define C_EYE    0xDFFF   // soft cyan-white
#define C_CYAN   0x07FF
#define C_GOLD   0xFE60
#define C_RED    0xF800
#define C_ORANGE 0xFC60
#define C_DIM    0x4228
#define C_IRIS   0x1926   // dark blue-grey iris on a light eye
#define C_PUPIL  0x0000

static ElonFace gFace;
static float gBlPct = BACKLIGHT_PCT;   // current backlight %, written by face.h

// Eyes without a BLK pin: scale their colours so standby looks dimmer too.
static uint16_t dim565(uint16_t c, float pct) {
  if (pct >= 99.9f) return c;
  const float f = pct / 100.f;
  const uint16_t r = (uint16_t)(((c >> 11) & 0x1F) * f + 0.5f);
  const uint16_t g = (uint16_t)(((c >> 5) & 0x3F) * f + 0.5f);
  const uint16_t b = (uint16_t)((c & 0x1F) * f + 0.5f);
  return (r << 11) | (g << 5) | b;
}
static inline uint16_t eyeCol(uint16_t c) { return PIN_BL_EYES < 0 ? dim565(c, gBlPct) : c; }

// ------------------------------------------------------------------ drawing
static int iround(float v) { return (int)(v + (v >= 0 ? 0.5f : -0.5f)); }

static uint16_t moodEyeColour(FaceMood m) {
  switch (m) {
    case FACE_SLEEP:  return C_DIM;
    case FACE_LISTEN: return C_CYAN;
    case FACE_HAPPY:  return C_GOLD;
    case FACE_ALERT:  return C_RED;
    case FACE_ERROR:  return C_ORANGE;
    default:          return C_EYE;
  }
}
static uint16_t moodMouthColour(FaceMood m) {
  switch (m) {
    case FACE_SLEEP:  return C_DIM;
    case FACE_LISTEN: return C_CYAN;
    case FACE_ALERT:  return C_RED;
    case FACE_ERROR:  return C_ORANGE;
    default:          return C_GOLD;
  }
}

static void thickLine(Arduino_GFX *d, int x0, int y0, int x1, int y1, int t, uint16_t c) {
  for (int i = -t / 2; i <= t / 2; i++) {
    d->drawLine(x0, y0 + i, x1, y1 + i, c);
    d->drawLine(x0 + i, y0, x1 + i, y1, c);
  }
}

static void drawEye(Arduino_GFX *d, bool left, uint32_t now) {
  (void)now;
  const ElonFace &f = gFace;
  const int cx = EYE_CX, cy = EYE_CY;
  const uint16_t fg = eyeCol(moodEyeColour(f.mood));
  const uint16_t bg = C_BG;
  d->fillScreen(bg);

  if (f.mood == FACE_LISTEN || f.mood == FACE_ALERT) {  // ring at the glass edge
    for (int i = 0; i < 4; i++) d->drawCircle(cx, cy, 117 - i, fg);
  }

  const int ewi = iround(f.ew * EYE_SX);
  if (f.lid >= 0.9f || f.kind == EYE_LINE) {
    float th = 5.f, yo = 0.f;
    if (f.mood == FACE_SLEEP) {
      th = 5.f + 1.5f * (f.breath * 0.5f + 0.5f);  // slow breathing
      yo = 2.f;
    }
    const int t = iround(th * EYE_SY * 0.7f);
    d->fillRoundRect(cx - ewi / 2, cy - t / 2 + iround(yo * EYE_SY), ewi, t, t / 2, fg);
  } else if (f.kind == EYE_CHEVRON) {
    const int ax = iround(48 * EYE_SX), up = iround(14 * EYE_SY), dn = iround(9 * EYE_SY);
    thickLine(d, cx - ax, cy + dn, cx, cy - up, 12, fg);
    thickLine(d, cx, cy - up, cx + ax, cy + dn, 12, fg);
  } else if (f.kind == EYE_X) {
    const uint16_t xc = eyeCol(C_RED);
    const int ax = iround(20 * EYE_GAZE_S), ay = iround(17 * EYE_GAZE_S);
    thickLine(d, cx - ax, cy - ay, cx + ax, cy + ay, 12, xc);
    thickLine(d, cx - ax, cy + ay, cx + ax, cy - ay, 12, xc);
  } else {
    float ehd = f.eh + 3.f * f.pop;
    if (f.mood == FACE_IDLE || f.mood == FACE_LISTEN || f.mood == FACE_TALK) ehd += 1.2f * f.breath;
    if (f.mood == FACE_TALK && f.mouthOpen > 0.f) ehd += 3.f * f.mouthOpen;  // emphasis
    float hpx = ehd * EYE_SY;
    if (hpx > 200.f) hpx = 200.f;
    int h = iround(hpx * (1.f - f.lid));
    if (h < 12) h = 12;
    int r = h / 2 < ewi / 2 ? h / 2 : ewi / 2;
    d->fillRoundRect(cx - ewi / 2, cy - h / 2, ewi, h, r, fg);

    int ir = iround((f.iris + 3.f * f.pop) * EYE_SY * 0.95f);
    if (ir > h / 2 - 4) ir = h / 2 - 4;
    if (ir > 0) {
      int mx = ewi / 2 - ir - 14, my = h / 2 - ir - 3;
      if (mx < 0) mx = 0;
      if (my < 0) my = 0;
      int px = constrain(iround(f.gx * EYE_GAZE_S), -mx, mx);
      int py = constrain(iround(f.gy * EYE_GAZE_S), -my, my);
      const uint16_t irisC = (f.mood == FACE_ALERT || f.mood == FACE_ERROR) ? C_PUPIL : eyeCol(C_IRIS);
      d->fillCircle(cx + px, cy + py, ir, irisC);
      if (ir >= 10) d->fillCircle(cx + px, cy + py, ir * 55 / 100, C_PUPIL);
      if (ir >= 12) {
        const int g = ir / 5 > 3 ? ir / 5 : 3;
        d->fillCircle(cx + px - ir * 35 / 100, cy + py - ir * 35 / 100, g, eyeCol(C_WHITE));
      }
    }
    // upper lid slant (angry / worried) and lower lid, cut in background colour
    const int top = cy - h / 2;
    const int xl = cx - ewi / 2 - 2, xr = cx + ewi / 2 + 2;
    const int xi = left ? xr : xl;   // side facing the nose
    const int xo = left ? xl : xr;
    const int s = iround(f.slant * EYE_SY);
    if (s > 0) d->fillTriangle(xo, top - 2, xi, top - 2, xi, top + s, bg);
    else if (s < 0) d->fillTriangle(xi, top - 2, xo, top - 2, xo, top - s, bg);
    const int ll = iround(f.lowLid * EYE_SY);
    if (ll > 0) d->fillRect(xl, cy + h / 2 - ll, xr - xl + 1, ll + 3, bg);
  }
}

// Mouth lens: same shape maths as the OLED engine (0.2.0), scaled by MOUTH_S.
static void drawLens(Arduino_GFX *d, int cx, int cy, uint16_t fg) {
  const ElonFace &f = gFace;
  const float S = MOUTH_S;
  const float A = 10.f;
  const float c = f.mCurve;
  const float mo = f.mouthOpen > f.mBase ? f.mouthOpen : f.mBase, ms = f.mouthSpread;
  const float kk = f.mouthOpen * 3.f > 1.f ? 1.f : f.mouthOpen * 3.f;
  const float wf = f.mWidth * (1.f - kk) + (0.40f + 0.60f * ms) * kk;
  const float hw = (14.f + 34.f * wf) * S;
  float openPx = mo * (22.f - 8.f * ms);
  const float avail = 2.f * (11.f - 0.5f * fabsf(c) * A);
  if (openPx > avail) openPx = avail;
  openPx *= S;
  const float n = 2.f + 1.5f * wf;
  const int ihw = (int)hw;
  for (int xi = -ihw; xi <= ihw; xi++) {
    const float u = (float)xi / hw;
    const float u2 = u * u;
    float pe = 1.f - u2 * u2 * u2;
    pe = pe > 0.f ? sqrtf(pe) : 0.f;
    float po = 0.f;
    if (openPx > S) {
      const float b = powf(fabsf(u), n);
      po = b < 1.f ? powf(1.f - b, 1.f / n) : 0.f;
    }
    float th = f.mThick * (1.f - 0.45f * kk) * pe * S * 0.8f;
    const float to = openPx * po;
    if (to > th) th = to;
    if (th < 2.f) th = 2.f;
    const float yc = cy + c * A * S * (0.5f - u2);
    d->drawFastVLine(cx + xi, (int)(yc - th * 0.5f + 0.5f), (int)(th + 0.5f), fg);
  }
}

static void drawMouth(Arduino_GFX *d, int W, int H, uint32_t now) {
  const ElonFace &f = gFace;
  const int cx = W / 2, cy = H / 2 + MOUTH_CY_OFF;
  const uint16_t fg = moodMouthColour(f.mood);  // mouth dims by its own backlight
  d->fillScreen(C_BG);
  const float S = MOUTH_S;
  if (f.mood == FACE_SLEEP) {
    d->fillRoundRect(cx - iround(22 * S), cy + iround(5 * S), iround(44 * S), iround(4 * S), iround(2 * S), fg);
    d->setTextColor(fg);  // transparent background
    for (int i = 0; i < 3; i++) {  // z z z drifting up and to the right
      float p = (float)((now / 150) * 150 % 3000) / 3000.f + (float)i / 3.f;
      p -= (int)p;
      if (p > 0.92f) continue;
      d->setTextSize(p < 0.45f ? 3 : 5);
      d->setCursor(cx + iround((22.f + p * 14.f) * S), cy + iround((4.f - p * 18.f) * S) - 20);
      d->print('z');
    }
  } else if (f.mood == FACE_THINK && f.mouthOpen < 0.05f) {
    const int nd = f.job ? 5 : 3;
    const float gap = (f.job ? 18.f : 26.f) * S;
    const float per = f.job ? 1100.f : 1500.f;
    for (int i = 0; i < nd; i++) {
      float ph = (float)(((now - f.moodAt) / 100) * 100) / per - (float)i / (float)nd;
      ph -= floorf(ph);
      const int r = iround((3.f + 4.f * sinf(ph * 3.14159265f)) * S);
      d->fillCircle(cx + iround((i - (nd - 1) / 2.f) * gap), cy, r, fg);
    }
  } else {
    drawLens(d, cx, cy, fg);
  }
}

