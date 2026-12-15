"""Mini TV touch: receives touch events from the Freenove mini TV and reacts on the robot.

Listens on UDP 0.0.0.0:ELONMAN_TOUCH_PORT (default 47018), unicast or broadcast. Accepts only
one-line JSON, at most 512 bytes:
  {"v":1,"src":"minitv","event":"tap|long","seq":n,"ts":unix}      seq and ts optional
Everything else is dropped silently. Nothing is ever sent back, no other command is run.

  long -> face happy for 3 s, then the previous face comes back (unless something else changed
          the face meanwhile). Optional short sentence if ELONMAN_TOUCH_SAY is set (off by default).
  tap  -> logged + bus event "minitv_touch" only (the body has no blink command; changing the
          face would fight the voice loop).

Dedup: a seq <= the last seq from the same sender is dropped, unless 10 s passed since the last
valid packet of that sender (the TV restarts its seq at 0).
Rate limit: at most 1 accepted event per second; a long never restarts a running long reaction.

Settings (core/.env, optional):
  ELONMAN_TOUCH_PORT      UDP port (default 47018)
  ELONMAN_TOUCH_LAN_ONLY  1 (default) = only 10/8, 172.16/12, 192.168/16, 127/8 sources; 0 = any
  ELONMAN_TOUCH_SAY       text spoken on long (default empty = silent)
"""
import ipaddress
import json
import socket
import threading
import time

from .. import config

MAX_BYTES = 512
HAPPY_S = 3.0
RATE_S = 1.0
RESTART_GAP_S = 10.0
EVENTS = ("tap", "long")
LAN = [ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "127.0.0.0/8")]


def parse(data: bytes):
    """Return (event, seq or None) for a valid packet, else None."""
    if not data or len(data) > MAX_BYTES:
        return None
    try:
        obj = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, RecursionError):
        return None
    if not isinstance(obj, dict):
        return None
    v = obj.get("v")
    if type(v) is not int or v != 1 or obj.get("src") != "minitv":
        return None
    ev = obj.get("event")
    if ev not in EVENTS:
        return None
    seq = obj.get("seq")
    if type(seq) is not int:
        seq = None
    return ev, seq


def is_lan(ip: str) -> bool:
    try:
        a = ipaddress.ip_address(ip)
    except ValueError:
        return False
    if isinstance(a, ipaddress.IPv6Address) and a.ipv4_mapped:
        a = a.ipv4_mapped
    return any(a in n for n in LAN)


def start(core):
    t = TouchListener(core)
    t.bind()
    return t


class TouchListener:
    def __init__(self, core, clock=time.monotonic):
        self.core = core
        self.clock = clock
        self.port = config.get_int("ELONMAN_TOUCH_PORT", 47018)
        self.lan_only = config.get("ELONMAN_TOUCH_LAN_ONLY", "1") != "0"
        self.say_text = config.get("ELONMAN_TOUCH_SAY", "")[:200]
        self.lock = threading.Lock()
        self.senders = {}            # ip -> [last seq, time of last valid packet]
        self.last_accept = None
        self.react_until = None      # end of the running long reaction
        self.prev_mood = None
        self.timer = None
        self.sock = None
        self.counts = {"accepted": 0, "dropped": 0}

    def bind(self):
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            s.bind(("0.0.0.0", self.port))
            s.settimeout(1.0)
        except OSError as e:
            print(f"[minitv_touch] cannot listen on UDP {self.port}: {e}")
            return False
        self.sock = s
        threading.Thread(target=self.run, daemon=True, name="minitv_touch").start()
        print(f"[minitv_touch] listening on UDP 0.0.0.0:{self.port}")
        return True

    def run(self):
        while True:
            try:
                data, addr = self.sock.recvfrom(2048)
            except socket.timeout:
                continue
            except OSError as e:
                print(f"[minitv_touch] receive failed: {e}")
                time.sleep(1.0)
                continue
            try:
                self.handle(data, addr[0])
            except Exception as e:
                print(f"[minitv_touch] packet failed: {e}")

    # ---- filtering ----
    def handle(self, data: bytes, ip: str):
        now = self.clock()
        if self.lan_only and not is_lan(ip):
            return self._drop()
        p = parse(data)
        if p is None:
            return self._drop()
        ev, seq = p
        with self.lock:
            last = self.senders.get(ip)
            if seq is not None and last is not None and last[0] is not None \
                    and seq <= last[0] and now - last[1] <= RESTART_GAP_S:
                return self._drop()
            self.senders[ip] = [seq if seq is not None else (last[0] if last else None), now]
            if len(self.senders) > 64:
                self.senders.pop(next(iter(self.senders)))
            if self.last_accept is not None and now - self.last_accept < RATE_S:
                return self._drop()
            if ev == "long" and self.react_until is not None:
                return self._drop()
            self.last_accept = now
            self.counts["accepted"] += 1
        try:
            self.core.bus.emit("minitv_touch", event=ev, seq=seq, ip=ip)
        except Exception as e:
            print(f"[minitv_touch] bus emit failed: {e}")
        if ev == "long":
            self._long()
        else:
            print(f"[minitv_touch] tap from {ip}")
        return True

    def _drop(self):
        self.counts["dropped"] += 1
        return False

    # ---- reactions ----
    def _mood(self):
        return (getattr(self.core, "state", None) or {}).get("mood")

    def _long(self):
        with self.lock:
            prev = self._mood()
            try:
                self.core.set_face("happy")
            except Exception as e:
                print(f"[minitv_touch] face happy failed: {e}")
                return
            self.prev_mood = prev
            self.react_until = self.clock() + HAPPY_S
            self.timer = threading.Timer(HAPPY_S, self._restore)
            self.timer.daemon = True
            self.timer.start()
        self._log_face("happy", prev)
        if self.say_text:
            try:
                if not self.core.speaker.speaking():
                    self.core.speaker.say(self.say_text)
            except Exception as e:
                print(f"[minitv_touch] say failed: {e}")

    def _restore(self):
        with self.lock:
            prev, self.react_until = self.prev_mood, None
            if prev is None or prev == "happy":
                return
            if self._mood() != "happy":
                return            # something else changed the face meanwhile: leave it
        try:
            self.core.set_face(prev)
        except Exception as e:
            print(f"[minitv_touch] restore face failed: {e}")
            return
        self._log_face(prev, "happy")

    def _log_face(self, mood, prev):
        """Face changes are not logged by the core; record them so `elonman events` shows them."""
        try:
            self.core.bus.emit("face", mood=mood, **{"from": prev}, by="minitv_touch")
        except Exception as e:
            print(f"[minitv_touch] bus emit failed: {e}")
