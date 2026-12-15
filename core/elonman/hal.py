"""Hardware layer. The only code that touches the serial port.

Everything above this file only knows look(), face() and ping().
Swap the servos or the screen and nothing above changes.
"""
import json
import termios
import threading
import time

import serial  # pyserial

RECONNECT_COOLDOWN_S = 2.0
# termios.error is not an OSError; a stale fd raises it as (5, 'Input/output error')
LINK_ERRORS = (OSError, termios.error, serial.SerialException)


class BodyDisconnected(ConnectionError):
    """The USB serial link to the body is down. ping() raises it; look() and face() do not."""


class Body:
    def __init__(self, port: str, baud: int = 115200):
        self._port = port
        self._baud = baud
        self.ser = None
        self._lock = threading.Lock()
        self._next_try = 0.0
        self._down = False
        self._open()  # a missing cable at startup no longer stops the core; _send retries later

    def _close(self):
        ser, self.ser = self.ser, None
        if ser is not None:
            try:
                ser.close()
            except Exception:
                pass

    def _lost(self, err):
        """The cable was unplugged: drop the stale handle and wait before trying again."""
        self._close()
        self._next_try = time.monotonic() + RECONNECT_COOLDOWN_S
        if not self._down:
            self._down = True
            print(f"[body] USB serial lost ({type(err).__name__}: {err}); face and look skipped until it is back")

    def _open(self) -> bool:
        ser = None
        try:
            ser = serial.Serial(self._port, self._baud, timeout=1.0)
            time.sleep(2.0)  # most ESP32 boards reset when the port opens
            ser.reset_input_buffer()
        except LINK_ERRORS as e:
            if ser is not None:  # opened, but the board vanished right after
                try:
                    ser.close()
                except Exception:
                    pass
            self._lost(e)
            return False
        self.ser = ser
        if self._down:
            print(f"[body] USB serial reconnected on {self._port}")
        self._down = False
        return True

    def _send(self, obj: dict) -> dict:
        with self._lock:
            if self.ser is None and (time.monotonic() < self._next_try or not self._open()):
                raise BodyDisconnected(f"body not connected on {self._port}")
            try:
                self.ser.reset_input_buffer()
                self.ser.write((json.dumps(obj) + "\n").encode())
                raw = self.ser.readline().decode(errors="ignore").strip()
            except LINK_ERRORS as e:
                self._lost(e)
                raise BodyDisconnected(f"body disconnected on {self._port}: {e}") from e
        if not raw:
            raise TimeoutError("no reply from the body (check the USB cable and the port)")
        reply = json.loads(raw)
        if not reply.get("ok"):
            raise RuntimeError(f"body said: {reply.get('err', reply)}")
        return reply

    def ping(self) -> dict:
        return self._send({"cmd": "ping"})

    def look(self, pan: float, nod: float, tilt: float = 0, ms: int = 400) -> dict:
        try:
            return self._send({"cmd": "look", "pan": round(pan, 1), "nod": round(nod, 1), "tilt": round(tilt, 1), "ms": int(ms)})
        except BodyDisconnected as e:
            return {"ok": False, "err": str(e)}  # callers (voice, speech) do not catch body errors

    def face(self, mood: str) -> dict:
        try:
            return self._send({"cmd": "face", "mood": mood})
        except BodyDisconnected as e:
            return {"ok": False, "err": str(e)}


class FakeBody:
    """Stands in for the robot before the parts arrive."""

    def __init__(self):
        self.state = {"pan": 0, "nod": 0, "tilt": 0, "mood": "sleep"}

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
