"""Presence: LD2410C radar events -> wake and greet on arrival, sleep when the desk is empty.

The body firmware debounces the radar and sends one JSON line per change:
  {"evt":"presence","present":1,"why":"arrive|leave|sync|beat","ok":1,"dist":87,...}
  {"evt":"radar","ok":0}           sensor silent or missing
This plugin turns those into behavior. Nothing here touches policy.yaml: it only
uses the face and speech the core already owns (core.set_face, core.speaker.say).

Off-safe: if the plugin is not in ELONMAN_PLUGINS, or PRESENCE_ENABLE=0, or the
radar never reports (not wired, ok=0), nothing happens: no greeting, no sleep.
"""
import json
import threading
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from .. import config

# Events that mean "someone is using the robot": they hold off the sleep timer.
ACTIVITY_EVENTS = {"wake_word", "heard", "said", "barge_in", "person_entered"}
BUSY_MOODS = {"listen", "think", "talk"}


@dataclass
class PresenceConfig:
    enabled: bool = True
    greet_text: str = ""             # "" = Bonjour/Bonsoir Pascal by time of day; PRESENCE_GREET_TEXT overrides
    greet_cooldown_s: float = 30 * 60
    greet_hours: tuple = (7, 22)     # greet out loud only inside [start, end) local hours
    min_absent_s: float = 60.0       # must have been away this long before a new arrival is greeted
    sleep_after_s: float = 5 * 60    # nobody for this long -> sleep face
    max_cm: int = 250                # core-side distance filter, tunable without reflashing
    tick_s: float = 0.2

    @classmethod
    def from_env(cls):
        def hours(raw, default):
            try:
                a, b = [int(x) for x in raw.split("-")]
                return (a, b)
            except ValueError:
                return default

        return cls(
            enabled=config.get("PRESENCE_ENABLE", "1") not in ("0", "false", "no", ""),
            greet_text=config.get("PRESENCE_GREET_TEXT", ""),
            greet_cooldown_s=60.0 * config.get_float("PRESENCE_GREET_COOLDOWN_MIN", 30.0),
            greet_hours=hours(config.get("PRESENCE_GREET_HOURS", "07-22"), (7, 22)),
            min_absent_s=config.get_float("PRESENCE_MIN_ABSENT_S", 60.0),
            sleep_after_s=config.get_float("PRESENCE_SLEEP_AFTER_S", 300.0),
            max_cm=config.get_int("PRESENCE_MAX_CM", 250),
        )


