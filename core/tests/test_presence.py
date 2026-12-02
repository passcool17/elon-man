import json
from datetime import datetime

import pytest

from elonman import config
from elonman.daemon import Core
from elonman.hal import Body
from elonman.plugins.presence import Presence, PresenceConfig


class Clock:
    def __init__(self, t=1_000_000.0):
        self.t = t

    def __call__(self):
        return self.t

    def advance(self, s):
        self.t += s


class FakeSerial:
    """Stands in for pyserial: a scripted firmware on the other end of the wire."""

    def __init__(self):
        self.rx = []             # lines the "firmware" will send, in order
        self.written = []        # commands the core wrote

    @property
    def in_waiting(self):
        return sum(len(x) for x in self.rx)

    def reset_input_buffer(self):
        self.rx.clear()

    def write(self, data):
        self.written.append(json.loads(data.decode()))
        cmd = self.written[-1]["cmd"]
        if cmd == "radar":
            self.rx.append(json.dumps({"ok": True, "radar": {"enabled": True, "ok": True, "present": False}}).encode() + b"\n")
        else:
            self.rx.append(json.dumps({"ok": True, "fw": "fake"}).encode() + b"\n")

    def readline(self):
        return self.rx.pop(0) if self.rx else b""   # b"" = timeout

    def push(self, obj):
        self.rx.append((json.dumps(obj) if isinstance(obj, dict) else obj).encode() + b"\n")


class Spoken:
    def __init__(self):
        self.said = []

    def say(self, text):
        self.said.append(text)

    def speaking(self):
        return False


def ev(present, why="arrive", dist=80, ok=1):
    return {"evt": "presence", "present": present, "why": why, "ok": ok, "dist": dist, "target": "static"}


@pytest.fixture
def rig(monkeypatch, tmp_path):
    monkeypatch.setenv("ELONMAN_PORT", "fake")
    monkeypatch.setattr(config, "EVENTS", tmp_path / "events.jsonl")
    core = Core()
    core.speaker = Spoken()
    clock = Clock()
    hour = {"h": 10}
    cfg = PresenceConfig(greet_cooldown_s=1800, min_absent_s=60, sleep_after_s=300)
    pres = Presence(core, cfg, clock=clock, now_dt=lambda: datetime(2026, 12, 7, hour["h"], 0),
                    state_path=tmp_path / "presence.json")
    core.set_face("sleep")
    return core, pres, clock, hour


def sit_after_absence(core, pres, clock, absent_s=600):
    pres.handle_event(ev(1, "sync"))
    pres.handle_event(ev(0, "leave"))
    clock.advance(absent_s)
    pres.handle_event(ev(1, "arrive"))


def test_greets_once_when_he_sits_down(rig):
    core, pres, clock, _ = rig
    sit_after_absence(core, pres, clock)
    assert core.speaker.said == ["Bonjour Pascal."]
    assert core.state["presence"] == "present"


def test_evening_greeting(rig):
    core, pres, clock, hour = rig
    hour["h"] = 19
    sit_after_absence(core, pres, clock)
    assert core.speaker.said == ["Bonsoir Pascal."]


def test_cooldown_blocks_second_greeting_then_expires(rig):
    core, pres, clock, _ = rig
    sit_after_absence(core, pres, clock)
    pres.handle_event(ev(0, "leave"))
    clock.advance(120)
    pres.handle_event(ev(1, "arrive"))          # back after 2 min: inside the 30 min cooldown
    assert len(core.speaker.said) == 1
    pres.handle_event(ev(0, "leave"))
    clock.advance(1900)
    pres.handle_event(ev(1, "arrive"))
    assert len(core.speaker.said) == 2


def test_short_step_away_is_not_a_new_arrival(rig):
    core, pres, clock, _ = rig
    pres.handle_event(ev(1, "sync"))
    pres.handle_event(ev(0, "leave"))
    clock.advance(20)                           # under min_absent_s
    pres.handle_event(ev(1, "arrive"))
    assert core.speaker.said == []


