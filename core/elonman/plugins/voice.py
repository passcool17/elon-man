"""Voice: wake word -> record -> local speech-to-text -> brain -> speak.

Barge-in: while he talks, loud input for ~0.3 s stops him and he listens.
Use a speakerphone with echo cancelling, or he'll interrupt himself.

Tuning (all in .env, all optional):
  WAKE_THRESHOLD   score to wake (default 0.5; 0.25 suits a French accent, see docs/voice-tuning.md)
  WAKE_VAD         openWakeWord Silero VAD gate, 0 = off (default 0.5): fewer false wakes
  WAKE_SPEEX       1 = Speex noise suppression (needs speexdsp-ns)
  WAKE_VERIFIER    path to a personal verifier (tools/wake-pascal); then WAKE_THRESHOLD applies to ITS score
  WAKE_VERIFIER_GATE  base score above which the verifier is asked (default 0.05)
  WAKE_BEEP        1 = short soft beep as soon as he wakes (default 1), 0 = off
  WAKE_NEAR        log "wake_near" events for scores between this and the threshold (default 0.12)
  VOICE_SILENCE_S  quiet needed after speech to stop recording (default 0.6)
  VOICE_SPEC_S     start transcribing after this much quiet, before the silence is over (default 0.3)
  WHISPER_ENCODER_S  seconds of audio the Whisper encoder looks at (default 30 = stock). 15 is ~0.8 s faster
                   on this mini PC for a small loss in accuracy; 0/30 = off
  WHISPER_PROMPT   optional text that primes Whisper's vocabulary/accent (default none)
  WHISPER_*        model, language, threads, beam
  VOICE_BARGE_IN   1 = loud speech while he talks cuts him off (old behaviour, default 0: on a mini PC without
                   echo cancelling the mic hears his own speaker and he interrupted himself)
  VOICE_TTS_TAIL_S audio ignored after he stops talking, so the end of his own voice / room echo is not
                   taken for a wake word or a question (default 0.4)
"""
import os
import queue
import re
import shutil
import subprocess
import tempfile
import threading
import time
import wave

from .. import config
from . import brain, stt_corrections

SR = 16000
CHUNK = 1280          # 80 ms, what openWakeWord expects

# Whisper invents these on near-silence.
_HALLUCINATION = re.compile(r"amara\.org|sous-titr|merci d'avoir regard|abonnez-vous|thanks for watching", re.I)


def _rms(x):
    import numpy as np
    return float(np.sqrt(np.mean((x.astype(np.float32) / 32768.0) ** 2)))


def start(core):
    threading.Thread(target=_run, args=(core,), daemon=True, name="voice").start()


def _shorten_encoder(seconds):
    """Whisper always encodes a padded 30 s window, which is most of its CPU time for a 3 s question.
    Pad to `seconds` instead (faster-whisper's pad_or_trim); audio longer than that keeps the stock window."""
    if not 5 <= seconds < 30:
        return
    try:
        import faster_whisper.transcribe as T
        if getattr(T.pad_or_trim, "_elonman", False):
            return
        orig, frames = T.pad_or_trim, int(seconds * 100)

        def pad_or_trim(array, length=3000, **kw):
            return orig(array, frames if length == 3000 and array.shape[-1] <= frames else length, **kw)

        pad_or_trim._elonman = True
        T.pad_or_trim = pad_or_trim
    except Exception:
        pass


class _Stt:
    """Whisper wrapper that can run speculatively while the user may still be finishing a sentence."""

    def __init__(self, model, beam):
        self.model, self.beam = model, beam
        self.language = config.get("WHISPER_LANGUAGE", "en") or "en"
        self.vad_filter = config.get_int("WHISPER_VAD_FILTER", 1) == 1
        self.prompt = config.get("WHISPER_PROMPT") or None
        _shorten_encoder(config.get_int("WHISPER_ENCODER_S", 30))

    def transcribe(self, audio_i16):
        import numpy as np
        segs, _ = self.model.transcribe(audio_i16.astype(np.float32) / 32768.0, language=self.language,
                                        beam_size=self.beam, vad_filter=self.vad_filter,
                                        without_timestamps=True, condition_on_previous_text=False,
                                        initial_prompt=self.prompt)
        return " ".join(s.text.strip() for s in segs).strip()

    def spawn(self, audio_i16):
        job = {"t0": time.monotonic(), "n": len(audio_i16), "text": None, "t1": None}

        def work():
            try:
                job["text"] = self.transcribe(audio_i16)
            except Exception as e:
                job["error"] = str(e)[:200]
            job["t1"] = time.monotonic()
            job["done"].set()

        job["done"] = threading.Event()
        threading.Thread(target=work, daemon=True, name="stt").start()
        return job