class Presence:
    """The decision logic. No threads and no clock of its own, so tests drive it."""

    def __init__(self, core, cfg: PresenceConfig, clock=time.time, now_dt=datetime.now, state_path: Path = None):
        self.core = core
        self.cfg = cfg
        self.clock = clock
        self.now_dt = now_dt
        self.state_path = state_path
        self.radar_ok = None            # None until the firmware says
        self.present = None             # None = unknown, True, False
        self.absent_since = None
        self.absent_from_start = False  # first state we saw was "nobody": treat as away long enough
        self.last_activity = clock()
        self.asleep = False
        self.last_greet = self._load_last_greet()
        self._set_state()

    # ---- persistence: a restart must not forget a greeting ----
    def _load_last_greet(self) -> float:
        try:
            return float(json.loads(self.state_path.read_text())["last_greet"])
        except Exception:
            return 0.0

    def _save_last_greet(self):
        if not self.state_path:
            return
        try:
            self.state_path.write_text(json.dumps({"last_greet": self.last_greet}))
        except OSError:
            pass

    def _set_state(self):
        name = {None: "unknown", True: "present", False: "absent"}[self.present]
        if not self.radar_ok:
            name = "unknown"
        self.core.state["presence"] = name
        self.core.state["asleep"] = self.asleep

    # ---- inputs ----
    def on_bus_event(self, ev: dict):
        if ev.get("type") in ACTIVITY_EVENTS:
            self.last_activity = self.clock()

    def handle_event(self, ev: dict):
        kind = ev.get("evt")
        if kind == "radar":
            self._radar_ok(bool(ev.get("ok")))
        elif kind == "presence":
            self._radar_ok(bool(ev.get("ok", 1)))
            if self.radar_ok:
                self._presence(bool(ev.get("present")), ev)
        self._set_state()

    def _radar_ok(self, ok: bool):
        if ok == self.radar_ok:
            return
        self.radar_ok = ok
        if not ok:
            # Sensor missing or silent: forget the state, never act on stale data.
            self.present = None
            self.absent_since = None
            self.absent_from_start = False
            self.core.bus.emit("radar_missing")
        else:
            self.core.bus.emit("radar_ok")

    def _presence(self, present: bool, ev: dict):
        dist = ev.get("dist")
        if present and isinstance(dist, (int, float)) and dist > self.cfg.max_cm:
            present = False
        now = self.clock()
        prev = self.present
        if present == prev:
            return
        self.present = present
        if present:
            if self.absent_from_start:
                was_away_s = float("inf")
            else:
                was_away_s = (now - self.absent_since) if self.absent_since is not None else None
            self.absent_since = None
            self.absent_from_start = False
            self.last_activity = now
            self.core.bus.emit("presence_arrived", dist=dist, target=ev.get("target"))
            if prev is None:
                # First thing we learn is "he is here" (core or sensor just started): wake
                # silently, never greet on a guess.
                self._wake(greet=False)
            else:
                self._wake(greet=was_away_s is not None and was_away_s >= self.cfg.min_absent_s)
        else:
            self.absent_since = now
            self.absent_from_start = prev is None
            self.core.bus.emit("presence_left")

    # ---- outputs ----
    def _mood(self):
        return self.core.state.get("mood")

    def _greeting(self) -> str:
        if self.cfg.greet_text:
            return self.cfg.greet_text
        return "Bonjour Pascal." if self.now_dt().hour < 18 else "Bonsoir Pascal."

    def _may_greet_now(self) -> bool:
        start, end = self.cfg.greet_hours
        h = self.now_dt().hour
        in_hours = (start <= h < end) if start <= end else (h >= start or h < end)
        if not in_hours:
            return False
        if self.clock() - self.last_greet < self.cfg.greet_cooldown_s:
            return False
        if self.core.speaker.speaking() or self._mood() in BUSY_MOODS:
            return False  # already in a conversation
        return True

    def _wake(self, greet: bool):
        was_asleep = self.asleep or self._mood() == "sleep"
        self.asleep = False
        if greet and self._may_greet_now():
            self.last_greet = self.clock()
            self._save_last_greet()
            text = self._greeting()
            self.core.bus.emit("presence_greet", text=text)
            self.core.speaker.say(text)       # sets the talk face, back to idle when done
        elif was_asleep:
            self.core.set_face("idle")

    def tick(self):
        """Call every few hundred ms: runs the sleep timer."""
        if not self.cfg.enabled or self.present is not False or self.asleep:
            return
        now = self.clock()
        if now - max(self.absent_since or 0, self.last_activity) < self.cfg.sleep_after_s:
            return
        if self.core.speaker.speaking() or self._mood() in BUSY_MOODS:
            return
        self.asleep = True
        self.core.bus.emit("presence_sleep")
        if self._mood() != "sleep":
            self.core.set_face("sleep")
        self._set_state()
        # A conversation started from across the room ends in "idle": re-arm the timer.

    def rearm_if_woken(self):
        """If a wake word brought the face back while nobody is at the desk, sleep again later."""
        if self.asleep and self._mood() not in ("sleep",) and self.present is False:
            self.asleep = False


def _run(core, pres: Presence):
    while True:
        try:
            core.body.poll()
            for ev in core.body.pop_events():
                pres.handle_event(ev)
            pres.rearm_if_woken()
            pres.tick()
        except Exception as e:  # a bad line or a body hiccup must not kill the loop
            print(f"[presence] {e}")
            time.sleep(1.0)
        time.sleep(pres.cfg.tick_s)


def start(core):
    cfg = PresenceConfig.from_env()
    if not cfg.enabled:
        core.bus.emit("presence_disabled")
        return
    pres = Presence(core, cfg, state_path=config.HOME / "presence.json")
    core.bus.on("*", pres.on_bus_event)
    core.presence = pres
    threading.Thread(target=_run, args=(core, pres), daemon=True, name="presence").start()
