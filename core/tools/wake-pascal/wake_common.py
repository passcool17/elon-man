"""Shared helpers for the personal "Hey Jarvis" verifier (record / train / check / install)."""
import json
import os
import sys
import wave
from pathlib import Path

import numpy as np

SR, CH = 16000, 1280
NAME = "hey_jarvis"
ROOT = Path(os.environ.get("ELONMAN_HOME", Path.home() / ".elonman")) / "wake"
VAD = 0.5          # same as WAKE_VAD in .env
GATE = 0.05        # base score above which the verifier is asked (WAKE_VERIFIER_GATE)


def session_dir(arg=None) -> Path:
    if arg:
        return Path(arg).expanduser()
    return (ROOT / "latest").resolve()


def save_wav(path, pcm):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(SR)
        w.writeframes(np.asarray(pcm, dtype="<i2").tobytes())


def load_wav(path):
    with wave.open(str(path), "rb") as w:
        assert w.getframerate() == SR and w.getnchannels() == 1, f"{path}: need 16 kHz mono"
        return np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(np.int16)


def new_model(vad=0.0, verifier=None, gate=GATE):
    from openwakeword.model import Model
    kw = {"vad_threshold": vad} if vad else {}
    m = Model(wakeword_models=[NAME], inference_framework="onnx", **kw)
    if verifier is not None:
        m.custom_verifier_models = {NAME: verifier}
        m.custom_verifier_threshold = gate
    return m


def run_frames(m, pcm, with_feats=False):
    """Stream a clip like the live service does (80 ms chunks, 1 s of silence first). Returns scores[, feats]."""
    m.reset()
    x = np.concatenate([np.zeros(SR, np.int16), np.asarray(pcm, np.int16), np.zeros(CH * 3, np.int16)])
    scores, feats = [], []
    for i in range(0, len(x) - CH + 1, CH):
        scores.append(float(m.predict(x[i:i + CH])[NAME]))
        if with_feats:
            feats.append(m.preprocessor.get_features(m.model_inputs[NAME])[0])
    return (np.array(scores), np.array(feats)) if with_feats else np.array(scores)


def rms_blocks(pcm, n=CH):
    x = np.asarray(pcm, np.float32) / 32768
    return np.array([np.sqrt(np.mean(x[i:i + n] ** 2)) for i in range(0, max(len(x) - n, 1), n)])


def say(*a):
    print(*a, flush=True)


def load_json(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))
