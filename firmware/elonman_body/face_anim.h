#pragma once
// FACE_OLED3 animation engine: expressions, blinks, saccades, mouth sync.
//
// Hardware-free on purpose. It only needs Adafruit_GFX (draw calls) and the
// window sizes in config.h, so the same header builds on the ESP32-S3 and on
// the host simulator in tools/face_sim/ that renders the preview GIFs.
//
// Flow, every loop pass:   tick(now)  ->  drawEye(L/R), drawMouth()  ->  flush
//   tick() moves every number a little toward its target for the current mood,
//   runs the blink and saccade timers and reads the mouth envelope.
//   draw*() only reads state, so drawing twice gives the same picture. The
//   caller clears the buffer first (clearDisplay is faster than fillScreen).
//
// Mouth drive, in order of preference:
//   1. envelope samples from the PC (mouthPush), timed against millis();
//   2. in the "talk" mood only: a procedural syllable animation (fallback)
//      when no envelope has arrived or the stream went quiet for 500 ms.

#include <Arduino.h>
#include <math.h>
#include <Adafruit_GFX.h>
#include "config.h"
#include "face_mood.h"

// Minimum gap between I2C sends per panel, so a face that moves everywhere
// cannot saturate the buses. Eyes: two panels share one bus (~52 ms per update).
#ifndef FACE_EYE_GAP_MS
#define FACE_EYE_GAP_MS 66            // about 15 fps
#endif
#ifndef FACE_EYE_GAP_SPEAK_MS
#define FACE_EYE_GAP_SPEAK_MS 100     // eyes yield to the mouth while it is being driven
#endif
#ifndef FACE_MOUTH_GAP_SPEAK_MS
#define FACE_MOUTH_GAP_SPEAK_MS 33    // about 30 fps while the mouth is driven (voice or fallback)
#endif
#ifndef FACE_MOUTH_GAP_IDLE_MS
#define FACE_MOUTH_GAP_IDLE_MS 80     // dots, z z z, fallback syllables
#endif

enum FacePanel : uint8_t { PANEL_EYE_L = 0, PANEL_EYE_R = 1, PANEL_MOUTH = 2 };

struct FlushGate {
  uint32_t last[3] = {0, 0, 0};
  bool ready(FacePanel p, uint32_t now, bool speaking /* mouth busy */) const {
    const uint32_t gap = p == PANEL_MOUTH ? (speaking ? FACE_MOUTH_GAP_SPEAK_MS : FACE_MOUTH_GAP_IDLE_MS)
                                          : (speaking ? FACE_EYE_GAP_SPEAK_MS : FACE_EYE_GAP_MS);
    return (uint32_t)(now - last[p]) >= gap;
  }
  void mark(FacePanel p, uint32_t now) { last[p] = now; }
};

enum EyeKind : uint8_t { EYE_ROUND = 0, EYE_CHEVRON = 1, EYE_LINE = 2, EYE_X = 3 };

struct FaceExpr {
  float eh, ew, iris;        // eye open height, width, pupil radius (px)
  float slant;               // upper lid tilt in px: >0 angry (inner side down), <0 sad
  float lowLid;              // flat lower lid raise in px (half-lidded look)
  float mCurve;              // mouth curve: +1 smile, -1 frown
  float mOpen;               // resting mouth opening 0..1 (happy smile shows teeth-less open smile)
  float mWidth;              // mouth width 0..1 when closed
  float mThick;              // closed lip thickness in px
  float gazeX, gazeY;        // resting gaze offset in px
  float sacX, sacY;          // saccade amplitude in px (0 = fixed gaze)
  uint16_t sacMin, sacMax;   // ms between saccades
  uint16_t blinkMin, blinkMax;  // ms between blinks (0 = never blink)
  uint8_t kind;              // EyeKind
};

