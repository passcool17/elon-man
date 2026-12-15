// Elon Man body firmware
// Board: ESP32-S3 (Arduino core 3.x), "USB CDC On Boot: Enabled"
// Board options: Flash 16MB, PSRAM "OPI PSRAM" (N16R8). The face needs PSRAM.
// Libraries: ESP32Servo, ArduinoJson (7.x), GFX Library for Arduino (Arduino_GFX 1.6.x),
//   LEDC (core 3.x, no extra lib).
// Face (Elon Man 1.5): 2x GC9A01 240x240 round eyes + ST7789 172x320 mouth on one SPI bus.
//
// Protocol: one JSON object per line over USB serial at 115200.
//   {"cmd":"ping"}
//   {"cmd":"look","pan":30,"nod":-5,"tilt":0,"ms":400}
//   {"cmd":"face","mood":"happy"}          moods: sleep idle listen think talk happy alert error
//   {"cmd":"face","mood":"think","job":1}  job=1: long wait, eyes sweep (think only)
//   {"cmd":"mouth","q":1,"d":420,"dt":40,"o":[0,30,80],"w":[50,40,60]}
//        mouth envelope: sample i shows d + i*dt ms after the line arrives.
//        o = openness 0..99, w = spread 0..99 (0 round "oo", 99 wide "ee").
//        q=1: no reply (streaming, ~3 lines/s). {"cmd":"mouth","stop":1} clears it.
//   {"cmd":"trim","pan":2,"left":-3,"right":0}   center offsets in degrees, kept until reboot
//   {"cmd":"bl","inv":1}                   flip the mouth backlight polarity (RAM only); {"cmd":"bl"} reads it
// Reply: {"ok":true,...} or {"ok":false,"err":"..."}

#include <Arduino.h>
#include <ArduinoJson.h>
#include <ESP32Servo.h>
#include "config.h"
#include "face.h"
#include "grille_led.h"

// ---------- servos ----------
Servo sPan, sLeft, sRight;

struct Axis {
  float from, to, now;
  uint32_t t0, dur;
};
Axis aPan = {0, 0, 0, 0, 1}, aNod = {0, 0, 0, 0, 1}, aTilt = {0, 0, 0, 0, 1};
int trimPan = TRIM_PAN, trimLeft = TRIM_LEFT, trimRight = TRIM_RIGHT;

static float clampf(float v, float lo, float hi) { return v < lo ? lo : (v > hi ? hi : v); }

static void startMove(Axis &a, float target, uint32_t ms) {
  a.from = a.now;
  a.to = target;
  a.t0 = millis();
  a.dur = ms < 1 ? 1 : ms;
}

static void stepAxis(Axis &a) {
  float p = (float)(millis() - a.t0) / (float)a.dur;
  if (p >= 1.0f) { a.now = a.to; return; }
  float e = p * p * (3.0f - 2.0f * p);  // smoothstep: eased start and stop
  a.now = a.from + (a.to - a.from) * e;
}

static void writeServos() {
  // Two push rods make nod and tilt: both up = nod, opposite = tilt.
  float left  = aNod.now + aTilt.now;
  float right = aNod.now - aTilt.now;
  sPan.write(90 + PAN_SIGN * (int)aPan.now + trimPan);
  sLeft.write(90 + LEFT_SIGN * (int)left + trimLeft);
  sRight.write(90 + RIGHT_SIGN * (int)right + trimRight);
}

// ---------- serial ----------
String line;

static void reply(JsonDocument &out) {
  serializeJson(out, Serial);
  Serial.print('\n');
}

static void replyErr(const char *err) {
  JsonDocument out;
  out["ok"] = false;
  out["err"] = err;
  reply(out);
}

