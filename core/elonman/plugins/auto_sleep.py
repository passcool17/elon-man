"""Auto sleep: puts Elon Man to sleep after a long time without activity.

Started by the core itself (daemon.serve), no entry needed in ELONMAN_PLUGINS.
After ELONMAN_IDLE_SLEEP_S seconds without activity (default 3600, 0 = off), the face goes to
"sleep" through core.set_face, the same path as "elonman face sleep". mood_broadcast then sends
"sleep" to the mini TV. Any activity while asleep puts the face back to "idle".

Activity:
  - voice: bus events wake_word, barge_in, heard, said, speech_stopped; also while he is speaking
  - mini TV touch: bus event minitv_touch (tap or long)
  - commands received by the core over HTTP (CLI or MCP): say, look, face, snap, ...
    except the read-only commands status, events and ping, which neither reset the timer nor wake
Not activity: the mood_broadcast heartbeat (UDP only), plugin's own "face" log events,
vision events, wake_near, errors, and the core's own face changes (voice loop, startup).

A manual "face" command counts as activity but keeps the face it set (a manual "face sleep"
stays asleep). Once asleep, it does not set "sleep" again until something woke it.

Setting (core/.env, optional):
  ELONMAN_IDLE_SLEEP_S  seconds without activity before sleep (default 3600; 0 = off)
"""
import threading
import time

from .. import config

TICK_S = 1.0
VOICE_EVENTS = {"wake_word", "barge_in", "heard", "said", "speech_stopped"}
TOUCH_EVENTS = {"minitv_touch"}
READ_ONLY_CMDS = {"status", "events", "ping"}   # reading state is not activity


def start(core, clock=time.monotonic):
    a = AutoSleep(core, clock)
    if a.delay <= 0:
        print("[auto_sleep] off (ELONMAN_IDLE_SLEEP_S=0)")
        return a
    core.bus.on("*", a.on_event)
    a.wrap_handle()
    threading.Thread(target=a.run, daemon=True, name="auto_sleep").start()
    print(f"[auto_sleep] face sleep after {a.delay:g} s without activity")
    return a


class AutoSleep:
    def __init__(self, core, clock=time.monotonic):
        self.core = core
        self.clock = clock
        self.delay = config.get_float("ELONMAN_IDLE_SLEEP_S", 3600.0)
        self.lock = threading.Lock()
        self.last_activity = clock()
        self.asleep = False          # True from going to sleep until the next activity
        self._orig_handle = None

    # ---- activity ----
    def _mood(self):
        return (getattr(self.core, "state", None) or {}).get("mood")

    def activity(self, wake=True):
        """Record activity. While asleep, wake to idle unless the caller set the face itself."""
        with self.lock:
            self.last_activity = self.clock()
            asleep, self.asleep = self.asleep, False
            if not (asleep and wake and self._mood() == "sleep"):
                return
            try:
                self.core.set_face("idle")
            except Exception as e:
                print(f"[auto_sleep] wake failed: {e}")
                return
        self._log("idle", "sleep", "wake")

    def on_event(self, ev):
        if ev.get("type") in VOICE_EVENTS or ev.get("type") in TOUCH_EVENTS:
            self.activity()

    def wrap_handle(self):
        core = self.core
        orig = core.handle
        self._orig_handle = orig

        def handle(req, *a, **kw):
            try:
                return orig(req, *a, **kw)
            finally:
                cmd = str((req or {}).get("cmd", ""))
                if cmd not in READ_ONLY_CMDS:
                    # a face command already set the face: count it, but do not override it
                    self.activity(wake=cmd != "face")

        core.handle = handle

    def _speaking(self):
        try:
            return bool(self.core.speaker.speaking())
        except Exception:
            return False

    # ---- timer ----
    def tick(self):
        if self.delay <= 0:
            return
        now = self.clock()
        if self._speaking():
            with self.lock:
                self.last_activity = now
            return
        with self.lock:
            if self.asleep or now - self.last_activity < self.delay:
                return
            self.asleep = True
            if self._mood() == "sleep":
                return               # already asleep (manual face sleep)
            try:
                self.core.set_face("sleep")
            except Exception as e:
                print(f"[auto_sleep] sleep failed: {e}")
                self.asleep = False
                return
        self._log("sleep", None, "sleep")

    def _log(self, mood, prev, action):
        """Face changes are not logged by the core; record them so elonman events shows them."""
        try:
            self.core.bus.emit("face", mood=mood, by="auto_sleep", action=action)
        except Exception as e:
            print(f"[auto_sleep] bus emit failed: {e}")

    def run(self):
        while True:
            try:
                self.tick()
            except Exception as e:
                print(f"[auto_sleep] tick failed: {e}")
            time.sleep(TICK_S)