//                       eh  ew   iris slant low  curve open wid   thick  gx   gy  sacX sacY sMin sMax  bMin  bMax kind
static const FaceExpr kExpr[] = {
  /* SLEEP  */ { 6, 104,  0,  0, 0,  0.00f, 0.00f, 0.45f,  5,   0,   0,  0,  0,    0,    0,    0,    0, EYE_LINE },
  /* IDLE   */ {40, 104, 12,  0, 0,  0.20f, 0.00f, 0.70f,  9,   0,   0, 12,  3,  900, 3200, 2200, 5500, EYE_ROUND },
  /* LISTEN */ {44, 104, 15,  0, 0,  0.00f, 0.00f, 0.35f, 10,   0,   0,  3,  1, 1500, 3500, 4000, 8000, EYE_ROUND },
  /* THINK  */ {34, 104, 11,  2, 4,  0.00f, 0.00f, 0.30f,  6, -12,  -5,  0,  0,    0,    0, 2500, 6000, EYE_ROUND },
  /* TALK   */ {40, 104, 12,  0, 0,  0.10f, 0.00f, 0.70f,  9,   0,   0,  9,  3,  700, 2200, 2000, 4500, EYE_ROUND },
  /* HAPPY  */ {40, 104,  0,  0, 0,  1.00f, 0.30f, 0.80f,  7,   0,   0,  0,  0,    0,    0,    0,    0, EYE_CHEVRON },
  /* ALERT  */ {46, 104,  8,  0, 0,  0.00f, 0.00f, 0.90f, 14,   0,   0,  0,  0,    0,    0,    0,    0, EYE_ROUND },
  /* ERROR  */ {34, 104,  9, -9, 0, -0.80f, 0.00f, 0.55f,  8,   2,   5,  4,  1, 1800, 4200, 3000, 6000, EYE_ROUND },
};

#define FACE_ENV_N 64          // power of two; 64 samples at 40 ms = 2.5 s of look-ahead
#define FACE_ERROR_X_MS 900    // error mood shows X eyes this long, then worried eyes

class ElonFace {
 public:
  // ---- public, read by face.h and the simulator ----
  FaceMood mood = FACE_SLEEP;
  bool job = false;           // think mood only: waiting for a long job, eyes sweep
  float mouthOpen = 0;        // smoothed 0..1, what the mouth shows now
  float mouthSpread = 0.5f;   // smoothed 0..1, 0 round "oo", 1 wide "ee"
  uint8_t mouthSrc = 0;       // 0 none, 1 envelope, 2 fallback (for ping and tests)

  void begin(uint32_t seed, uint32_t now) {
    rng = seed ? seed : 0x9e3779b9u;
    last = now;
    setMood(FACE_SLEEP, false, now);
    snapParams();
  }

  void setMood(FaceMood m, bool jobFlag, uint32_t now) {
    const bool changed = (m != mood);
    mood = m;
    job = jobFlag && m == FACE_THINK;
    moodAt = now;
    if (changed) {
      if (m == FACE_LISTEN || m == FACE_ALERT) pop = 1.0f;
      nextSac = now + 250;
      blinkAt = 0;
      scheduleBlink(now, true);
      smileUntil = 0;
      nextSmile = now + rnd(6000, 12000);
      sylAt = now;
    }
  }

  // One envelope sample. at = millis() when it should be on screen.
  bool mouthPush(uint32_t at, uint8_t open, uint8_t spread) {
    if (cnt >= FACE_ENV_N) return false;
    const uint8_t i = (head + cnt) & (FACE_ENV_N - 1);
    rt[i] = at;
    ro[i] = open > 99 ? 99 : open;
    rw[i] = spread > 99 ? 99 : spread;
    if (cnt) lastDt = (uint16_t)constrain((int32_t)(at - rt[(i - 1) & (FACE_ENV_N - 1)]), 10, 200);
    cnt++;
    envSeen = true;
    envEndAt = at;
    return true;
  }

  void mouthStop() {
    cnt = 0;
    envSeen = false;
  }

  bool envLive() const { return mouthSrc == 1; }
  // True while the mouth is being driven or is still closing: use the fast flush gap.
  bool mouthBusy() const { return mouthSrc != 0 || cnt > 0 || mouthOpen > 0.01f; }

