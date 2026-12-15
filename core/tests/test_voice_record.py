"""voice._record: early (speculative) transcription starts after a short quiet and is dropped if he keeps talking."""
import queue
import threading

import numpy as np

from elonman.plugins import voice


class FakeStt:
    def __init__(self):
        self.spawned = []

    def spawn(self, audio):
        self.spawned.append(len(audio))
        ev = threading.Event(); ev.set()
        return {"n": len(audio), "done": ev, "text": "x", "t0": 0, "t1": 0}


def _feed(pattern):
    q = queue.Queue()
    for ch in pattern:
        q.put(np.full(voice.CHUNK, 3000 if ch == "L" else 0, dtype=np.int16))
    return q


def test_spec_starts_after_quiet_and_is_kept():
    stt = FakeStt()
    q = _feed("LLLL" + "Q" * 20)
    audio, end, spec = voice._record(q, stt, silence_s=0.6, spec_s=0.3)
    assert audio is not None and spec is not None
    assert len(stt.spawned) == 1
    assert spec["n"] == 8 * voice.CHUNK                                      # 4 loud + 4 quiet chunks (0.32 s)
    assert spec["n"] < len(audio)                                             # started before the silence ended


def test_spec_dropped_when_he_resumes():
    stt = FakeStt()
    q = _feed("LLLL" + "Q" * 5 + "LLL" + "Q" * 20)
    audio, end, spec = voice._record(q, stt, silence_s=0.6, spec_s=0.3)
    assert len(stt.spawned) == 2                      # one early start, thrown away, one after the real end
    assert spec["n"] > stt.spawned[0]


def test_nothing_heard():
    stt = FakeStt()
    audio, end, spec = voice._record(_feed("Q" * 60), stt)
    assert audio is None and spec is None and not stt.spawned


def test_deaf_window_ignores_beep():
    stt = FakeStt()
    audio, end, spec = voice._record(_feed("LL" + "Q" * 60), stt, deaf_s=0.2)
    assert audio is None                              # the loud start was our own beep
