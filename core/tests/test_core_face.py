import math
import struct
import time
import wave

import pytest

from elonman import config
from elonman.daemon import Core
from elonman.policy import PolicyError


@pytest.fixture
def core(monkeypatch, tmp_path):
    monkeypatch.setenv("ELONMAN_PORT", "fake")
    monkeypatch.setattr(config, "EVENTS", tmp_path / "events.jsonl")
    return Core()


def test_error_is_an_allowed_mood(core):
    assert core.handle({"cmd": "face", "mood": "error"})["mood"] == "error"
    assert core.body.state["mood"] == "error"
    with pytest.raises(PolicyError):
        core.handle({"cmd": "face", "mood": "furious"})


def test_idle_shows_think_job_while_a_job_is_out(core):
    core.set_face("idle")
    assert core.body.state["mood"] == "idle"
    core.bus.emit("job_sent", via="webhook")
    core.set_face("idle")
    assert core.body.state["mood"] == "think" and core.body.state["job"] is True
    core.handle({"cmd": "say", "text": ""})        # Grok Bot answers (empty text: no audio in the test)
    core.set_face("idle")
    assert core.body.state["mood"] == "idle" and core.body.state["job"] is False


def test_speaker_streams_the_mouth_for_a_wav(core, tmp_path, monkeypatch):
    wav = tmp_path / "s.wav"
    with wave.open(str(wav), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(22050)
        w.writeframes(b"".join(struct.pack("<h", int(12000 * math.sin(2 * math.pi * 220 * i / 22050))) for i in range(22050 // 2)))
    sp = core.speaker

    def fake_command(text):
        sp._wav = str(wav)
        return ["sleep", "0.8"]

    monkeypatch.setattr(sp, "_command", fake_command)
    sp.say("hello")
    deadline = time.time() + 3
    while time.time() < deadline and core.body.state.get("mouth_chunks", 0) < 2:
        time.sleep(0.05)
    assert core.body.state["mood"] == "talk"
    assert core.body.state.get("mouth_chunks", 0) >= 2
    sp.stop()
    assert core.body.state["mouth_chunks"] == 0      # stop clears the mouth on the body


def test_mouth_line_is_quiet_and_short_enough_for_the_firmware(monkeypatch):
    import json
    import threading

    from elonman.hal import Body
    from elonman.face_sync import CHUNK

    class Ser:
        def __init__(self):
            self.out = []

        def write(self, b):
            self.out.append(b)

    body = Body.__new__(Body)
    body.ser, body._lock = Ser(), threading.Lock()
    body.mouth(420, 40, [99] * CHUNK, [100 - 1] * CHUNK)
    body.mouth_stop()
    first = body.ser.out[0]
    assert first.endswith(b"\n") and len(first) < 300          # firmware drops lines over 400 chars
    msg = json.loads(first)
    assert msg["cmd"] == "mouth" and msg["q"] == 1 and msg["d"] == 420 and len(msg["o"]) == CHUNK
    assert json.loads(body.ser.out[1]) == {"cmd": "mouth", "q": 1, "stop": 1}
