"""Voice: wake word -> record -> local speech-to-text -> brain -> speak.

Barge-in: while he talks, loud input for ~0.3 s stops him and he listens.
Use a speakerphone with echo cancelling, or he'll interrupt himself.
"""
import queue
import threading
import time

from .. import config
from . import brain

SR = 16000
CHUNK = 1280          # 80 ms, what openWakeWord expects


def _rms(x):
    import numpy as np
    return float(np.sqrt(np.mean((x.astype(np.float32) / 32768.0) ** 2)))


def start(core):
    threading.Thread(target=_run, args=(core,), daemon=True, name="voice").start()


def _record(q, silence_s=None, max_s=12.0, level=0.015):
    """Collect audio until VOICE_SILENCE_S (default 0.6 s) of quiet after speech, or 12 s.

    Returns (audio, speech_end) or (None, None). speech_end is the monotonic time of the
    last loud chunk: where the user actually stopped talking.
    """
    import numpy as np

    if silence_s is None:
        silence_s = config.get_float("VOICE_SILENCE_S", 0.6)
    chunks, quiet, heard, last_loud = [], 0.0, False, None
    t0 = time.time()
    while time.time() - t0 < max_s:
        c = q.get()
        chunks.append(c)
        if _rms(c) > level:
            heard, quiet, last_loud = True, 0.0, time.monotonic()
        else:
            quiet += CHUNK / SR
            if (heard and quiet > silence_s) or (not heard and quiet > 4.0):
                break
    return (np.concatenate(chunks), last_loud) if heard else (None, None)


def _run(core):
    import numpy as np
    import sounddevice as sd
    import openwakeword
    from openwakeword.model import Model
    from faster_whisper import WhisperModel

    wake = config.get("WAKE_MODEL", "hey_jarvis")
    if not wake.endswith((".onnx", ".tflite")):
        openwakeword.utils.download_models()
    ww = Model(wakeword_models=[wake], inference_framework="onnx")
    threshold = config.get_float("WAKE_THRESHOLD", 0.5)
    # cpu_threads 8 on 16 cores: measured ~0.15 s faster than the default 4 or 16.
    stt = WhisperModel(config.get("WHISPER_MODEL", "small.en"), device="cpu", compute_type="int8",
                       cpu_threads=config.get_int("WHISPER_THREADS", 8))
    beam = config.get_int("WHISPER_BEAM", 1)
    # First real transcribe is slower (allocations): do one now on 1 s of faint noise.
    try:
        noise = (np.random.default_rng(0).standard_normal(SR) * 0.01).astype(np.float32)
        list(stt.transcribe(noise, language=config.get("WHISPER_LANGUAGE", "en") or "en",
                            beam_size=beam, vad_filter=False)[0])
    except Exception:
        pass
    core.bus.emit("voice_ready", wake=wake)

    q = queue.Queue()

    def on_audio(indata, frames, t, status):
        q.put(indata[:, 0].copy())

    loud, listen_now = 0, False
    with sd.InputStream(samplerate=SR, channels=1, dtype="int16", blocksize=CHUNK, callback=on_audio):
        while True:
            chunk = q.get()

            if core.speaker.speaking():
                loud = loud + 1 if _rms(chunk) > 0.04 else 0
                if loud >= 4:
                    core.speaker.stop()
                    core.bus.emit("barge_in")
                    loud, listen_now = 0, True
                continue

            scores = ww.predict(chunk)
            if not listen_now and max(scores.values()) < threshold:
                continue

            listen_now = False
            ww.reset()
            core.bus.emit("wake_word")
            core.set_face("listen")
            audio, speech_end = _record(q)
            if audio is None:
                core.set_face("idle")
                continue
            core.set_face("think")
            language = config.get("WHISPER_LANGUAGE", "en") or "en"
            t_stt = time.monotonic()
            segments, _ = stt.transcribe(audio.astype(np.float32) / 32768.0, language=language,
                                         beam_size=beam, vad_filter=True)
            text = " ".join(s.text.strip() for s in segments).strip()
            marks = {"speech_end": speech_end,
                     "silence_wait_ms": round((t_stt - speech_end) * 1000),
                     "stt_ms": round((time.monotonic() - t_stt) * 1000)}
            if not text:
                core.set_face("idle")
                continue
            core.bus.emit("heard", text=text)
            threading.Thread(target=brain.handle, args=(core, text, marks), daemon=True).start()
