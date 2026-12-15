#!/usr/bin/env python
"""Enregistre ta voix pour entraîner « Hey Jarvis » (≈ 5 minutes). Les consignes sont dites à voix haute (voix du robot) et écrites ici.

Étapes : test du micro, 24 x « Hey Jarvis » (4 façons), 7 mots qui ressemblent, 1 minute de conversation normale, 10 s de silence.
Le robot (service elonman) est arrêté pendant l'enregistrement et redémarré à la fin, même si tu fais Ctrl-C.
Options : --mute (pas de voix/bip), --no-service (ne touche pas au service), --tv (ajoute 30 s de télé/musique), --fake DOSSIER (test sans micro).
"""
import argparse
import queue
import subprocess
import sys
import tempfile
import time
import wave
from datetime import datetime
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from wake_common import ROOT, SR, CH, rms_blocks, save_wav, say  # noqa: E402

CORE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CORE))
from elonman import config  # noqa: E402

LOOKALIKES = ["Hey Travis", "Hey Harvey", "Okay Google", "Alexa", "Hey Siri", "Hé Marcel", "Le service est bon"]
GROUPS = [
    ("Dis Hey Jarvis comme tu le dis d'habitude. Après chaque bip.", 6, 2.5, "normal"),
    ("Maintenant un peu plus doucement, comme si tu étais fatigué.", 6, 2.5, "doux"),
    ("Maintenant recule d'un pas ou deux, comme si tu parlais depuis le salon.", 6, 2.5, "loin"),
    ("Maintenant dis Hey Jarvis, puis une question, par exemple: quelle heure est-il ?", 6, 3.8, "question"),
]


class Voice:
    def __init__(self, mute):
        self.mute, self.dir, self.voice = mute, Path(tempfile.mkdtemp(prefix="wake-prompts-")), None
        self.beep_path = self.dir / "beep.wav"
        sr, n = 22050, int(0.14 * 22050)
        t = np.arange(n) / sr
        x = 0.35 * np.sin(2 * np.pi * 1000 * t) * np.minimum(1, np.minimum(np.arange(n), n - np.arange(n)) / (0.01 * sr))
        with wave.open(str(self.beep_path), "wb") as w:
            w.setnchannels(1), w.setsampwidth(2), w.setframerate(sr)
            w.writeframes((x * 32767).astype("<i2").tobytes())

    def _load(self):
        if self.voice is None:
            from piper import PiperVoice
            self.voice = PiperVoice.load(config.get("PIPER_MODEL"))
        return self.voice

    def say(self, text):
        say("  >", text)
        if self.mute:
            return
        path = self.dir / f"{abs(hash(text))}.wav"
        if not path.exists():
            v = self._load()
            with wave.open(str(path), "wb") as w:
                first = True
                for c in v.synthesize(text):
                    if first:
                        w.setnchannels(1), w.setsampwidth(2), w.setframerate(c.sample_rate)
                        first = False
                    w.writeframes(c.audio_int16_bytes)
        subprocess.run(["aplay", "-q", str(path)], check=False)

    def beep(self):
        if not self.mute:
            subprocess.run(["aplay", "-q", str(self.beep_path)], check=False)


class Mic:
    def __init__(self):
        import sounddevice as sd
        self.q = queue.Queue()
        self.stream = sd.InputStream(samplerate=SR, channels=1, dtype="int16", blocksize=CH,
                                     callback=lambda d, f, t, s: self.q.put(d[:, 0].copy()))
        self.stream.start()

    def record(self, seconds):
        while not self.q.empty():
            self.q.get_nowait()
        n, out = int(seconds * SR / CH) + 1, []
        for _ in range(n):
            out.append(self.q.get())
        return np.concatenate(out)[: int(seconds * SR)]

    def close(self):
        self.stream.stop(), self.stream.close()


class FakeMic:
    """Test only: serves wavs from DIR/pos_*.wav for 'record' calls <= 4 s, noise otherwise."""
    def __init__(self, folder):
        from wake_common import load_wav
        self.pos = [load_wav(p) for p in sorted(Path(folder).glob("pos_*.wav"))]
        self.neg_short = [load_wav(p) for p in sorted(Path(folder).glob("neg_[0-9]*.wav"))]
        self.neg_talk = [load_wav(Path(folder) / "neg_talk.wav")]
        self.j = 0

    def record(self, seconds):
        n = int(seconds * SR)
        self.calls = getattr(self, "calls", 0) + 1
        if seconds >= 50:
            x = np.resize(np.concatenate(self.neg_talk), n)
        elif seconds >= 9:
            x = np.zeros(n)
        elif seconds == 2.8:                     # lookalike words
            x = self.neg_short[self.j % len(self.neg_short)]
            self.j += 1
        else:                                    # call 1 = mic level test, then the 24 clips in order
            x = self.pos[max(self.calls - 2, 0) % len(self.pos)]
        x = np.concatenate([x, np.zeros(n)])[:n]
        return x.astype(np.int16)

    def close(self):
        pass