def _record(q, stt, silence_s=None, spec_s=None, max_s=12.0, level=0.015, deaf_s=0.0):
    """Collect audio until VOICE_SILENCE_S of quiet after speech, or 12 s.

    After VOICE_SPEC_S of quiet a transcription starts early on what we have; if he keeps
    talking it is thrown away, otherwise its result is ready sooner than a transcribe that
    starts only once the full silence is over.
    deaf_s: ignore loudness for the first seconds (our own wake beep).

    Returns (audio, speech_end, spec_job) or (None, None, None). speech_end is the monotonic
    time of the last loud chunk: where the user actually stopped talking.
    """
    import numpy as np

    if silence_s is None:
        silence_s = config.get_float("VOICE_SILENCE_S", 0.6)
    if spec_s is None:
        spec_s = config.get_float("VOICE_SPEC_S", 0.3)
    spec_s = min(spec_s, silence_s)
    chunks, quiet, heard, last_loud, spec = [], 0.0, False, None, None
    t0 = time.time()
    while time.time() - t0 < max_s:
        c = q.get()
        chunks.append(c)
        if len(chunks) * CHUNK / SR <= deaf_s:
            continue
        if _rms(c) > level:
            heard, quiet, last_loud, spec = True, 0.0, time.monotonic(), None
        else:
            quiet += CHUNK / SR
            if heard and spec is None and quiet >= spec_s and stt is not None:
                spec = stt.spawn(np.concatenate(chunks))
            if (heard and quiet > silence_s) or (not heard and quiet > 4.0):
                break
    if not heard:
        return None, None, None
    return np.concatenate(chunks), last_loud, spec


