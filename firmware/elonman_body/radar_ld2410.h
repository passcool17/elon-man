#pragma once
// HLK-LD2410C 24 GHz presence radar on a spare UART. Reads frames, debounces,
// and pushes one JSON line per change to the core over the same USB serial the
// commands use (lines start with {"evt":...}; replies start with {"ok":...}).
//
// Off-safe: set RADAR_ENABLE 0, or just don't wire it. A silent sensor is
// reported as ok=0 and never produces presence changes.
//
// Everything here can be overridden before this header is included
// (config.h comes first in elonman_body.ino, or use -DRADAR_...=).
//
// Pins: RADAR_RX_PIN/RADAR_TX_PIN approved by Pascal 2026-12-01
// (see docs/radar-ld2410c.md). RADAR_OUT_PIN 2 is the pin already reserved in
// docs/03-wiring.md.
#include <Arduino.h>
#include <ArduinoJson.h>
#include "ld2410_parser.h"

#ifndef RADAR_ENABLE
#define RADAR_ENABLE 1
#endif
#ifndef RADAR_RX_PIN
#define RADAR_RX_PIN 1        // ESP32 RX  <- LD2410C TX   (approved 2026-12-01)
#endif
#ifndef RADAR_TX_PIN
#define RADAR_TX_PIN 40       // ESP32 TX  -> LD2410C RX   (approved 2026-12-01)
#endif
#ifndef RADAR_OUT_PIN
#define RADAR_OUT_PIN 2       // LD2410C OUT, 3.3 V logic, high = presence. -1 = not wired
#endif
#ifndef RADAR_BAUD
#define RADAR_BAUD 256000UL   // factory default of the LD2410C
#endif
#ifndef RADAR_ARRIVE_MS
#define RADAR_ARRIVE_MS 1500  // someone must be seen this long to count as arrived
#endif
#ifndef RADAR_LEAVE_MS
#define RADAR_LEAVE_MS 5000   // nobody for this long = left (the core adds the long sleep timer)
#endif
#ifndef RADAR_MAX_CM
#define RADAR_MAX_CM 250      // ignore targets farther than this (desk use)
#endif
#ifndef RADAR_DEAD_MS
#define RADAR_DEAD_MS 3000    // no frame for this long = sensor missing
#endif
#ifndef RADAR_BEAT_MS
#define RADAR_BEAT_MS 10000   // state resend, so the core resyncs after a restart
#endif

#if RADAR_ENABLE
static PresenceTracker gRadarTrk;
static Ld2410Parser    gRadarParser;
static uint32_t        gRadarStartMs = 0, gRadarBeatMs = 0;
static bool            gRadarEng = false;
static uint16_t        gRadarLastAckCmd = 0, gRadarLastAckStatus = 0xFFFF;

static const char *radarTargetName(uint8_t s) {
  switch (s) { case 1: return "moving"; case 2: return "static"; case 3: return "both"; default: return "none"; }
}

static void radarSendCmd(uint16_t cmd, const uint8_t *val, uint8_t n) {
  uint8_t out[16];
  size_t len = Ld2410Parser::buildCmd(out, cmd, val, n);
  Serial1.write(out, len);
  Serial1.flush();
}

// Engineering mode adds per-gate energies to every frame (for tuning).
// The sensor stops reporting while it is in config mode, so the sequence
// is: enable config, set mode, end config.
static void radarSetEngineering(bool on) {
  const uint8_t one[2] = {0x01, 0x00};
  radarSendCmd(0x00FF, one, 2);
  delay(40);
  radarSendCmd(on ? 0x0062 : 0x0063, nullptr, 0);
  delay(40);
  radarSendCmd(0x00FE, nullptr, 0);
  gRadarEng = on;
}

static void radarEmit(const char *evt, const char *why) {
  const Ld2410Frame &f = gRadarTrk.last;
  char buf[240];
  if (!strcmp(evt, "radar")) {
    snprintf(buf, sizeof buf, "{\"evt\":\"radar\",\"ok\":%d,\"ms\":%lu}",
             gRadarTrk.ok ? 1 : 0, (unsigned long)millis());
  } else {
    int out = RADAR_OUT_PIN >= 0 ? digitalRead(RADAR_OUT_PIN) : -1;
    snprintf(buf, sizeof buf,
             "{\"evt\":\"presence\",\"present\":%d,\"why\":\"%s\",\"ok\":%d,\"target\":\"%s\","
             "\"dist\":%u,\"mov_cm\":%u,\"mov_e\":%u,\"sta_cm\":%u,\"sta_e\":%u,\"out\":%d,\"ms\":%lu}",
             gRadarTrk.present ? 1 : 0, why, gRadarTrk.ok ? 1 : 0, radarTargetName(f.state),
             f.detectCm, f.moveCm, f.moveEnergy, f.staticCm, f.staticEnergy, out,
             (unsigned long)millis());
  }
  Serial.println(buf);
}

