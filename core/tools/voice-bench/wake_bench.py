"""Offline wake-word bench. gen: make TTS clips (hit + false-wake corpora). run: score them.
usage: wake_bench.py gen | wake_bench.py run NAME [--vad X] [--speex] [--fw onnx|tflite]"""
import sys, json, time, itertools, os
import numpy as np
from scipy.signal import resample_poly, fftconvolve
W = os.path.expanduser("~/wake-tuning"); SR = 16000; CH = 1280
VOICES = ["fr_FR-siwis-medium", "en_US-lessac-medium", "en_US-ryan-medium", "en_GB-alan-medium", "en_US-amy-medium"]
HIT = ["hey Jarvis", "Hey, Jarvis.", "hey Jarvis, what is the weather", "hé Jarvis, quelle heure est-il"]
FALSE = ["Bonjour, comment ça va aujourd'hui ?", "Je pense que le robot va bien marcher demain.", "Quelle heure est-il maintenant ?",
         "Hey Travis, tu viens souper ce soir ?", "Hé Marcel, passe-moi le tournevis s'il te plaît.", "Le service est très bon dans ce restaurant.",
         "Hey, you want some coffee?", "I think the service is down again.", "Jarvis est un nom de personnage dans le film.", "Merci beaucoup, à la prochaine.",
         "Hey Siri, what's the weather?", "Alexa, play some music.", "Okay Google, set a timer.", "Les nouvelles de ce soir parlent du hockey.",
         "Hey Harvey, how was your day?", "Pas de problème, on se voit demain matin.", "Elon Man, avance un peu.", "Where is my car, I can't find it.",
         "Il faut imprimer la pièce en PETG noir.", "Hey there, Jarvis said he would come later."]

def synth(vname, text, ls):
    from piper import PiperVoice, SynthesisConfig
    v = _V.get(vname) or _V.setdefault(vname, PiperVoice.load(f"{W}/voices/{vname}.onnx" if not vname.startswith("fr_") else os.path.expanduser(f"~/.elonman/voices/{vname}.onnx")))
    parts = []
    for c in v.synthesize(text, syn_config=SynthesisConfig(length_scale=ls)):
        parts.append(c.audio_int16_array); sr = c.sample_rate
    x = np.concatenate(parts).astype(np.float32) / 32768
    return resample_poly(x, SR, sr).astype(np.float32)
_V = {}

def gen():
    out = {}
    for vn in VOICES:
        for ls in (0.85, 1.0, 1.2):
            for i, t in enumerate(HIT):
                out[f"hit|{vn}|{ls}|{i}"] = synth(vn, t, ls)
    for i, t in enumerate(FALSE):
        for vn in ("fr_FR-siwis-medium", "en_US-lessac-medium"):
            out[f"false|{vn}|1.0|{i}"] = synth(vn, t, 1.0)
    np.savez(f"{W}/clips.npz", **out)
    print("clips", len(out), "hit", sum(k.startswith("hit") for k in out))

def pink(n, rng):
    f = np.fft.rfft(rng.standard_normal(n)); f /= np.sqrt(np.maximum(np.arange(len(f)), 1)); x = np.fft.irfft(f, n); return x / x.std()

def condition(x, vol, noise, rng, babble):
    peak = {"loud": 0.5, "normal": 0.15, "quiet": 0.04}[vol]
    x = x / (abs(x).max() + 1e-9) * peak
    if noise == "reverb":
        n = int(0.35 * SR); ir = rng.standard_normal(n) * np.exp(-np.arange(n) / (0.07 * SR)); ir[0] = 1; x = fftconvolve(x, ir / abs(ir).max() * 0.6)[: len(x) + n // 3]
        x = x / (abs(x).max() + 1e-9) * peak
    pad = np.zeros(SR, np.float32)
    y = np.concatenate([pad, x, pad])
    rms = np.sqrt((x ** 2).mean())
    if noise == "white15": y = y + rng.standard_normal(len(y)) * rms * 10 ** (-15 / 20)
    elif noise == "pink8": y = y + pink(len(y), rng) * rms * 10 ** (-8 / 20)
    elif noise == "babble10":
        b = np.resize(babble, len(y)); y = y + b / (b.std() + 1e-9) * rms * 10 ** (-10 / 20)
    else: y = y + rng.standard_normal(len(y)) * 0.0014
    return np.clip(y, -1, 1)

def run(name, vad, speex, fw):
    import openwakeword
    from openwakeword.model import Model
    d = np.load(f"{W}/clips.npz"); keys = list(d.keys())
    kw = dict(wakeword_models=["hey_jarvis"], inference_framework=fw)
    if vad: kw["vad_threshold"] = vad
    if speex: kw["enable_speex_noise_suppression"] = True
    ww = Model(**kw)
    babble = np.concatenate([d[k] for k in keys if k.startswith("false")][:12])
    conds = list(itertools.product(("loud", "normal", "quiet"), ("clean", "white15", "pink8", "babble10", "reverb")))
    rng = np.random.default_rng(1); res = []; t0 = time.time(); audio_s = 0
    for k in keys:
        for vol, noise in conds:
            y = condition(d[k], vol, noise, rng, babble); pcm = (y * 32767).astype(np.int16)
            ww.reset(); s = []
            for i in range(0, len(pcm) - CH + 1, CH):
                s.append(float(ww.predict(pcm[i:i + CH])["hey_jarvis"]))
            s = np.array(s); audio_s += len(pcm) / SR
            res.append(dict(k=k, vol=vol, noise=noise, max=float(s.max()), sus2=float(np.minimum(s[:-1], s[1:]).max()) if len(s) > 1 else 0, dur=len(pcm) / SR))
    json.dump(res, open(f"{W}/res-{name}.json", "w"))
    print(name, "done", round(time.time() - t0), "s, audio", round(audio_s), "s; predict ms/chunk", round(1000 * (time.time() - t0) / (audio_s * SR / CH), 2))

if __name__ == "__main__":
    if sys.argv[1] == "gen": gen()
    else:
        a = sys.argv; run(a[2], float(a[a.index("--vad") + 1]) if "--vad" in a else 0, "--speex" in a, a[a.index("--fw") + 1] if "--fw" in a else "onnx")
