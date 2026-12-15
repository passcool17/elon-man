import json

import pytest

from elonman.bus import Bus
from elonman.plugins import auto_sleep, mood_broadcast


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


class Speaker:
    def __init__(self):
        self.on = False

    def speaking(self):
        return self.on


class Core:
    """Minimal core: face mood, bus, speaker, and a handle() like the daemon's."""

    def __init__(self, tmp_path):
        self.bus = Bus(tmp_path / "events.jsonl")
        self.speaker = Speaker()
        self.state = {"mood": "idle"}
        self.faces = []
        self.handled = []
        self.body = object()

    def set_face(self, mood):
        self.state["mood"] = mood
        self.faces.append(mood)

    def handle(self, req):
        self.handled.append(req.get("cmd"))
        if req.get("cmd") == "face":
            self.set_face(req["mood"])
        return {"ok": True}


@pytest.fixture
def setup(tmp_path, monkeypatch):
    monkeypatch.setenv("ELONMAN_IDLE_SLEEP_S", "10")
    core = Core(tmp_path)
    clock = Clock()
    a = auto_sleep.AutoSleep(core, clock)
    core.bus.on("*", a.on_event)
    a.wrap_handle()
    return core, clock, a


def advance(clock, a, seconds, step=1.0):
    end = clock.t + seconds
    while clock.t < end:
        clock.t = min(end, clock.t + step)
        a.tick()


def test_default_is_one_hour(tmp_path, monkeypatch):
    monkeypatch.delenv("ELONMAN_IDLE_SLEEP_S", raising=False)
    assert auto_sleep.AutoSleep(Core(tmp_path), Clock()).delay == 3600.0


def test_falls_asleep_after_timeout_once(setup):
    core, clock, a = setup
    advance(clock, a, 9)
    assert core.state["mood"] == "idle"
    advance(clock, a, 1)
    assert core.state["mood"] == "sleep"
    assert core.faces == ["sleep"]
    advance(clock, a, 100)                      # stays asleep, no repeated set_face
    assert core.faces == ["sleep"]


def test_zero_turns_it_off(tmp_path, monkeypatch):
    monkeypatch.setenv("ELONMAN_IDLE_SLEEP_S", "0")
    core = Core(tmp_path)
    a = auto_sleep.start(core, Clock())
    assert a.delay == 0
    a.tick()
    advance(Clock(), a, 0)
    assert core.faces == [] and a._orig_handle is None


@pytest.mark.parametrize("ev", ["wake_word", "barge_in", "heard", "said", "speech_stopped", "minitv_touch"])
def test_bus_activity_resets_timer_and_wakes(setup, ev):
    core, clock, a = setup
    advance(clock, a, 8)
    core.bus.emit(ev)
    advance(clock, a, 9)
    assert core.state["mood"] == "idle"          # timer restarted by the event
    advance(clock, a, 1)
    assert core.state["mood"] == "sleep"
    core.bus.emit(ev)
    assert core.state["mood"] == "idle"          # activity wakes
    advance(clock, a, 9)
    assert core.state["mood"] == "idle"
    advance(clock, a, 1)
    assert core.state["mood"] == "sleep"         # and can sleep again later


@pytest.mark.parametrize("cmd", ["say", "look", "snap"])
def test_commands_reset_timer_and_wake(setup, cmd):
    core, clock, a = setup
    advance(clock, a, 8)
    core.handle({"cmd": cmd})
    advance(clock, a, 9)
    assert core.state["mood"] == "idle"
    advance(clock, a, 1)
    assert core.state["mood"] == "sleep"
    core.handle({"cmd": cmd})
    assert core.state["mood"] == "idle"
    assert core.handled == [cmd, cmd]


def test_manual_face_counts_but_keeps_its_face(setup):
    core, clock, a = setup
    advance(clock, a, 10)
    assert core.state["mood"] == "sleep"
    core.handle({"cmd": "face", "mood": "happy"})
    assert core.state["mood"] == "happy"         # not overridden by idle
    advance(clock, a, 9)
    assert core.state["mood"] == "happy"         # face command restarted the timer
    advance(clock, a, 1)
    assert core.state["mood"] == "sleep"


def test_manual_face_sleep_stays_asleep(setup):
    core, clock, a = setup
    core.handle({"cmd": "face", "mood": "sleep"})
    advance(clock, a, 50)
    assert core.state["mood"] == "sleep"
    assert core.faces == ["sleep"]               # no second set_face
    core.bus.emit("wake_word")
    assert core.state["mood"] == "idle"          # activity still wakes a manual sleep


@pytest.mark.parametrize("ev", ["face", "wake_near", "voice_ready", "person_entered", "plugin_loaded",
                                "latency", "core_started"])
def test_own_and_background_events_are_not_activity(setup, ev):
    core, clock, a = setup
    advance(clock, a, 10)
    assert core.state["mood"] == "sleep"
    for _ in range(3):
        core.bus.emit(ev, mood="sleep", by="auto_sleep")
        advance(clock, a, 2)
    assert core.state["mood"] == "sleep"


def test_mood_broadcast_heartbeat_is_not_activity(setup, tmp_path, monkeypatch):
    core, clock, a = setup
    monkeypatch.setenv("ELONMAN_MOOD_ADDR", "127.0.0.1")
    b = mood_broadcast.Broadcaster(core)
    advance(clock, a, 10)
    assert core.state["mood"] == "sleep"
    for _ in range(5):
        b.tick()                                 # sends state over UDP, touches no bus event
        core.bus.emit("face", mood="sleep", by="auto_sleep")
        advance(clock, a, 2)
    assert core.state["mood"] == "sleep"
    b.sock.close()


def test_speaking_keeps_him_awake(setup):
    core, clock, a = setup
    core.speaker.on = True
    advance(clock, a, 30)
    assert core.state["mood"] == "idle"
    core.speaker.on = False
    advance(clock, a, 9)
    assert core.state["mood"] == "idle"
    advance(clock, a, 1)
    assert core.state["mood"] == "sleep"


def test_sleep_and_wake_are_logged(setup, tmp_path):
    core, clock, a = setup
    advance(clock, a, 10)
    core.bus.emit("minitv_touch", event="tap")
    evs = [json.loads(l) for l in (tmp_path / "events.jsonl").read_text().splitlines()]
    logged = [(e["data"].get("mood"), e["data"].get("action")) for e in evs
              if e["type"] == "face" and e["data"].get("by") == "auto_sleep"]
    assert logged == [("sleep", "sleep"), ("idle", "wake")]


@pytest.mark.parametrize("cmd", ["status", "events", "ping"])
def test_read_only_commands_are_not_activity(setup, cmd):
    core, clock, a = setup
    advance(clock, a, 6)
    for _ in range(4):                           # polls every second must not postpone sleep
        core.handle({"cmd": cmd})
        advance(clock, a, 1)
    assert core.state["mood"] == "sleep"
    for _ in range(5):                           # nor wake him
        core.handle({"cmd": cmd})
        advance(clock, a, 1)
    assert core.state["mood"] == "sleep"
    assert core.faces == ["sleep"]
    assert core.handled == [cmd] * 9             # the commands themselves still run


def test_repeated_read_only_polls_mixed(setup):
    core, clock, a = setup
    cmds = ["status", "events", "ping"]
    for i in range(24):                          # a poll every 0.5 s for 12 s
        core.handle({"cmd": cmds[i % 3]})
        advance(clock, a, 0.5)
    assert core.state["mood"] == "sleep"
    slept_at = len(core.faces)
    core.handle({"cmd": "look"})                 # a real command still wakes
    assert core.state["mood"] == "idle" and slept_at == 1