static void radarBegin() {
  gRadarTrk.arriveMs = RADAR_ARRIVE_MS;
  gRadarTrk.leaveMs = RADAR_LEAVE_MS;
  gRadarTrk.deadMs = RADAR_DEAD_MS;
  gRadarTrk.maxCm = RADAR_MAX_CM;
  if (RADAR_OUT_PIN >= 0) pinMode(RADAR_OUT_PIN, INPUT_PULLDOWN);
  Serial1.setRxBufferSize(1024);
  Serial1.begin(RADAR_BAUD, SERIAL_8N1, RADAR_RX_PIN, RADAR_TX_PIN);
  gRadarStartMs = millis();
  gRadarBeatMs = millis();
}

static void radarTick() {
  uint32_t now = millis();
  int guard = 512;  // never starve the servo loop
  while (guard-- > 0 && Serial1.available()) {
    Ld2410Parser::Kind k = gRadarParser.feed((uint8_t)Serial1.read());
    if (k == Ld2410Parser::DATA) {
      gRadarTrk.update(now, gRadarParser.frame);
    } else if (k == Ld2410Parser::ACK) {
      gRadarLastAckCmd = gRadarParser.ack.cmd;
      gRadarLastAckStatus = gRadarParser.ack.status;
    }
  }
  gRadarTrk.tick(now, gRadarStartMs);
  if (gRadarTrk.takeChanged()) {
    // A flip of ok alone (sensor appeared or died) is reported as "radar".
    static bool lastPresent = false, lastOk = false;
    if (gRadarTrk.ok != lastOk) {
      lastOk = gRadarTrk.ok;
      radarEmit("radar", "");
      if (gRadarTrk.ok) radarEmit("presence", "sync");  // tell the core the starting state now
    }
    if (gRadarTrk.present != lastPresent) {
      lastPresent = gRadarTrk.present;
      radarEmit("presence", gRadarTrk.present ? "arrive" : "leave");
    }
    gRadarBeatMs = now;
  } else if (now - gRadarBeatMs >= RADAR_BEAT_MS) {
    gRadarBeatMs = now;
    if (gRadarTrk.ok) radarEmit("presence", "beat"); else radarEmit("radar", "");
  }
}

// Adds the radar block to a reply ({"cmd":"radar"} and ping).
static void radarFill(JsonObject o) {
  const Ld2410Frame &f = gRadarTrk.last;
  o["enabled"] = true;
  o["ok"] = gRadarTrk.ok;
  o["present"] = gRadarTrk.present;
  o["target"] = radarTargetName(f.state);
  o["dist"] = f.detectCm;
  o["mov_cm"] = f.moveCm;  o["mov_e"] = f.moveEnergy;
  o["sta_cm"] = f.staticCm; o["sta_e"] = f.staticEnergy;
  o["out"] = RADAR_OUT_PIN >= 0 ? digitalRead(RADAR_OUT_PIN) : -1;
  o["frames"] = gRadarParser.framesOk;
  o["bad_frames"] = gRadarParser.framesBad;
  o["eng"] = gRadarEng;
  o["ack_cmd"] = gRadarLastAckCmd;
  o["ack_status"] = gRadarLastAckStatus;
  o["rx_pin"] = RADAR_RX_PIN; o["tx_pin"] = RADAR_TX_PIN; o["out_pin"] = RADAR_OUT_PIN;
  if (gRadarEng && f.hasGates) {
    JsonArray m = o["gate_mov"].to<JsonArray>();
    for (uint8_t i = 0; i <= f.maxMoveGate; i++) m.add(f.moveGate[i]);
    JsonArray s = o["gate_sta"].to<JsonArray>();
    for (uint8_t i = 0; i <= f.maxStaticGate; i++) s.add(f.staticGate[i]);
  }
}
#else
static void radarBegin() {}
static void radarTick() {}
static void radarSetEngineering(bool) {}
static void radarFill(JsonObject o) { o["enabled"] = false; }
#endif
