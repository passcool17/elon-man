import math
import random
import struct
import threading
import wave

import pytest

from elonman import face_sync
from elonman.face_sync import FaceDirector, MouthStream, envelope, envelope_from_pcm

SR = 22050


def _pcm(parts):
    """parts: list of (seconds, kind) with kind 'sil', ('tone', hz) or 'noise'."""
    import array
    random.seed(1)
    a = array.array("h")
    for secs, kind in parts:
        n = int(SR * secs)
        for i in range(n):
            if kind == "sil":
                v = 0
            elif kind == "noise":
                v = int(random.uniform(-1, 1) * 9000)
            else:
                v = int(12000 * math.sin(2 * math.pi * kind[1] * i / SR))
            a.append(v)
    return a


def _write(path, pcm):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(struct.pack("<%dh" % len(pcm), *pcm))


def test_silence_keeps_mouth_shut():
    env = envelope_from_pcm(_pcm([(0.5, "sil")]), SR)
    assert len(env) == 12 and max(env.open) == 0


def test_bursts_open_and_gaps_close(tmp_path):
    pcm = _pcm([(0.2, "sil"), (0.4, ("tone", 220)), (0.2, "sil"), (0.4, ("tone", 220)), (0.2, "sil")])
    p = tmp_path / "a.wav"
    _write(p, pcm)
    env = envelope(p)
    assert env.dt_ms == 40
    assert abs(env.seconds - 1.4) < 0.05
    o = env.open
    assert max(o) >= 90
    assert all(v == 0 for v in o[0:4])           # leading silence
    assert min(o[7:9]) >= 80                     # inside the first burst
    assert all(v == 0 for v in o[16:19])         # gap
    assert all(0 <= v <= 99 for v in o + env.spread)


def test_spread_low_vowel_vs_hissy_consonant():
    low = envelope_from_pcm(_pcm([(0.4, ("tone", 250))]), SR)
    high = envelope_from_pcm(_pcm([(0.4, "noise")]), SR)
    assert sum(low.spread) / len(low) < 25       # round "oo"
    assert sum(high.spread) / len(high) > 75     # wide "ss"


def test_numpy_and_plain_python_paths_agree():
    pytest.importorskip("numpy")
    pcm = _pcm([(0.3, ("tone", 300)), (0.1, "sil"), (0.2, "noise")])
    rms_a, zc_a = face_sync._features_np(pcm, SR, 40)
    rms_b, zc_b = face_sync._features_py(pcm, SR, 40)
    assert len(rms_a) == len(rms_b)
    assert max(abs(a - b) for a, b in zip(rms_a, rms_b)) < 1e-3
    assert max(abs(a - b) for a, b in zip(zc_a, zc_b)) < 60


def test_bad_wav_gives_none_so_body_falls_back(tmp_path):
    p = tmp_path / "x.wav"
    p.write_bytes(b"not a wav")
    assert envelope(p) is None


class Clock:
    def __init__(self):
        self.t = 100.0

    def now(self):
        return self.t

    def sleep(self, s):
        self.t += s


def _env(n):
    return face_sync.Envelope(40, list(range(n)), [50] * n)


def test_stream_times_chunks_against_audio_start():
    clk, sent = Clock(), []
    s = MouthStream(_env(20), t_play=100.0, send=lambda d, dt, o, w: sent.append((clk.now(), d, o)),
                    stop_send=lambda: None, audio_latency_s=0.09, face_latency_s=0.04,
                    clock=clk.now, sleep=clk.sleep)
    s.run()
    assert [len(o) for _, _, o in sent] == [8, 8, 4]
    for t, d, o in sent:
        first = o[0]
        # sample `first` must light up at t_play + 0.09 + first*0.04 - 0.04 on the body's clock
        assert abs((t + d / 1000.0) - (100.0 + 0.05 + (first + 0.5) * 0.04)) < 0.02
        assert t < 100.0 + 0.05 + (first + 0.5) * 0.04      # sent ahead, never after it is due


