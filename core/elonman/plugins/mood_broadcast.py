"""Mood broadcast: tells the mini TV on the LAN what Elon Man is doing. One way only.

UDP broadcast to 255.255.255.255:ELONMAN_MOOD_PORT (default 47017), one JSON line per packet:
  {"v":1,"src":"elonman","state":"idle|listening|thinking|speaking|happy|sleep|error","seq":n,"ts":unix}
Sent on every state change and every 2 s as a heartbeat. The TV shows offline after 6 s without a packet.
No socket is bound, nothing is received, no command is accepted. Network errors never reach the daemon.

Settings (core/.env, optional):
  ELONMAN_MOOD_PORT  UDP port (default 47017)
  ELONMAN_MOOD_ADDR  destination (default 255.255.255.255; e.g. the TV's IP for unicast)
"""
import json
import socket
import threading
import time

from .. import config

HEARTBEAT_S = 2.0
TICK_S = 0.1
ERROR_S = 10.0         # an error stays this long, then the normal state comes back
STUCK_LISTEN_S = 30.0  # listening/thinking with nothing after it falls back to idle
STUCK_THINK_S = 120.0

FROM_EVENT = {"wake_word": "listening", "heard": "thinking", "said": "speaking",
              "speech_stopped": "idle", "barge_in": "listening"}
ERRORS = {"plugin_failed", "brain_error", "speech_error"}


def start(core):
    b = Broadcaster(core)
    core.bus.on("*", b.on_event)
    threading.Thread(target=b.run, daemon=True, name="mood_broadcast").start()
    return b


class Broadcaster:
    def __init__(self, core):
        self.core = core
        self.addr = config.get("ELONMAN_MOOD_ADDR", "255.255.255.255") or "255.255.255.255"
        self.port = config.get_int("ELONMAN_MOOD_PORT", 47017)
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        self.lock = threading.Lock()
        self.phase, self.phase_t = "idle", 0.0
        self.last_mood = self._mood()
        self.error_t = None
        self.seq = 0
        self.sent_state, self.sent_t = None, 0.0
        self.fail_logged = False

    # ---- state from the bus ----
    def on_event(self, ev):
        kind, now = ev["type"], time.monotonic()
        with self.lock:
            if kind in FROM_EVENT:
                self.phase, self.phase_t = FROM_EVENT[kind], now
            elif kind in ERRORS:
                self.error_t = now

    def _mood(self):
        return (getattr(self.core, "state", None) or {}).get("mood")

    def _body_lost(self):
        ser = getattr(self.core.body, "ser", None)   # real body only; the fake body has no serial port
        if ser is None:
            return False
        try:
            return not ser.is_open
        except Exception:
            return True

    def state(self, now):
        with self.lock:
            if self._body_lost() or (self.error_t is not None and now - self.error_t < ERROR_S):
                return "error"
        try:
            if self.core.speaker.speaking():
                return "speaking"
        except Exception:
            pass
        with self.lock:
            mood = self._mood()
            if self.phase == "speaking":          # speech ended (said is emitted when speech starts)
                self.phase = "idle"
            if mood != self.last_mood and mood in ("idle", "sleep") \
                    and self.phase in ("listening", "thinking"):
                self.phase = "idle"               # the voice loop gave up (nothing heard / empty text)
            self.last_mood = mood
            age = now - self.phase_t
            if (self.phase == "listening" and age > STUCK_LISTEN_S) or \
                    (self.phase == "thinking" and age > STUCK_THINK_S):
                self.phase = "idle"
            if mood in ("happy", "sleep") and self.phase == "idle":
                return mood                  # robot face happy / asleep
            return self.phase

    # ---- sending ----
    def send(self, state, now):
        self.seq += 1
        pkt = json.dumps({"v": 1, "src": "elonman", "state": state, "seq": self.seq,
                          "ts": int(time.time())}, separators=(",", ":"))
        self.sent_state, self.sent_t = state, now
        try:
            self.sock.sendto(pkt.encode(), (self.addr, self.port))
            self.fail_logged = False
        except OSError as e:
            if not self.fail_logged:
                print(f"[mood_broadcast] send failed: {e}")
                self.fail_logged = True

    def tick(self):
        now = time.monotonic()
        s = self.state(now)
        if s != self.sent_state or now - self.sent_t >= HEARTBEAT_S:
            self.send(s, now)

    def run(self):
        while True:
            try:
                self.tick()
            except Exception as e:
                print(f"[mood_broadcast] tick failed: {e}")
            time.sleep(TICK_S)
