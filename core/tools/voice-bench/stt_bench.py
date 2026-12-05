"""STT bench on French TTS clips: time + word error rate per config. usage: stt_bench.py"""
import os, sys, time, re, json, statistics
import numpy as np
from scipy.signal import resample_poly
W = os.path.expanduser("~/wake-tuning"); SR = 16000
SENT = ["Quelle est la météo demain à Québec ?", "C'est quoi les nouvelles aujourd'hui ?", "Qu'est-ce qui arrive avec le Bitcoin ?",
        "Allume la lumière du salon s'il te plaît.", "Peux-tu regarder à gauche et me dire ce que tu vois ?", "Raconte-moi une blague sur les robots.",
        "Quelle heure est-il maintenant ?", "Dis bonjour à ma blonde.", "Est-ce que l'impression de la pièce est terminée ?",
        "Combien de temps reste-t-il avant la fin du travail ?", "Tourne la tête vers la droite.", "Au revoir, on se parle demain matin."]
def norm(s): return re.sub(r"[^\w\s]", " ", s.lower().replace("’", "'")).split()
def wer(ref, hyp):
    r, h = norm(ref), norm(hyp); d = list(range(len(h) + 1))
    for i in range(1, len(r) + 1):
        p = d[:]; d[0] = i
        for j in range(1, len(h) + 1): d[j] = min(p[j] + 1, d[j - 1] + 1, p[j - 1] + (r[i - 1] != h[j - 1]))
    return d[len(h)], len(r)
def clips():
    from piper import PiperVoice, SynthesisConfig
    v = PiperVoice.load(os.path.expanduser("~/.elonman/voices/fr_FR-siwis-medium.onnx")); rng = np.random.default_rng(3); out = []
    for i, t in enumerate(SENT):
        for ls in (1.0, 0.8):
            ps = [c.audio_int16_array for c in v.synthesize(t, syn_config=SynthesisConfig(length_scale=ls))]
            x = resample_poly(np.concatenate(ps).astype(np.float32) / 32768, SR, 22050).astype(np.float32)
            x = x / abs(x).max() * (0.15 if ls == 1.0 else 0.04)
            y = np.concatenate([np.zeros(int(.3 * SR)), x, np.zeros(int(.6 * SR))]).astype(np.float32)
            y = y + rng.standard_normal(len(y)).astype(np.float32) * (0.0014 if ls == 1.0 else 0.004)   # quiet clips get a worse SNR
            out.append((t, y))
    return out
def main():
    from faster_whisper import WhisperModel
    import faster_whisper.transcribe as T
    C = clips(); print("clips", len(C), "avg dur %.1fs" % statistics.mean(len(y) / SR for _, y in C))
    cfgs = [("small int8 beam1 vad (CURRENT)", "small", dict(ct=8), dict(vad_filter=True)),
            ("small int8 no-vad-filter", "small", dict(ct=8), dict(vad_filter=False)),
            ("small int8 ct=16", "small", dict(ct=16), dict(vad_filter=False)),
            ("small int8 ct=4", "small", dict(ct=4), dict(vad_filter=False)),
            ("small int8 no-vad, notimestamps", "small", dict(ct=8), dict(vad_filter=False, without_timestamps=True, condition_on_previous_text=False, temperature=0.0)),
            ("small int8 no-vad, encoder 10s", "small", dict(ct=8, trim=1000), dict(vad_filter=False, without_timestamps=True)),
            ("small int8 no-vad, encoder 6s", "small", dict(ct=8, trim=600), dict(vad_filter=False, without_timestamps=True)),
            ("trim 15s", "small", dict(ct=8, trim=1500), dict(vad_filter=False, without_timestamps=True)),
            ("trim 20s", "small", dict(ct=8, trim=2000), dict(vad_filter=False, without_timestamps=True)),
            ("trim dyn+1.5s", "small", dict(ct=8, trim="dyn"), dict(vad_filter=False, without_timestamps=True)),
            ("base int8 no-vad", "base", dict(ct=8), dict(vad_filter=False, without_timestamps=True)),
            ("medium int8 no-vad", "medium", dict(ct=8), dict(vad_filter=False, without_timestamps=True)),
            ("large-v3-turbo int8 no-vad", "deepdml/faster-whisper-large-v3-turbo-ct2", dict(ct=8), dict(vad_filter=False, without_timestamps=True)),
            ]
    only = sys.argv[1:]
    orig = T.pad_or_trim; models = {}
    for name, mname, mk, tk in cfgs:
        if only and not any(o in name for o in only): continue
        try:
            key = (mname, mk["ct"])
            if key not in models: models[key] = WhisperModel(mname, device="cpu", compute_type="int8", cpu_threads=mk["ct"])
            m = models[key]
            tr = mk.get("trim")
            T.pad_or_trim = (lambda a, length=3000, **kw: orig(a, (max(700, a.shape[-1] + 150) if tr == "dyn" else tr), **kw)) if tr else orig
            def one(y): 
                seg, _ = m.transcribe(y, language="fr", beam_size=1, **tk); return " ".join(s.text.strip() for s in seg).strip()
            one(C[0][1])  # warm
            ts, e, n, bad = [], 0, 0, 0
            for ref, y in C:
                t0 = time.perf_counter(); h = one(y); ts.append(time.perf_counter() - t0)
                a, b = wer(ref, h); e += a; n += b
                if os.environ.get('DBG') and a: print('   ', repr(ref), '->', repr(h))
            print(f"{name:40s} median {statistics.median(ts)*1000:6.0f} ms  p90 {sorted(ts)[int(.9*len(ts))]*1000:6.0f} ms  WER {100*e/n:5.1f}%", flush=True)
        except Exception as ex:
            print(f"{name:40s} FAILED {type(ex).__name__}: {str(ex)[:120]}", flush=True)
        finally: T.pad_or_trim = orig
main()