def test_stream_drops_samples_already_in_the_past():
    clk, sent = Clock(), []
    clk.t = 100.5   # audio started half a second ago and we are only now sending
    s = MouthStream(_env(30), t_play=100.0, send=lambda d, dt, o, w: sent.append((d, o)),
                    stop_send=lambda: None, audio_latency_s=0.0, face_latency_s=0.0,
                    clock=clk.now, sleep=clk.sleep)
    s.run()
    first_d, first_o = sent[0]
    assert first_o[0] >= 11                         # 0.5 s / 40 ms = about 12 samples skipped
    assert first_d >= 0


def test_cancel_sends_stop():
    clk, stops = Clock(), []
    s = MouthStream(_env(200), t_play=100.0, send=lambda *a: None, stop_send=lambda: stops.append(1),
                    clock=clk.now, sleep=clk.sleep)
    s.cancel()
    s.run()
    assert stops == [1]


def test_send_failure_never_raises():
    clk = Clock()

    def boom(*a):
        raise OSError("serial gone")

    MouthStream(_env(10), t_play=100.0, send=boom, stop_send=lambda: None, clock=clk.now, sleep=clk.sleep).run()


# ------------------------------------------------------------ FaceDirector
class FakeTimer:
    made = []

    def __init__(self, secs, fn):
        self.secs, self.fn, self.daemon, self.cancelled = secs, fn, False, False
        FakeTimer.made.append(self)

    def start(self):
        pass

    def cancel(self):
        self.cancelled = True


class _Bus:
    def __init__(self):
        self.subs, self.events = {}, []

    def on(self, name, fn):
        self.subs.setdefault(name, []).append(fn)

    def emit(self, name, **data):
        self.events.append(name)
        for fn in self.subs.get(name, []):
            fn({"type": name, "data": data})


class _Spk:
    def speaking(self):
        return False


class _Core:
    def __init__(self):
        self.bus, self.state, self.speaker, self.sent = _Bus(), {}, _Spk(), []

    def set_face(self, mood):
        self.sent.append(mood)


def _director():
    FakeTimer.made = []
    core = _Core()
    return core, FaceDirector(core, timer=FakeTimer)


def test_idle_becomes_job_think_until_grok_bot_answers():
    core, d = _director()
    assert d.resolve("idle") == ("idle", False)
    core.bus.emit("job_sent", via="webhook")
    assert d.resolve("idle") == ("think", True)
    assert d.resolve("talk") == ("talk", False)          # the ack is still spoken normally
    assert d.resolve("idle") == ("think", True)          # and he goes back to waiting
    d.job_done()
    assert d.resolve("idle") == ("idle", False)


def test_job_timeout_returns_to_idle():
    core, d = _director()
    core.bus.emit("job_sent")
    timer = [t for t in FakeTimer.made if t.secs == d.job_timeout][-1]
    core.state.update(mood="think", face_job=True)
    timer.fn()
    assert core.sent == ["idle"]
    assert d.job_since is None


def test_error_face_during_speech_then_held_then_idle():
    core, d = _director()
    core.bus.emit("brain_error", error="x")
    assert d.resolve("alert") == ("error", False)        # brain.py sets alert first
    assert d.resolve("talk") == ("error", False)         # the spoken apology
    assert d.resolve("idle") == ("error", False)         # held after the speech
    hold = FakeTimer.made[-1]
    assert hold.secs == d.ERROR_HOLD_S
    core.state["mood"] = "error"
    hold.fn()
    assert core.sent == ["idle"]
    assert d.resolve("idle") == ("idle", False)


def test_error_without_speech_expires():
    core, d = _director()
    core.bus.emit("webhook_error", error="x")
    core.state["mood"] = "error"
    FakeTimer.made[-1].fn()
    assert d.err is None
