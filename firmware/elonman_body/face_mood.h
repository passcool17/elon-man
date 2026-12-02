#pragma once
// Mood names shared by face.h (hardware) and face_anim.h (drawing engine).
// No hardware includes here, so the host simulator can use it too.

#include <stdint.h>
#include <string.h>

enum FaceMood : uint8_t {
  FACE_SLEEP, FACE_IDLE, FACE_LISTEN, FACE_THINK, FACE_TALK, FACE_HAPPY, FACE_ALERT, FACE_ERROR
};

static const char *moodName(FaceMood m) {
  switch (m) {
    case FACE_SLEEP:  return "sleep";
    case FACE_IDLE:   return "idle";
    case FACE_LISTEN: return "listen";
    case FACE_THINK:  return "think";
    case FACE_TALK:   return "talk";
    case FACE_HAPPY:  return "happy";
    case FACE_ALERT:  return "alert";
    case FACE_ERROR:  return "error";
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
  if (!strcmp(s, "error"))  { out = FACE_ERROR;  return true; }
  return false;
}
