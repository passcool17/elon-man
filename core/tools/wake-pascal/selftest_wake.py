#!/usr/bin/env python
"""Test de la chaîne SANS micro ni service: fabrique des clips de synthèse (voix Piper française, volumes/vitesses/bruit variés)
dans /tmp/wake-selftest, puis lance record_wake.py --fake, train et check dessus. Ne touche ni .env ni le service.
Attention: c'est une voix de synthèse, pas la tienne: ça prouve que la plomberie marche, pas le résultat réel."""
import subprocess
import sys
from pathlib import Path

import numpy as np
from scipy.signal import resample_poly

sys.path.insert(0, str(Path(__file__).parent))
from wake_common import SR, save_wav  # noqa: E402

CORE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CORE))
from elonman import config  # noqa: E402
from piper import PiperVoice, SynthesisConfig  # noqa: E402

OUT = Path("/tmp/wake-selftest")
v = PiperVoice.load(config.get("PIPER_MODEL"))
rng = np.random.default_rng(5)


def tts(text, ls=1.0):
    parts, sr = [], 22050
    for c in v.synthesize(text, syn_config=SynthesisConfig(length_scale=ls, noise_scale=0.9, noise_w_scale=1.0)):
        parts.append(c.audio_int16_array)
        sr = c.sample_rate
    return resample_poly(np.concatenate(parts).astype(np.float32) / 32768, SR, sr)


def clip(x, secs, peak):
    x = x / abs(x).max() * peak
    n = int(secs * SR)
    off = int(rng.uniform(0.2, 0.6) * SR)
    y = np.zeros(n, np.float32)
    seg = x[: n - off]
    y[off: off + len(seg)] = seg
    y += rng.standard_normal(n).astype(np.float32) * 0.0015
    return (np.clip(y, -1, 1) * 32767).astype(np.int16)


OUT.mkdir(exist_ok=True)
for f in OUT.glob("*.wav"):
    f.unlink()
k = 0
for text, secs in (("hey Jarvis", 2.5), ("hey Jarvis", 2.5), ("hey Jarvis", 2.5), ("hey Jarvis, quelle heure est-il", 3.8)):
    for i in range(6):
        k += 1
        save_wav(OUT / f"pos_{k:03d}.wav", clip(tts(text, rng.choice([0.85, 1.0, 1.2])), secs, rng.choice([0.5, 0.15, 0.05])))
sentences = ["Bonjour, comment ça va aujourd'hui ?", "Je pense que le robot va bien marcher demain.", "Hey Travis, tu viens souper ce soir ?",
             "Les nouvelles de ce soir parlent du hockey.", "Il faut imprimer la pièce en PETG noir.", "Pas de problème, on se voit demain matin.",
             "Le service est très bon dans ce restaurant.", "Hey Harvey, comment était ta journée ?", "Où est-ce que j'ai mis mes clés ?", "Merci beaucoup, à la prochaine.",
             "Je vais préparer du café pour tout le monde.", "On pourrait regarder un film ce soir si tu veux."]
for i, t in enumerate(sentences[:7], 1):
    save_wav(OUT / f"neg_{i:02d}.wav", clip(tts(t), 2.8, 0.15))
talk = np.concatenate([tts(t) for t in sentences * 3]) / 3.0
save_wav(OUT / "neg_talk.wav", (np.resize(talk, 60 * SR) / abs(talk).max() * 0.15 * 32767).astype(np.int16))
print("clips de synthèse prêts:", len(list(OUT.glob("*.wav"))))
H = Path(__file__).parent
py = str(CORE / ".venv311/bin/python")
sess = Path("/tmp/wake-selftest-session")
subprocess.run(["rm", "-rf", str(sess)])
for step in (["record_wake.py", "--fake", str(OUT), "--out", str(sess), "--no-service"],
             ["train_wake_verifier.py", str(sess)], ["check_wake_verifier.py", str(sess)]):
    r = subprocess.run([py, str(H / step[0])] + step[1:])
    print(f"-- {step[0]} code {r.returncode}")
