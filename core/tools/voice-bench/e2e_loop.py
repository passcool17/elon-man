"""Offline end-to-end: run the real voice._run with a fake microphone playing "wake phrase + French question" at real time.
usage: e2e_loop.py en|fr   (env WAKE_*/VOICE_*/WHISPER_* picks the config; sets ELONMAN_HOME to /tmp so the live event log is untouched)
Prints when the wake word fired (and its score), and speech end -> text handed to the brain."""
import os, sys, time, threading, types
os.environ.setdefault("ELONMAN_HOME", "/tmp/elonman-e2e")
sys.path.insert(0, os.path.expanduser("~/wake-tuning")); sys.path.insert(0, os.path.expanduser("~/elon-man/core"))
import numpy as np
import wake_bench as wb
import sounddevice as sd
from elonman.plugins import voice, brain

who = sys.argv[1]
a = wb.synth("en_US-lessac-medium" if who == "en" else "fr_FR-siwis-medium", "hey Jarvis", 1.0)
b = wb.synth("fr_FR-siwis-medium", "Quelle est la météo demain à Québec ?", 1.0)
n = lambda x: x / abs(x).max() * 0.15
gap = 0.45
pcm = np.concatenate([np.zeros(16000), n(a), np.zeros(int(gap * 16000)), n(b), np.zeros(16000 * 4)])
pcm = (pcm * 32767 + np.random.default_rng(0).standard_normal(len(pcm)) * 40).clip(-32768, 32767).astype(np.int16)
t_wake_end = 1.0 + len(a) / 16000; t_speech_end = t_wake_end + gap + len(b) / 16000
T0 = {}

class FakeStream:
    def __init__(self, callback, blocksize, **kw): self.cb, self.bs = callback, blocksize
    def __enter__(self):
        def feed():
            T0["t"] = time.monotonic()
            for i in range(0, len(pcm) - self.bs + 1, self.bs):
                self.cb(pcm[i:i + self.bs].reshape(-1, 1), self.bs, None, None); time.sleep(self.bs / 16000)
            T0["done"] = True
        threading.Thread(target=feed, daemon=True).start(); return self
    def __exit__(self, *a): return False
sd.InputStream = FakeStream

ev = []
class Bus:
    def emit(self, t, **d):
        ev.append((time.monotonic(), t, d))
class Core:
    bus = Bus(); speaker = types.SimpleNamespace(speaking=lambda: False)
    def set_face(self, f): pass
got = {}
def handle(core, text, marks=None):
    got["t"], got["text"], got["marks"] = time.monotonic(), text, marks
brain.handle = handle
# the wav only starts once the model is loaded and the stream opens
threading.Thread(target=voice._run, args=(Core(),), daemon=True).start()
for _ in range(600):
    time.sleep(0.1)
    if T0.get("done") and time.monotonic() - T0["t"] > len(pcm) / 16000 + 1: break
t0 = T0["t"]
for t, k, d in ev:
    if k in ("wake_word", "wake_near", "voice_ready", "heard"): print(f"  {t - t0:6.2f}s  {k} {d}")
w = [e for e in ev if e[1] == "wake_word"]
if w and "t" in got:
    print(f"RESULT {who}: wake fired {w[0][0] - t0 - t_wake_end:+.2f}s after the end of 'hey Jarvis'; question heard as {got['text']!r}; "
          f"speech end -> text ready {got['t'] - t0 - t_speech_end:.2f}s; wake end -> text ready {got['t'] - t0 - t_wake_end:.2f}s; marks {({k: v for k, v in got['marks'].items() if k != 'speech_end'})}")
else:
    print(f"RESULT {who}: NO WAKE / no text. events: {[(e[1]) for e in ev]}")