def test_no_greeting_on_first_state_or_beats(rig):
    core, pres, clock, _ = rig
    pres.handle_event(ev(1, "sync"))            # core or sensor just started, he is already here
    for _ in range(5):
        clock.advance(10)
        pres.handle_event(ev(1, "beat"))
    assert core.speaker.said == []


def test_first_state_absent_then_arrival_is_greeted(rig):
    core, pres, clock, _ = rig
    pres.handle_event(ev(0, "sync"))
    clock.advance(5)
    pres.handle_event(ev(1, "arrive"))
    assert core.speaker.said == ["Bonjour Pascal."]


def test_quiet_hours_wake_face_without_speaking(rig):
    core, pres, clock, hour = rig
    hour["h"] = 23
    pres.handle_event(ev(1, "sync"))
    pres.handle_event(ev(0, "leave"))
    pres.asleep = True
    core.set_face("sleep")
    clock.advance(900)
    pres.handle_event(ev(1, "arrive"))
    assert core.speaker.said == []
    assert core.state["mood"] == "idle"
    assert core.state["asleep"] is False


def test_sleep_after_nobody_for_a_few_minutes(rig):
    core, pres, clock, _ = rig
    core.set_face("idle")
    pres.handle_event(ev(1, "sync"))
    pres.handle_event(ev(0, "leave"))
    clock.advance(299)
    pres.tick()
    assert core.state["mood"] == "idle"
    clock.advance(2)
    pres.tick()
    assert core.state["mood"] == "sleep" and core.state["asleep"] is True


def test_no_sleep_while_he_is_at_the_desk_or_talking(rig):
    core, pres, clock, _ = rig
    core.set_face("idle")
    pres.handle_event(ev(1, "sync"))
    clock.advance(3600)
    pres.tick()
    assert core.state["mood"] == "idle"
    pres.handle_event(ev(0, "leave"))
    clock.advance(400)
    core.set_face("think")                      # a job is running
    pres.tick()
    assert core.state["mood"] == "think"
    core.set_face("idle")
    pres.on_bus_event({"type": "heard"})        # activity restarts the timer
    clock.advance(200)
    pres.tick()
    assert core.state["mood"] == "idle"
    clock.advance(200)
    pres.tick()
    assert core.state["mood"] == "sleep"


def test_arrival_wakes_a_sleeping_face(rig):
    core, pres, clock, hour = rig
    hour["h"] = 3
    core.set_face("idle")
    pres.handle_event(ev(1, "sync"))
    pres.handle_event(ev(0, "leave"))
    clock.advance(400)
    pres.tick()
    assert core.state["mood"] == "sleep"
    clock.advance(60)
    pres.handle_event(ev(1, "arrive"))
    assert core.state["mood"] == "idle"


def test_far_target_counts_as_absent(rig):
    core, pres, clock, _ = rig
    pres.handle_event(ev(0, "sync"))
    pres.handle_event(ev(1, "arrive", dist=400))     # max_cm is 250
    assert core.state["presence"] == "absent"
    assert core.speaker.said == []


def test_missing_radar_does_nothing(rig):
    core, pres, clock, _ = rig
    core.set_face("idle")
    pres.handle_event({"evt": "radar", "ok": 0})
    for _ in range(10):
        clock.advance(600)
        pres.tick()
    assert core.state["mood"] == "idle"
    assert core.speaker.said == []
    assert core.state["presence"] == "unknown"
    # presence lines from a dead sensor are ignored
    pres.handle_event(ev(1, "arrive", ok=0))
    assert core.speaker.said == []


def test_radar_lost_while_present_forgets_state(rig):
    core, pres, clock, _ = rig
    pres.handle_event(ev(1, "sync"))
    pres.handle_event({"evt": "radar", "ok": 0})
    assert core.state["presence"] == "unknown"
    pres.handle_event(ev(1, "sync"))                 # sensor comes back, he is there: no greeting
    assert core.speaker.said == []


def test_cooldown_survives_a_restart(rig, tmp_path):
    core, pres, clock, _ = rig
    sit_after_absence(core, pres, clock)
    pres2 = Presence(core, pres.cfg, clock=clock, now_dt=lambda: datetime(2026, 12, 7, 10, 0),
                     state_path=tmp_path / "presence.json")
    assert pres2.last_greet == pres.last_greet