  void tick(uint32_t now) {
    float dt = (float)(int32_t)(now - last);
    if (dt < 0) dt = 0;
    if (dt > 100) dt = 100;
    last = now;
    const FaceExpr &x = kExpr[mood];
    const float tauP = (mood == FACE_ALERT) ? 35.f : 90.f;
    const float kp = k(dt, tauP);

    // ---- eye kind: change only while the eye is shut ----
    uint8_t want = x.kind;
    if (mood == FACE_ERROR && (now - moodAt) < FACE_ERROR_X_MS) want = EYE_X;
    if (want != kind) {
      transLid += (1.f - transLid) * k(dt, 35.f);
      if (transLid > 0.96f) kind = want;
    } else {
      transLid += (0.f - transLid) * k(dt, 45.f);
    }

    // ---- smooth expression numbers ----
    eh += (x.eh - eh) * kp;
    ew += (x.ew - ew) * kp;
    iris += (x.iris - iris) * kp;
    slant += (x.slant - slant) * kp;
    lowLid += (x.lowLid - lowLid) * kp;
    float curveT = x.mCurve;
    if (mood == FACE_IDLE && smileUntil && (int32_t)(now - smileUntil) < 0) curveT = 0.65f;
    mCurve += (curveT - mCurve) * kp;
    mBase += (x.mOpen - mBase) * kp;
    mWidth += (x.mWidth - mWidth) * kp;
    mThick += (x.mThick - mThick) * kp;
    pop += (0.f - pop) * k(dt, 220.f);
    if (mood == FACE_IDLE && (int32_t)(now - nextSmile) >= 0) {
      smileUntil = now + 1400;
      nextSmile = now + rnd(9000, 16000);
    }

    // ---- gaze: saccades, or a scripted sweep while thinking ----
    float tauG = 30.f;
    if (mood == FACE_THINK) {
      const float t = (float)(now - moodAt);
      if (job) {
        gtx = 26.f * sinf(t / 700.f);
        gty = -3.f + 2.f * sinf(t / 330.f);
      } else {
        gtx = x.gazeX + 7.f * sinf(t / 900.f);
        gty = x.gazeY + 1.f * sinf(t / 610.f);
      }
      tauG = 70.f;
    } else if (x.sacX > 0.f && (int32_t)(now - nextSac) >= 0) {
      if (rnd(0, 99) < 30) {  // drift back toward the middle
        gtx = x.gazeX;
        gty = x.gazeY;
      } else {
        gtx = x.gazeX + rndf(-x.sacX, x.sacX);
        gty = x.gazeY + rndf(-x.sacY, x.sacY);
      }
      nextSac = now + rnd(x.sacMin, x.sacMax);
    } else if (x.sacX <= 0.f) {
      gtx = x.gazeX;
      gty = x.gazeY;
      tauG = 90.f;
    }
    gx += (gtx - gx) * k(dt, tauG);
    gy += (gty - gy) * k(dt, tauG);

    // ---- blink ----
    blinkLid = 0.f;
    if (x.blinkMin && kind == EYE_ROUND) {
      if (!blinkAt && (int32_t)(now - nextBlink) >= 0) { blinkAt = now ? now : 1; }
      if (blinkAt) {
        const uint32_t t = now - blinkAt;
        if (t < 70) blinkLid = (float)t / 70.f;
        else if (t < 120) blinkLid = 1.f;
        else if (t < 250) blinkLid = 1.f - (float)(t - 120) / 130.f;
        else {
          blinkAt = 0;
          if (rnd(0, 99) < 18) nextBlink = now + 90;  // double blink
          else scheduleBlink(now, false);
        }
      }
    } else {
      blinkAt = 0;
    }
    lid = blinkLid > transLid ? blinkLid : transLid;

    breath = sinf((float)now / 1400.f);  // -1..1, drives sleep and idle breathing

    tickMouth(now, dt);
  }

