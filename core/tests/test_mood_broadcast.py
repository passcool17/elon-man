import json
import socket
import time

from elonman.bus import Bus
from elonman.plugins import mood_broadcast


class FakeSpeaker:
    def __init__(self):
        self.on = False

    def speaking(self):
        return self.on


class FakeCore:
    def __init__(self, tmp_path):
        self.bus = Bus(tmp_path / "events.jsonl")
        self.speaker = FakeSpeaker()
        self.body = object()
        self.state = {"mood": "idle"}


def make(tmp_path, monkeypatch):
    rx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    rx.bind(("127.0.0.1", 0))
    rx.setblocking(False)
    monkeypatch.setenv("ELONMAN_MOOD_ADDR", "127.0.0.1")
    monkeypatch.setenv("ELONMAN_MOOD_PORT", str(rx.getsockname()[1]))
    core = FakeCore(tmp_path)
    return core, mood_broadcast.Broadcaster(core), rx


def drain(rx):
    out = []
    while True:
        try:
            raw = rx.recv(2048)
        except BlockingIOError:
            return out
        assert b"\n" not in raw
        out.append((json.loads(raw), time.monotonic()))


def test_mapping(tmp_path, monkeypatch):
    core, b, rx = make(tmp_path, monkeypatch)
    core.bus.on("*", b.on_event)
    now = time.monotonic()
    assert b.state(now) == "idle"
    core.bus.emit("wake_word")
    assert b.state(now) == "listening"
    core.bus.emit("heard", text="salut")
    assert b.state(now) == "thinking"
    core.bus.emit("said", text="bonjour")
    core.speaker.on = True
    assert b.state(now) == "speaking"
    core.speaker.on = False
    assert b.state(now) == "idle"
    core.state["mood"] = "happy"
    assert b.state(now) == "happy"
    core.bus.emit("wake_word")
    assert b.state(now) == "listening"          # a new turn ends happy
    core.bus.emit("speech_stopped")
    assert b.state(now) == "happy"               # face still happy
    core.state["mood"] = "idle"
    assert b.state(now) == "idle"
    core.bus.emit("wake_word")
    core.state["mood"] = "listen"
    assert b.state(now) == "listening"
    core.state["mood"] = "idle"                   # nothing heard: voice sets face idle, no event
    assert b.state(now) == "idle"
    core.bus.emit("plugin_failed", name="voice")
    assert b.state(now) == "error"
    assert b.state(now + mood_broadcast.ERROR_S + 1) == "idle"


def test_packets_change_heartbeat_seq(tmp_path, monkeypatch):
    core, b, rx = make(tmp_path, monkeypatch)
    core.bus.on("*", b.on_event)
    pk = []
    t_end = time.monotonic() + 9.0
    marks = []
    while time.monotonic() < t_end:
        el = 9.0 - (t_end - time.monotonic())
        if 4.5 < el and not marks:
            core.bus.emit("wake_word"); marks.append(time.monotonic())
        if 5.0 < el and len(marks) == 1:
            core.bus.emit("heard"); marks.append(time.monotonic())
        b.tick()
        pk += drain(rx)
        time.sleep(0.05)
    pk += drain(rx)
    states = [p["state"] for p, _ in pk]
    assert states[0] == "idle"
    assert "listening" in states and "thinking" in states
    assert [p["seq"] for p, _ in pk] == list(range(1, len(pk) + 1))
    for p, _ in pk:
        assert p["v"] == 1 and p["src"] == "elonman" and abs(p["ts"] - time.time()) < 30
        assert set(p) == {"v", "src", "state", "seq", "ts"}
    # change sent promptly
    first_listen = next(t for p, t in pk if p["state"] == "listening")
    assert first_listen - marks[0] < 0.3
    # heartbeat about every 2 s while idle at start
    idle_ts = [t for p, t in pk if p["state"] == "idle" and t < marks[0]]
    gaps = [y - x for x, y in zip(idle_ts, idle_ts[1:])]
    assert gaps and all(1.8 < g < 2.4 for g in gaps), gaps
    import sys; print("packets:", [(p["seq"], p["state"], round(t - pk[0][1], 2)) for p, t in pk], file=sys.stderr)


def test_send_failure_never_raises(tmp_path, monkeypatch):
    core, b, rx = make(tmp_path, monkeypatch)
    b.addr = "not a host"
    for _ in range(3):
        b.tick()
    b.sock.close()
    b.tick()


def test_bad_port_falls_back(monkeypatch):
    monkeypatch.setenv("ELONMAN_MOOD_PORT", "abc")
    from elonman import config
    assert config.get_int("ELONMAN_MOOD_PORT", 47017) == 47017


def test_body_disconnected_and_recovery(tmp_path, monkeypatch):
    core, b, rx = make(tmp_path, monkeypatch)
    core.bus.on("*", b.on_event)

    class Ser:
        is_open = True

    class Body:
        ser = Ser()

    core.body = Body()
    now = time.monotonic()
    assert b.state(now) == "idle"
    Body.ser.is_open = False
    assert b.state(now) == "error"
    Body.ser.is_open = True
    assert b.state(now) == "idle"


def test_thread_survives_send_errors(tmp_path, monkeypatch):
    import threading
    core, b, rx = make(tmp_path, monkeypatch)
    b.addr = "not a host"
    t = threading.Thread(target=b.run, daemon=True)
    t.start()
    time.sleep(0.5)
    b.sock.close()
    time.sleep(0.5)
    assert t.is_alive() and b.seq >= 1


def test_sleep_mood_is_sent_as_sleep(tmp_path, monkeypatch):
    core, b, rx = make(tmp_path, monkeypatch)
    core.bus.on("*", b.on_event)
    now = time.monotonic()
    core.state["mood"] = "sleep"                  # robot asleep -> TV "sleep" (sleepy face)
    assert b.state(now) == "sleep"
    b.tick()
    pk = drain(rx)
    assert [p["state"] for p, _ in pk] == ["sleep"]
    # other face moods are unchanged: only happy and sleep change the idle phase
    for mood, want in (("idle", "idle"), ("listen", "idle"), ("think", "idle"), ("talk", "idle"),
                       ("alert", "idle"), ("happy", "happy"), ("sleep", "sleep")):
        core.state["mood"] = mood
        assert b.state(now) == want, mood
    # a turn in progress, speaking and errors still win over sleep
    core.bus.emit("wake_word")
    core.state["mood"] = "listen"
    assert b.state(now) == "listening"
    core.state["mood"] = "sleep"                  # voice gave up: face back to sleep
    assert b.state(now) == "sleep"
    core.bus.emit("heard", text="salut")
    core.state["mood"] = "think"
    assert b.state(now) == "thinking"
    core.state["mood"] = "sleep"                  # mood changes to sleep during thinking
    assert b.state(now) == "sleep"
    core.bus.emit("said", text="bonjour")
    core.speaker.on = True
    assert b.state(now) == "speaking"
    core.speaker.on = False
    assert b.state(now) == "sleep"
    core.bus.emit("brain_error")
    assert b.state(now) == "error"
    assert b.state(now + mood_broadcast.ERROR_S + 1) == "sleep"