def test_never_greets_during_a_conversation(rig):
    core, pres, clock, _ = rig
    pres.handle_event(ev(1, "sync"))
    pres.handle_event(ev(0, "leave"))
    clock.advance(600)
    core.set_face("listen")
    pres.handle_event(ev(1, "arrive"))
    assert core.speaker.said == []


# ---- the serial wire, with a fake port ----

def test_body_queues_events_and_still_answers_commands():
    ser = FakeSerial()
    body = Body("fake", ser=ser, settle=0)
    ser.push(ev(1, "arrive"))                         # arrives before our command
    ser.push("boot noise, not json")
    out = body.ping()
    assert out["ok"] and out["fw"] == "fake"
    assert [e["why"] for e in body.pop_events()] == ["arrive"]


def test_event_between_command_and_reply_is_not_mistaken_for_the_reply():
    ser = FakeSerial()
    body = Body("fake", ser=ser, settle=0)
    orig_write = ser.write

    def write_with_event(data):
        ser.push(ev(0, "leave"))                      # firmware speaks first, then replies
        orig_write(data)

    ser.write = write_with_event
    assert body.radar()["radar"]["enabled"] is True
    assert body.pop_events()[0]["why"] == "leave"


def test_poll_collects_events_without_a_command():
    ser = FakeSerial()
    body = Body("fake", ser=ser, settle=0)
    ser.push(ev(1, "sync"))
    ser.push({"evt": "radar", "ok": 1})
    body.poll()
    assert [e["evt"] for e in body.pop_events()] == ["presence", "radar"]
    assert body.pop_events() == []


def test_end_to_end_fake_port_into_presence(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "EVENTS", tmp_path / "events.jsonl")
    ser = FakeSerial()
    core = Core()
    core.body = Body("fake", ser=ser, settle=0)
    core.speaker = Spoken()
    clock = Clock()
    pres = Presence(core, PresenceConfig(), clock=clock, now_dt=lambda: datetime(2026, 12, 7, 9, 0),
                    state_path=tmp_path / "p.json")
    ser.push(ev(0, "sync"))
    clock.advance(10)
    ser.push(ev(1, "arrive"))
    core.body.poll()
    for e in core.body.pop_events():
        pres.handle_event(e)
    assert core.speaker.said == ["Bonjour Pascal."]
    types = [json.loads(l)["type"] for l in (tmp_path / "events.jsonl").read_text().splitlines()]
    assert "presence_arrived" in types and "presence_greet" in types


def test_fake_body_without_radar_is_silent():
    from elonman.hal import FakeBody
    b = FakeBody()
    b.poll()
    assert b.pop_events() == []


def test_plugin_loads_and_runs_its_thread_on_the_fake_body(monkeypatch, tmp_path):
    import time
    monkeypatch.setenv("ELONMAN_PORT", "fake")
    monkeypatch.setattr(config, "EVENTS", tmp_path / "events.jsonl")
    monkeypatch.setattr(config, "HOME", tmp_path)
    monkeypatch.setenv("PRESENCE_GREET_HOURS", "00-24")
    monkeypatch.setenv("PRESENCE_MIN_ABSENT_S", "0")
    core = Core()
    core.speaker = Spoken()
    core.load_plugins(["presence"])
    assert "presence" in core.plugins
    core.body.inject_event(ev(0, "sync"))
    core.body.inject_event(ev(1, "arrive"))
    for _ in range(50):
        if core.speaker.said:
            break
        time.sleep(0.05)
    assert core.speaker.said and core.speaker.said[0].endswith("Pascal.")


def test_plugin_disabled_by_env(monkeypatch, tmp_path):
    monkeypatch.setenv("ELONMAN_PORT", "fake")
    monkeypatch.setattr(config, "EVENTS", tmp_path / "events.jsonl")
    monkeypatch.setenv("PRESENCE_ENABLE", "0")
    core = Core()
    core.load_plugins(["presence"])
    assert getattr(core, "presence", None) is None