  // ------------------------------------------------------------------ drawing
  void drawEye(Adafruit_GFX &d, bool left, uint32_t now) const {
    (void)now;
    const int cx = OLED_EYE_WIN_CX, cy = OLED_EYE_WIN_CY;
    const bool alert = (mood == FACE_ALERT);
    const uint16_t fg = alert ? 0 : 1;
    const uint16_t bg = alert ? 1 : 0;
    if (alert) d.fillRect(OLED_EYE_WIN_X, OLED_EYE_WIN_Y, OLED_EYE_WIN_W, OLED_EYE_WIN_H, bg);

    const int ewi = (int)(ew + 0.5f);
    if (lid >= 0.9f || kind == EYE_LINE) {
      int th = 5;
      int yo = 0;
      if (mood == FACE_SLEEP) {
        th = 5 + (int)(1.5f * (breath * 0.5f + 0.5f) + 0.5f);  // slow breathing
        yo = 2;
      }
      d.fillRoundRect(cx - ewi / 2, cy - th / 2 + yo, ewi, th, th / 2, fg);
    } else if (kind == EYE_CHEVRON) {
      for (int t = -1; t <= 1; t++) {
        d.drawLine(cx - 48, cy + 9 + t, cx, cy - 14 + t, fg);
        d.drawLine(cx, cy - 14 + t, cx + 48, cy + 9 + t, fg);
      }
    } else if (kind == EYE_X) {
      for (int t = -2; t <= 2; t++) {
        d.drawLine(cx - 20 + t, cy - 17, cx + 20 + t, cy + 17, fg);
        d.drawLine(cx - 20 + t, cy + 17, cx + 20 + t, cy - 17, fg);
      }
    } else {
      float ehd = eh + 3.f * pop;
      if (mood == FACE_IDLE || mood == FACE_LISTEN || mood == FACE_TALK) ehd += 1.2f * breath;
      if (mood == FACE_TALK && mouthOpen > 0.f) ehd += 3.f * mouthOpen;  // emphasis
      if (ehd > OLED_EYE_WIN_H - 2) ehd = OLED_EYE_WIN_H - 2;
      int h = (int)(ehd * (1.f - lid) + 0.5f);
      if (h < 5) h = 5;
      d.fillRoundRect(cx - ewi / 2, cy - h / 2, ewi, h, h / 2, fg);
      int ir = (int)(iris + 3.f * pop + 0.5f);
      if (ir > h / 2 - 2) ir = h / 2 - 2;
      if (ir > 0) {
        int mx = ewi / 2 - ir - 6, my = h / 2 - ir - 1;
        if (mx < 0) mx = 0;
        if (my < 0) my = 0;
        int px = (int)(gx + (gx >= 0 ? 0.5f : -0.5f)), py = (int)(gy + (gy >= 0 ? 0.5f : -0.5f));
        px = constrain(px, -mx, mx);
        py = constrain(py, -my, my);
        d.fillCircle(cx + px, cy + py, ir, bg);
        if (ir >= 7) d.fillCircle(cx + px - OLED_EYE_GLINT, cy + py - OLED_EYE_GLINT, OLED_EYE_GLINT, fg);
      }
      const int top = cy - h / 2;
      const int xl = cx - ewi / 2 - 1, xr = cx + ewi / 2 + 1;
      const int xi = left ? xr : xl;   // side facing the nose
      const int xo = left ? xl : xr;
      const int s = (int)(slant + (slant >= 0 ? 0.5f : -0.5f));
      if (s > 0) d.fillTriangle(xo, top - 1, xi, top - 1, xi, top + s, bg);
      else if (s < 0) d.fillTriangle(xi, top - 1, xo, top - 1, xo, top - s, bg);
      const int ll = (int)(lowLid + 0.5f);
      if (ll > 0) d.fillRect(xl, cy + h / 2 - ll, xr - xl + 1, ll + 2, bg);
    }
    mask(d, OLED_EYE_WIN_X, OLED_EYE_WIN_Y, OLED_EYE_WIN_W, OLED_EYE_WIN_H);
  }

