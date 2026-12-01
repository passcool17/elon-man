#pragma once
// Two 5 mm RGB LEDs behind the belly speaker grille. Teal #14C9A8 while Elon
// talks, off when silent or asleep. I2S is not in this firmware yet: hook
// grilleLedSetEnvelope(0..1) from MAX98357A playback when that lands.
// API used by elonman_body.ino: grilleLedBegin, grilleLedTick, grilleLedSetEnvelope.

#include <Arduino.h>
#include <math.h>
#include "config.h"

static const uint32_t GRILLE_LED_FREQ = 5000;
static const uint8_t  GRILLE_LED_BITS = 10;
static const uint32_t GRILLE_LED_MAX  = (1u << GRILLE_LED_BITS) - 1u;

// Target teal #14C9A8, then gamma 2.2 so mid values are not too bright.
static const float GRILLE_TEAL_R = 0x14 / 255.0f;
static const float GRILLE_TEAL_G = 0xC9 / 255.0f;
static const float GRILLE_TEAL_B = 0xA8 / 255.0f;
static const float GRILLE_LED_GAMMA = 2.2f;

static bool     gLedTalking  = false;
static float    gLedEnvelope = -1.0f;   // < 0: no live audio level, use a pulse
static uint32_t gLedEnvMs    = 0;

static uint32_t grilleLedDuty(float lin, float level) {
  if (lin < 0) lin = 0;
  if (lin > 1) lin = 1;
  if (level < 0) level = 0;
  if (level > 1) level = 1;
  float c = powf(lin * level, GRILLE_LED_GAMMA);
  uint32_t d = (uint32_t)(c * (float)GRILLE_LED_MAX + 0.5f);
  if (d > GRILLE_LED_MAX) d = GRILLE_LED_MAX;
#if LED_COMMON_ANODE
  return GRILLE_LED_MAX - d;
#else
  return d;
#endif
}

static void grilleLedWrite(float level) {
  ledcWrite(PIN_GRILLE_LED_R, grilleLedDuty(GRILLE_TEAL_R, level));
  ledcWrite(PIN_GRILLE_LED_G, grilleLedDuty(GRILLE_TEAL_G, level));
  ledcWrite(PIN_GRILLE_LED_B, grilleLedDuty(GRILLE_TEAL_B, level));
}

inline void grilleLedSetEnvelope(float level) {
  // Call from I2S playback with a 0..1 level (or 0 when silent).
  gLedEnvelope = level;
  gLedEnvMs = millis();
}

inline void grilleLedBegin() {
  ledcAttach(PIN_GRILLE_LED_R, GRILLE_LED_FREQ, GRILLE_LED_BITS);
  ledcAttach(PIN_GRILLE_LED_G, GRILLE_LED_FREQ, GRILLE_LED_BITS);
  ledcAttach(PIN_GRILLE_LED_B, GRILLE_LED_FREQ, GRILLE_LED_BITS);
  gLedTalking = false;
  gLedEnvelope = -1.0f;
  grilleLedWrite(0);
}

inline void grilleLedTick(const char *mood) {
  const bool sleepMood = mood && !strcmp(mood, "sleep");
  const bool talkMood  = mood && !strcmp(mood, "talk");
  const bool envLive   = gLedEnvelope >= 0.0f && (millis() - gLedEnvMs) < 80;
  if (sleepMood || (!talkMood && !envLive)) {
    gLedTalking = false;
    if (!envLive) gLedEnvelope = -1.0f;
    grilleLedWrite(0);
    return;
  }
  gLedTalking = true;
  float level;
  if (envLive) {
    level = gLedEnvelope;
  } else {
    // Gentle pulse ~0.8 Hz, 40–100% brightness, while the "talk" mood is on.
    const float t = millis() * 0.001f;
    level = 0.70f + 0.30f * sinf(2.0f * 3.14159265f * 0.8f * t);
  }
  grilleLedWrite(level);
}
