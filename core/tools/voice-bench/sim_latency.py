"""Real-time sim: stream a French TTS question into voice._record at mic speed; measure speech end -> text ready."""
import os, sys, time, threading, queue, statistics
sys.path.insert(0, os.path.expanduser("~/wake-tuning")); sys.path.insert(0, os.path.expanduser("~/elon-man/core"))
enc, spec_s = sys.argv[1], sys.argv[2]
os.environ["WHISPER_ENCODER_S"] = enc; os.environ["VOICE_SPEC_S"] = spec_s
src = open(os.path.expanduser("~/wake-tuning/stt_bench.py")).read().replace("\nmain()\n", "\n"); ns = {"__name__": "x"}; exec(compile(src, "x", "exec"), ns)
import numpy as np
from elonman.plugins import voice
from faster_whisper import WhisperModel
m = WhisperModel("small", device="cpu", compute_type="int8", cpu_threads=8); stt = voice._Stt(m, 1); stt.language = "fr"
C = [c for c in ns["clips"]() if c[1].max() > 0.1][:8]; stt.transcribe((C[0][1]*32767).astype(np.int16))
out = []
for ref, y in C:
    body = np.concatenate([y[:-int(.6*16000)], np.zeros(16000*3, np.float32)]); pcm = (body*32767).astype(np.int16)
    q = queue.Queue(); t_start = time.monotonic(); last = {}
    def feed():
        for i in range(0, len(pcm)-voice.CHUNK+1, voice.CHUNK):
            c = pcm[i:i+voice.CHUNK]; q.put(c); time.sleep(voice.CHUNK/16000)
            if voice._rms(c) > 0.015: last['t'] = time.monotonic()
    threading.Thread(target=feed, daemon=True).start()
    audio, end, spec = voice._record(q, stt); end = last['t']
    t_commit = time.monotonic()
    if spec is not None:
        spec["done"].wait(); text, ready = spec["text"], spec["t1"]
    else:
        text = stt.transcribe(audio); ready = time.monotonic()
    out.append((t_commit-end, ready-end)); time.sleep(3.5)
print(f"enc={enc} spec={spec_s}: commit {statistics.median(o[0] for o in out)*1000:.0f} ms after speech end, text ready {statistics.median(o[1] for o in out)*1000:.0f} ms (p-max {max(o[1] for o in out)*1000:.0f})")