  void drawMouth(Adafruit_GFX &d, uint32_t now) const {
    const int cx = OLED_MOUTH_WIN_CX, cy = OLED_MOUTH_WIN_CY;
    const bool alert = (mood == FACE_ALERT);
    const uint16_t fg = alert ? 0 : 1;
    const uint16_t bg = alert ? 1 : 0;
    if (alert) d.fillRect(OLED_MOUTH_WIN_X, OLED_MOUTH_WIN_Y, OLED_MOUTH_WIN_W, OLED_MOUTH_WIN_H, bg);

    if (mood == FACE_SLEEP) {
      d.fillRoundRect(cx - 22, cy + 5, 44, 4, 2, fg);
      for (int i = 0; i < 3; i++) {  // z z z drifting up and to the right
        float p = (float)((now / 150) * 150 % 3000) / 3000.f + (float)i / 3.f;  // 150 ms steps: fewer flushes
        p -= (int)p;
        if (p > 0.92f) continue;
        const int sz = p < 0.45f ? 1 : 2;
        d.drawChar(cx + 22 + (int)(p * 14.f), cy + 4 - (int)(p * 18.f), 'z', fg, bg, sz);
      }
    } else if (mood == FACE_THINK && mouthOpen < 0.05f) {
      const int n = job ? 5 : 3;
      const int gap = job ? 18 : 26;
      const float per = job ? 1100.f : 1500.f;
      for (int i = 0; i < n; i++) {
        float ph = (float)(((now - moodAt) / 100) * 100) / per - (float)i / (float)n;  // 100 ms steps
        ph -= floorf(ph);
        const int r = 3 + (int)(4.f * sinf(ph * 3.14159265f) + 0.5f);
        d.fillCircle(cx + (int)((i - (n - 1) / 2.f) * gap), cy, r, fg);
      }
    } else {
      lens(d, cx, cy, fg);
    }
    mask(d, OLED_MOUTH_WIN_X, OLED_MOUTH_WIN_Y, OLED_MOUTH_WIN_W, OLED_MOUTH_WIN_H);
  }

 private:
  // state
  uint32_t last = 0, moodAt = 0, rng = 1;
  uint8_t kind = EYE_LINE;
  float eh = 6, ew = 104, iris = 0, slant = 0, lowLid = 0;
  float mCurve = 0, mBase = 0, mWidth = 0.45f, mThick = 4;
  float gx = 0, gy = 0, gtx = 0, gty = 0;
  float lid = 0, blinkLid = 0, transLid = 0, pop = 0, breath = 0;
  uint32_t blinkAt = 0, nextBlink = 0, nextSac = 0, smileUntil = 0, nextSmile = 0;
  // envelope ring
  uint32_t rt[FACE_ENV_N];
  uint8_t ro[FACE_ENV_N], rw[FACE_ENV_N];
  uint8_t head = 0, cnt = 0;
  uint16_t lastDt = 40;
  bool envSeen = false;
  uint32_t envEndAt = 0;
  // fallback syllables
  uint32_t sylAt = 0;
  float sylO = 0, sylW = 0.5f;

  static float k(float dt, float tau) { return 1.f - expf(-dt / tau); }
  uint32_t rnd(uint32_t lo, uint32_t hi) {
    rng ^= rng << 13; rng ^= rng >> 17; rng ^= rng << 5;
    return lo + (hi > lo ? rng % (hi - lo + 1) : 0);
  }
  float rndf(float lo, float hi) { return lo + (hi - lo) * ((float)rnd(0, 1000) / 1000.f); }

  void scheduleBlink(uint32_t now, bool first) {
    const FaceExpr &x = kExpr[mood];
    if (!x.blinkMin) { nextBlink = 0xFFFFFFFFu; return; }
    nextBlink = now + (first ? rnd(500, x.blinkMin) : rnd(x.blinkMin, x.blinkMax));
  }

  void snapParams() {
    const FaceExpr &x = kExpr[mood];
    eh = x.eh; ew = x.ew; iris = x.iris; slant = x.slant; lowLid = x.lowLid;
    mCurve = x.mCurve; mBase = x.mOpen; mWidth = x.mWidth; mThick = x.mThick;
    gx = gtx = x.gazeX; gy = gty = x.gazeY;
    kind = x.kind;
  }

