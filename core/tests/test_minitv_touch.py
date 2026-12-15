import json
import socket
import time

from elonman.bus import Bus
from elonman.plugins import minitv_touch as mt


class FakeSpeaker:
    def __init__(self):
        self.said = []

    def speaking(self):
        return False

    def say(self, text):
        self.said.append(text)


class FakeCore:
    def __init__(self, tmp_path):
        self.bus = Bus(tmp_path / "events.jsonl")
        self.speaker = FakeSpeaker()
        self.state = {"mood": "idle"}
        self.faces = []

    def set_face(self, mood):
        self.faces.append(mood)
        self.state["mood"] = mood


class Clock:
    def __init__(self):
        self.t = 100.0

    def __call__(self):
        return self.t


def pkt(**kw):
    d = {"v": 1, "src": "minitv", "event": "tap"}
    d.update(kw)
    return json.dumps(d).encode()


def make(tmp_path, monkeypatch):
    monkeypatch.delenv("ELONMAN_TOUCH_SAY", raising=False)
    core, clock = FakeCore(tmp_path), Clock()
    return core, mt.TouchListener(core, clock), clock


def test_parse_valid():
    assert mt.parse(pkt()) == ("tap", None)
    assert mt.parse(pkt(event="long", seq=12, ts=1797294000)) == ("long", 12)
    assert mt.parse(pkt(extra="ignored") + b"\n") == ("tap", None)


def test_parse_rejects():
    bad = [b"", b"not json", b"[1,2]", b"\xff\xfe", pkt(v=2), pkt(v="1"), pkt(v=True),
           pkt(src="elonman"), pkt(event="double"), pkt(event=None),
           json.dumps({"cmd": "say", "text": "hi"}).encode(),
           pkt() + b" " * 600]
    for b in bad:
        assert mt.parse(b) is None, b


def test_lan_filter():
    for ip in ("10.0.0.5", "172.16.3.4", "172.31.0.1", "192.168.1.20", "127.0.0.1"):
        assert mt.is_lan(ip), ip
    for ip in ("8.8.8.8", "172.32.0.1", "169.254.1.1", "garbage"):
        assert not mt.is_lan(ip), ip


def test_long_happy_then_restore(tmp_path, monkeypatch):
    core, L, clock = make(tmp_path, monkeypatch)
    core.state["mood"] = "listen"
    assert L.handle(pkt(event="long", seq=1), "127.0.0.1")
    assert core.faces == ["happy"]
    assert L.prev_mood == "listen"
    L.timer.cancel()
    L._restore()
    assert core.faces == ["happy", "listen"]
    assert core.speaker.said == []


def test_restore_leaves_face_changed_meanwhile(tmp_path, monkeypatch):
    core, L, clock = make(tmp_path, monkeypatch)
    L.handle(pkt(event="long"), "127.0.0.1")
    L.timer.cancel()
    core.set_face("think")
    L._restore()
    assert core.faces == ["happy", "think"]


def test_tap_changes_nothing_and_emits(tmp_path, monkeypatch):
    core, L, clock = make(tmp_path, monkeypatch)
    seen = []
    core.bus.on("minitv_touch", lambda ev: seen.append(ev["data"]["event"]))
    assert L.handle(pkt(seq=3), "192.168.0.9")
    assert core.faces == [] and seen == ["tap"]


def test_non_lan_dropped(tmp_path, monkeypatch):
    core, L, clock = make(tmp_path, monkeypatch)
    assert not L.handle(pkt(event="long"), "8.8.8.8")
    assert core.faces == []


def test_rate_limit(tmp_path, monkeypatch):
    core, L, clock = make(tmp_path, monkeypatch)
    assert L.handle(pkt(seq=1), "127.0.0.1")
    clock.t += 0.5
    assert not L.handle(pkt(seq=2), "127.0.0.1")
    clock.t += 0.6
    assert L.handle(pkt(seq=3), "127.0.0.1")
    assert L.counts == {"accepted": 2, "dropped": 1}


def test_long_not_restarted_while_active(tmp_path, monkeypatch):
    core, L, clock = make(tmp_path, monkeypatch)
    assert L.handle(pkt(event="long", seq=1), "127.0.0.1")
    L.timer.cancel()
    clock.t += 1.5
    assert not L.handle(pkt(event="long", seq=2), "127.0.0.1")
    assert core.faces == ["happy"]
    L._restore()
    clock.t += 1.5
    assert L.handle(pkt(event="long", seq=3), "127.0.0.1")
    L.timer.cancel()


def test_dedup_seq(tmp_path, monkeypatch):
    core, L, clock = make(tmp_path, monkeypatch)
    assert L.handle(pkt(seq=5), "127.0.0.1")
    clock.t += 2
    assert not L.handle(pkt(seq=5), "127.0.0.1")      # exact duplicate
    clock.t += 2
    assert not L.handle(pkt(seq=4), "127.0.0.1")      # lower seq within 10 s
    clock.t += 11
    assert L.handle(pkt(seq=0), "127.0.0.1")          # TV restarted: lower seq after 10 s


def test_say_optional(tmp_path, monkeypatch):
    core, L, clock = make(tmp_path, monkeypatch)
    monkeypatch.setenv("ELONMAN_TOUCH_SAY", "Merci!")
    L2 = mt.TouchListener(core, clock)
    L2.handle(pkt(event="long"), "127.0.0.1")
    L2.timer.cancel()
    assert core.speaker.said == ["Merci!"]


def test_real_socket_and_garbage(tmp_path, monkeypatch):
    core, L, clock = make(tmp_path, monkeypatch)
    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    probe.bind(("127.0.0.1", 0))
    port = probe.getsockname()[1]
    probe.close()
    L.port = port
    assert L.bind()
    tx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    tx.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    for junk in (b"\x00\x01", b"{", b"x" * 1500, pkt(src="evil")):
        tx.sendto(junk, ("127.0.0.1", port))
    tx.sendto(pkt(event="long", seq=1), ("255.255.255.255", port))   # broadcast accepted
    end = time.monotonic() + 3
    while time.monotonic() < end and not core.faces:
        time.sleep(0.05)
    assert core.faces == ["happy"]
    L.timer.cancel()
    # nothing sent back
    tx.settimeout(0.3)
    try:
        tx.recvfrom(100)
        assert False, "listener replied"
    except socket.timeout:
        pass


def test_long_logs_face_events(tmp_path, monkeypatch):
    core, L, clock = make(tmp_path, monkeypatch)
    faces = []
    core.bus.on("face", lambda ev: faces.append((ev["data"]["mood"], ev["data"]["from"])))
    L.handle(pkt(event="long"), "127.0.0.1")
    L.timer.cancel()
    L._restore()
    assert faces == [("happy", "idle"), ("idle", "happy")]