def _make_beep():
    """A 90 ms soft rising chirp in a temp wav, or None if aplay is missing."""
    import numpy as np
    if not shutil.which("aplay"):
        return None
    sr, n = 22050, int(0.09 * 22050)
    t = np.arange(n) / sr
    f = 1000 + 700 * t / t[-1]
    x = 0.18 * np.sin(2 * np.pi * np.cumsum(f) / sr) * np.minimum(1, np.minimum(np.arange(n), n - np.arange(n)) / (0.01 * sr))
    path = os.path.join(tempfile.gettempdir(), "elonman-wake-beep.wav")
    with wave.open(path, "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(sr)
        w.writeframes((x * 32767).astype("<i2").tobytes())
    return path


def _run(core):
    import numpy as np
    import sounddevice as sd
    import openwakeword
    from openwakeword.model import Model
    from faster_whisper import WhisperModel

    wake = config.get("WAKE_MODEL", "hey_jarvis")
    if not wake.endswith((".onnx", ".tflite")):
        openwakeword.utils.download_models()
    kw = {}
    vad = config.get_float("WAKE_VAD", 0.5)
    if vad > 0:
        kw["vad_threshold"] = vad
    if config.get_int("WAKE_SPEEX", 0) == 1:
        kw["enable_speex_noise_suppression"] = True
    verifier = os.path.expanduser(config.get("WAKE_VERIFIER"))
    if verifier and os.path.exists(verifier):
        kw["custom_verifier_models"] = {wake: verifier}
        kw["custom_verifier_threshold"] = config.get_float("WAKE_VERIFIER_GATE", 0.05)
    else:
        verifier = ""
    ww = Model(wakeword_models=[wake], inference_framework="onnx", **kw)
    threshold = config.get_float("WAKE_THRESHOLD", 0.5)
    near_floor = config.get_float("WAKE_NEAR", 0.12)
    beep = _make_beep() if config.get_int("WAKE_BEEP", 1) == 1 else None
    # cpu_threads 8 on 16 cores: measured ~0.15 s faster than the default 4 or 16.
    model = WhisperModel(config.get("WHISPER_MODEL", "small.en"), device="cpu", compute_type="int8",
                         cpu_threads=config.get_int("WHISPER_THREADS", 8))
    stt = _Stt(model, config.get_int("WHISPER_BEAM", 1))
    # First real transcribe is slower (allocations): do one now on 1 s of faint noise.
    try:
        stt.transcribe((np.random.default_rng(0).standard_normal(SR) * 330).astype(np.int16))
    except Exception:
        pass
    core.bus.emit("voice_ready", wake=wake, threshold=threshold, vad=vad, beep=bool(beep), verifier=bool(verifier))

    q = queue.Queue()

    def on_audio(indata, frames, t, status):
        q.put(indata[:, 0].copy())

    barge_in = config.get_int("VOICE_BARGE_IN", 0) == 1
    tail_s = config.get_float("VOICE_TTS_TAIL_S", 0.4)
    was_speaking, guard_until = False, 0.0
    core.bus.emit("voice_tuning", barge_in=barge_in, tts_tail_s=tail_s,
                  silence_s=config.get_float("VOICE_SILENCE_S", 0.6), stt_language=stt.language,
                  stt_prompt=bool(stt.prompt), whisper=config.get("WHISPER_MODEL", "small.en"))
    loud, listen_now = 0, False
    near_peak, near_t = 0.0, 0.0
    with sd.InputStream(samplerate=SR, channels=1, dtype="int16", blocksize=CHUNK, callback=on_audio):
        while True:
            chunk = q.get()

            if core.speaker.speaking():
                was_speaking = True
                if barge_in:
                    loud = loud + 1 if _rms(chunk) > 0.04 else 0
                    if loud >= 4:
                        core.speaker.stop()
                        core.bus.emit("barge_in")
                        loud, listen_now = 0, True
                continue

            if listen_now:
                was_speaking = False          # barge-in: keep listening, no tail guard
            if was_speaking and not listen_now:   # he just finished talking: drop what the mic queued meanwhile
                was_speaking = False
                while True:
                    try:
                        q.get_nowait()
                    except queue.Empty:
                        break
                guard_until = time.monotonic() + tail_s
                ww.reset()
                loud = 0
                continue
            if time.monotonic() < guard_until:
                continue

            score = float(max(ww.predict(chunk).values()))
            now = time.monotonic()
            if near_floor <= score < threshold:
                near_peak, near_t = max(near_peak, score), now
            elif near_peak and now - near_t > 1.0:
                core.bus.emit("wake_near", score=round(float(near_peak), 2))   # a miss we can tune from
                near_peak = 0.0
            if not listen_now and score < threshold:
                continue

            from_barge_in = listen_now
            listen_now = False
            ww.reset()
            near_peak = 0.0
            if beep and not from_barge_in:
                subprocess.Popen(["aplay", "-q", beep], stdin=subprocess.DEVNULL,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            core.bus.emit("wake_word", **({} if from_barge_in else {"score": round(float(score), 2)}))
            core.set_face("listen")
            audio, speech_end, spec = _record(q, stt, deaf_s=0.2 if beep and not from_barge_in else 0.0)
            if audio is None:
                core.set_face("idle")
                continue
            core.set_face("think")
            t_commit = time.monotonic()
            if spec is not None and not spec["done"].is_set():
                spec["done"].wait()
            if spec is not None and "error" not in spec:
                text, t_start = spec["text"], spec["t0"]
            else:
                t_start = time.monotonic()
                text = stt.transcribe(audio)
            t_ready = time.monotonic()
            text = stt_corrections.correct(text)   # name fixes (Helen/Ellen -> Elon, Jovis -> Jarvis); never raises
            marks = {"speech_end": speech_end,
                     "silence_wait_ms": round((t_commit - speech_end) * 1000),
                     "stt_ms": round(max(0.0, t_ready - t_commit) * 1000),
                     "stt_total_ms": round((t_ready - t_start) * 1000) if spec is None else round((spec["t1"] - t_start) * 1000),
                     "stt_early": spec is not None}
            if not text or _HALLUCINATION.search(text):
                core.set_face("idle")
                continue
            core.bus.emit("heard", text=text)
            threading.Thread(target=brain.handle, args=(core, text, marks), daemon=True).start()