  void tickMouth(uint32_t now, float dt) {
    while (cnt >= 2 && (int32_t)(now - rt[(head + 1) & (FACE_ENV_N - 1)]) >= 0) { head = (head + 1) & (FACE_ENV_N - 1); cnt--; }
    bool live = false, pending = false;
    float o = 0, w = 0.5f;
    if (cnt >= 1) {
      const int32_t t0 = (int32_t)(now - rt[head]);
      if (t0 < 0) {
        pending = true;
      } else if (cnt >= 2) {
        const uint8_t n = (head + 1) & (FACE_ENV_N - 1);
        const float span = (float)(int32_t)(rt[n] - rt[head]);
        const float f = span > 0 ? (float)t0 / span : 1.f;
        o = ((float)ro[head] + ((float)ro[n] - (float)ro[head]) * f) / 99.f;
        w = ((float)rw[head] + ((float)rw[n] - (float)rw[head]) * f) / 99.f;
        live = true;
      } else if (t0 <= (int32_t)lastDt + 60) {
        o = ro[head] / 99.f;
        w = rw[head] / 99.f;
        live = true;
      } else {
        cnt = 0;
      }
    }

    mouthSrc = 0;
    float oT = 0, wT = mouthSpread;
    if (live) {
      mouthSrc = 1;
      oT = o;
      wT = w;
    } else if (!pending && mood == FACE_TALK && (int32_t)(now - moodAt) > 300 &&
               (!envSeen || (int32_t)(now - envEndAt) > 500)) {
      mouthSrc = 2;  // fallback: random syllables, about 5 per second
      if ((int32_t)(now - sylAt) >= 0) {
        if (rnd(0, 99) < 18) { sylO = 0.05f; sylAt = now + rnd(220, 450); }
        else { sylO = rndf(0.35f, 0.95f); sylW = rndf(0.2f, 0.9f); sylAt = now + rnd(110, 230); }
      }
      oT = sylO;
      wT = sylW;
    }
    // fast attack, slower release: lips close less abruptly than they open
    const float tau = oT > mouthOpen ? 25.f : 70.f;
    mouthOpen += (oT - mouthOpen) * k(dt, tau);
    if (mouthOpen < 0.01f && oT == 0.f) mouthOpen = 0.f;
    mouthSpread += (wT - mouthSpread) * k(dt, 50.f);
  }

  void lens(Adafruit_GFX &d, int cx, int cy, uint16_t fg) const {
    const float A = 10.f;                       // total curve sweep in px
    const float c = mCurve;
    const float mo = mouthOpen > mBase ? mouthOpen : mBase, ms = mouthSpread;
    const float kk = mouthOpen * 3.f > 1.f ? 1.f : mouthOpen * 3.f;
    const float wf = mWidth * (1.f - kk) + (0.40f + 0.60f * ms) * kk;
    const float hw = 14.f + 34.f * wf;
    float openPx = mo * (22.f - 8.f * ms);
    const float avail = 2.f * (11.f - 0.5f * fabsf(c) * A);
    if (openPx > avail) openPx = avail;
    const float n = 2.f + 1.5f * wf;
    const int ihw = (int)hw;
    for (int xi = -ihw; xi <= ihw; xi++) {
      const float u = (float)xi / hw;
      const float u2 = u * u;
      float pe = 1.f - u2 * u2 * u2;
      pe = pe > 0.f ? sqrtf(pe) : 0.f;
      float po = 0.f;
      if (openPx > 1.f) {
        const float b = powf(fabsf(u), n);
        po = b < 1.f ? powf(1.f - b, 1.f / n) : 0.f;
      }
      float th = mThick * (1.f - 0.45f * kk) * pe;   // lips thin out while speaking so small openings show
      const float to = openPx * po;
      if (to > th) th = to;
      if (th < 1.f) th = 1.f;
      const float yc = cy + c * A * (0.5f - u2);
      d.drawFastVLine(cx + xi, (int)(yc - th * 0.5f + 0.5f), (int)(th + 0.5f), fg);
    }
  }

  static void mask(Adafruit_GFX &d, int x, int y, int w, int h) {
    if (y > 0) d.fillRect(0, 0, OLED_W, y, 0);
    const int y1 = y + h;
    if (y1 < OLED_H) d.fillRect(0, y1, OLED_W, OLED_H - y1, 0);
    if (x > 0) d.fillRect(0, y, x, h, 0);
    const int x1 = x + w;
    if (x1 < OLED_W) d.fillRect(x1, y, OLED_W - x1, h, 0);
  }
};
