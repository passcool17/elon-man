"""Hardware layer. The only code that touches the serial port.

Everything above this file only knows look(), face() and ping().
Swap the servos or the screen and nothing above changes.
"""
import json
import threading
import time
from collections import deque


class Body:
    def __init__(self, port: str, baud: int = 115200, ser=None, settle: float = 2.0):
        if ser is None:
            import serial  # pyserial

            ser = serial.Serial(port, baud, timeout=1.0)
        self.ser = ser
        time.sleep(settle)  # most ESP32 boards reset when the port opens
        self.ser.reset_input_buffer()
        self._lock = threading.Lock()
        # Unsolicited lines from the firmware ({"evt": ...}, e.g. radar presence).
        # They are queued here and handled by a plugin thread, never inside _send,
        # because handling one may call back into the body.
        self._events = deque(maxlen=200)

    def _take_line(self, raw: str):
        """Return a parsed reply dict, or None if the line was an event or noise."""
        raw = raw.strip()
        if not raw:
            return None
        try:
            obj = json.loads(raw)
        except json.JSONDecodeError:
            return None
        if not isinstance(obj, dict):
            return None
        if "evt" in obj:
            self._events.append(obj)
            return None
        return obj

    def _send(self, obj: dict) -> dict:
        with self._lock:
            # Keep events that arrived before this command; drop stale replies/noise.
            while self.ser.in_waiting:
                self._take_line(self.ser.readline().decode(errors="ignore"))
            self.ser.write((json.dumps(obj) + "\n").encode())
            reply = None
            for _ in range(20):  # events can arrive between our command and its reply
                raw = self.ser.readline().decode(errors="ignore")
                if not raw.strip():
                    break  # timeout
                reply = self._take_line(raw)
                if reply is not None:
                    break
        if reply is None:
            raise TimeoutError("no reply from the body (check the USB cable and the port)")
        if not reply.get("ok"):
            raise RuntimeError(f"body said: {reply.get('err', reply)}")
        return reply

    def poll(self):
        """Read pending serial lines into the event queue. Cheap; call a few times a second."""
        with self._lock:
            while self.ser.in_waiting:
                self._take_line(self.ser.readline().decode(errors="ignore"))

    def pop_events(self) -> list:
        out = []
        while self._events:
            out.append(self._events.popleft())
        return out

    def radar(self, eng=None) -> dict:
        req = {"cmd": "radar"}
        if eng is not None:
            req["eng"] = 1 if eng else 0
        return self._send(req)

    def ping(self) -> dict:
        return self._send({"cmd": "ping"})

    def look(self, pan: float, nod: float, tilt: float = 0, ms: int = 400) -> dict:
        return self._send({"cmd": "look", "pan": round(pan, 1), "nod": round(nod, 1), "tilt": round(tilt, 1), "ms": int(ms)})

    def face(self, mood: str) -> dict:
        return self._send({"cmd": "face", "mood": mood})


class FakeBody:
    """Stands in for the robot before the parts arrive."""

    def __init__(self):
        self.state = {"pan": 0, "nod": 0, "tilt": 0, "mood": "sleep"}
        self._events = deque(maxlen=200)

    def poll(self):
        pass

    def pop_events(self):
        out = list(self._events)
        self._events.clear()
        return out

    def radar(self, eng=None):
        return {"ok": True, "radar": {"enabled": False}}

    def inject_event(self, ev: dict):
        """Tests and demos: act as if the firmware sent this line."""
        self._events.append(ev)

    def ping(self):
        return {"ok": True, "fw": "fake", **self.state}

    def look(self, pan, nod, tilt=0, ms=400):
        self.state.update(pan=pan, nod=nod, tilt=tilt)
        print(f"[fake body] look pan={pan:.0f} nod={nod:.0f} tilt={tilt:.0f} over {ms} ms")
        return {"ok": True}

    def face(self, mood):
        self.state["mood"] = mood
        print(f"[fake body] face {mood}")
        return {"ok": True}


def open_body(port: str):
    if not port or port == "fake":
        return FakeBody()
    return Body(port)