static void handle(const String &s) {
  JsonDocument doc;
  DeserializationError e = deserializeJson(doc, s);
  if (e) { replyErr("bad_json"); return; }
  const char *cmd = doc["cmd"] | "";
  JsonDocument out;
  out["ok"] = true;

  if (!strcmp(cmd, "ping")) {
    out["fw"] = FW_VERSION;
    out["pan"] = aPan.to;
    out["nod"] = aNod.to;
    out["tilt"] = aTilt.to;
    out["mood"] = faceMoodName();
    JsonObject f = out["face"].to<JsonObject>();
    f["ok"] = faceOk();
    if (!faceOk()) {   // why a panel did not start (begin runs before USB is open, so ping repeats it)
      JsonObject er = f["err"].to<JsonObject>();
      er["L"] = facePanelErr(0) ? facePanelErr(0) : "ok";
      er["R"] = facePanelErr(1) ? facePanelErr(1) : "ok";
      er["M"] = facePanelErr(2) ? facePanelErr(2) : "ok";
    }
    f["spi_hz"] = FACE_SPI_HZ;
    f["bl_inv"] = faceBlInvert();
    f["fps"] = faceStats().fps;
    f["eye_flush_s"] = faceStats().eyeFlushPerS;
    f["mouth_flush_s"] = faceStats().mouthFlushPerS;
    f["eye_us"] = faceStats().eyeUs;      // last SPI push time of one eye
    f["mouth_us"] = faceStats().mouthUs;  // last SPI push time of the mouth
    f["eye_rows"] = faceStats().eyeRows;  // rows sent in the last eye push (of 240)
    f["mouth_rows"] = faceStats().mouthRows;  // of 172
    f["draw_us"] = faceStats().drawUs;    // CPU time to draw the canvases of one pass
    f["mouth_src"] = faceMouthSrc();      // 0 none, 1 envelope, 2 fallback
    f["bl"] = faceBacklightPct();         // mouth backlight % (eyes: colour dim)
    f["psram_free"] = ESP.getFreePsram();
  } else if (!strcmp(cmd, "look")) {
    uint32_t ms = doc["ms"] | 400;
    float pan  = clampf(doc["pan"]  | aPan.to,  PAN_MIN,  PAN_MAX);
    float nod  = clampf(doc["nod"]  | aNod.to,  NOD_MIN,  NOD_MAX);
    float tilt = clampf(doc["tilt"] | aTilt.to, TILT_MIN, TILT_MAX);
    startMove(aPan, pan, ms);
    startMove(aNod, nod, ms);
    startMove(aTilt, tilt, ms);
    out["pan"] = pan; out["nod"] = nod; out["tilt"] = tilt;
  } else if (!strcmp(cmd, "face")) {
    const char *mood = doc["mood"] | "";
    if (!faceSet(mood, (doc["job"] | 0) != 0)) { replyErr("unknown_mood"); return; }
    out["mood"] = mood;
  } else if (!strcmp(cmd, "mouth")) {
    if (doc["stop"] | 0) faceMouthStop();
    JsonArrayConst o = doc["o"], w = doc["w"];
    const uint32_t d = doc["d"] | 0, dt = doc["dt"] | 40;
    uint16_t n = 0;
    for (size_t i = 0; i < o.size(); i++) {
      const uint32_t at = d + (uint32_t)i * dt;
      if (!faceMouthPush(at, (uint8_t)(o[i] | 0), (uint8_t)(i < w.size() ? (w[i] | 50) : 50))) break;
      n++;
    }
    if (doc["q"] | 0) return;  // streaming: stay silent so the PC never waits
    out["n"] = n;
  } else if (!strcmp(cmd, "bl")) {
    if (!doc["inv"].isNull()) {
      const bool inv = doc["inv"].is<bool>() ? doc["inv"].as<bool>() : ((doc["inv"] | 0) != 0);
      faceSetBlInvert(inv);
    }
    out["inv"] = faceBlInvert();
    out["bl"] = faceBacklightPct();
  } else if (!strcmp(cmd, "trim")) {
    trimPan = doc["pan"] | trimPan;
    trimLeft = doc["left"] | trimLeft;
    trimRight = doc["right"] | trimRight;
    out["pan"] = trimPan; out["left"] = trimLeft; out["right"] = trimRight;
  } else {
    replyErr("unknown_cmd");
    return;
  }
  reply(out);
}

static void readSerial() {
  while (Serial.available()) {
    char c = (char)Serial.read();
    if (c == '\n') {
      line.trim();
      if (line.length()) handle(line);
      line = "";
    } else if (c != '\r') {
      line += c;
      if (line.length() > 400) { line = ""; replyErr("line_too_long"); }
    }
  }
}

void setup() {
  Serial.begin(115200);
  ESP32PWM::allocateTimer(0);
  ESP32PWM::allocateTimer(1);
  for (Servo *s : {&sPan, &sLeft, &sRight}) s->setPeriodHertz(50);
  sPan.attach(PIN_PAN, 500, 2400);
  sLeft.attach(PIN_LEFT, 500, 2400);
  sRight.attach(PIN_RIGHT, 500, 2400);
  writeServos();  // everything to center on boot
  faceSetYield([] {   // keep head moves smooth while the face pushes pixels
    stepAxis(aPan);
    stepAxis(aNod);
    stepAxis(aTilt);
    writeServos();
  });
  faceBegin();
  faceSet("sleep");
  grilleLedBegin();  // off until mood is "talk" (or the mouth envelope is live)
}

void loop() {
  readSerial();
  stepAxis(aPan);
  stepAxis(aNod);
  stepAxis(aTilt);
  writeServos();
  faceTick();
  if (faceEnvLive()) grilleLedSetEnvelope(faceMouthLevel());  // belly glow follows the voice
  grilleLedTick(faceMoodName());
  delay(4);
}