def speech_ok(pcm):
    b = rms_blocks(pcm)
    floor = float(np.percentile(b, 10)) if len(b) else 0
    return float(b.max()) >= max(0.008, 5 * floor) if len(b) else False


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--mute", action="store_true")
    ap.add_argument("--no-service", action="store_true")
    ap.add_argument("--tv", action="store_true")
    ap.add_argument("--fake")
    ap.add_argument("--out")
    a = ap.parse_args()
    out = Path(a.out) if a.out else ROOT / ("session-" + datetime.now().strftime("%Y%m%d-%H%M"))
    pos_dir, neg_dir = out / "pos", out / "neg"
    pos_dir.mkdir(parents=True, exist_ok=True), neg_dir.mkdir(parents=True, exist_ok=True)
    stopped = False
    if not a.no_service and not a.fake:
        subprocess.run(["systemctl", "--user", "stop", "elonman"], check=False)
        stopped = True
        say("Robot arrêté pendant l'enregistrement (il redémarre à la fin).")
    voice, mic = Voice(a.mute or bool(a.fake)), None
    meta = {"started": datetime.now().isoformat(timespec="seconds"), "pos": [], "neg": [], "weak": []}
    try:
        mic = FakeMic(a.fake) if a.fake else Mic()
        voice.say("Salut Pascal. On entraîne Hey Jarvis sur ta voix. Ça prend environ cinq minutes. "
                  "Après chaque bip, parle. Reste à ta place habituelle devant le micro.")
        for _ in range(3):
            voice.say("Test du micro. Après le bip, dis Hey Jarvis.")
            voice.beep(); time.sleep(0.2)
            x = mic.record(2.5)
            peak = float(rms_blocks(x).max())
            say(f"    niveau: {peak:.3f}")
            if peak < 0.01:
                voice.say("Je t'entends très faible. Rapproche-toi un peu du micro.")
            elif np.abs(x).max() > 32000:
                voice.say("C'est trop fort, ça sature. Parle un peu moins fort.")
            else:
                voice.say("Parfait, je t'entends bien.")
                break
        k = 0
        for intro, count, secs, tag in GROUPS:
            voice.say(intro)
            for _ in range(count):
                k += 1
                for attempt in (1, 2):
                    time.sleep(0.5)
                    voice.beep(); time.sleep(0.2)
                    say(f"  [{k}/24] parle…")
                    x = mic.record(secs)
                    if speech_ok(x):
                        break
                    if attempt == 1:
                        voice.say("Je ne t'ai pas entendu. On la refait.")
                else:
                    meta["weak"].append(k)
                p = pos_dir / f"pos_{k:03d}_{tag}.wav"
                save_wav(p, x)
                meta["pos"].append(p.name)
        voice.say("Maintenant, des mots qui ressemblent mais qui ne sont pas Hey Jarvis. Répète-les après le bip.")
        for i, phrase in enumerate(LOOKALIKES, 1):
            voice.say(f"Dis: {phrase}")
            time.sleep(0.2); voice.beep(); time.sleep(0.2)
            x = mic.record(2.8)
            p = neg_dir / f"neg_look_{i:02d}.wav"
            save_wav(p, x), meta["neg"].append(p.name)
        voice.say("Maintenant, parle normalement pendant une minute, comme si tu jasais avec quelqu'un. "
                  "Raconte ta journée ou lis une page. Ne dis pas Hey Jarvis. Un deuxième bip te dira quand arrêter.")
        voice.beep(); time.sleep(0.2)
        say("  1 minute de conversation…")
        x = mic.record(60.0)
        voice.beep()
        p = neg_dir / "neg_parle.wav"
        save_wav(p, x), meta["neg"].append(p.name)
        if a.tv:
            voice.say("Mets la télé ou de la musique à volume normal. Ne parle pas. Bip dans quelques secondes.")
            time.sleep(4); voice.beep(); time.sleep(0.2)
            x = mic.record(30.0); voice.beep()
            p = neg_dir / "neg_tele.wav"
            save_wav(p, x), meta["neg"].append(p.name)
        voice.say("Dernière étape. Dix secondes de silence.")
        voice.beep(); time.sleep(0.2)
        x = mic.record(10.0)
        p = neg_dir / "neg_silence.wav"
        save_wav(p, x), meta["neg"].append(p.name)
        voice.say("Merci Pascal, c'est fini. Je calcule.")
        meta["finished"] = datetime.now().isoformat(timespec="seconds")
    finally:
        if mic:
            mic.close()
        (out / "meta.json").write_text(__import__("json").dumps(meta, indent=1))
        latest = ROOT / "latest"
        if not a.out:
            if latest.is_symlink() or latest.exists():
                latest.unlink()
            latest.symlink_to(out)
        if stopped:
            subprocess.run(["systemctl", "--user", "start", "elonman"], check=False)
            say("Robot redémarré.")
    say(f"Enregistrements dans {out}")


if __name__ == "__main__":
    main()
