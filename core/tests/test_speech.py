import threading
import time

from elonman import speech


class _Bus:
    def __init__(self):
        self.events = []

    def emit(self, typ, **kw):
        self.events.append((typ, kw))


class _Core:
    def __init__(self):
        self.bus = _Bus()
        self.faces = []

    def set_face(self, mood):
        self.faces.append(mood)


class _Chunk:
    sample_rate = 22050
    audio_int16_bytes = b"\x00\x00" * 100


class _Voice:
    def synthesize(self, text):
        for _ in [p for p in text.split(".") if p.strip()]:
            yield _Chunk()


class _Proc:
    def __init__(self, *a, **kw):
        self.written = 0
        self.stdin = self
        self.closed = False
        self._rc = None

    def write(self, b):
        self.written += len(b)

    def close(self):
        self.closed = True
        self._rc = 0

    def poll(self):
        return self._rc

    def wait(self):
        return 0

    def terminate(self):
        self._rc = -15


def _speaker(monkeypatch, procs):
    monkeypatch.setenv("PIPER_MODEL", "/x/voice.onnx")
    monkeypatch.setattr(speech.shutil, "which", lambda n: "/usr/bin/" + n)

    def popen(*a, **kw):
        p = _Proc()
        procs.append(p)
        return p

    monkeypatch.setattr(speech.subprocess, "Popen", popen)
    monkeypatch.setattr(speech.Speaker, "_preload", lambda self: None)
    sp = speech.Speaker(_Core())
    sp._voice = _Voice()
    return sp


def _join_speech():
    for t in threading.enumerate():
        if t.name == "speech":
            t.join(2)


def test_streams_all_sentences_to_one_aplay(monkeypatch):
    procs = []
    sp = _speaker(monkeypatch, procs)
    sp.say("Un. Deux. Trois.", marks={"stt_ms": 5, "llm_ms": 7})
    _join_speech()
    assert len(procs) == 1
    assert procs[0].written == 200 * 3 and procs[0].closed
    types = [t for t, _ in sp.core.bus.events]
    assert "said" in types and "latency" in types
    lat = dict(sp.core.bus.events)["latency"]
    assert lat["stt_ms"] == 5 and lat["llm_ms"] == 7 and "tts_first_audio_ms" in lat


def test_stop_cancels_a_pending_say(monkeypatch):
    procs = []
    sp = _speaker(monkeypatch, procs)
    gate = threading.Event()

    class SlowVoice:
        def synthesize(self, text):
            gate.wait(2)
            yield _Chunk()

    sp._voice = SlowVoice()
    sp.say("Bonjour.")
    sp.stop()                 # barge-in before the first audio exists
    gate.set()
    _join_speech()
    assert procs == []


def test_empty_text_says_nothing(monkeypatch):
    procs = []
    sp = _speaker(monkeypatch, procs)
    sp.say("   ")
    assert procs == []
