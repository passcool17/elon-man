"""Speaking out loud. macOS `say` by default, Piper if PIPER_MODEL is set.

Piper runs inside this process: the voice is loaded once at start (the old
`piper` subprocess reloaded the 63 MB model on every sentence, ~0.7 s), and the
audio is streamed to `aplay` one Piper sentence at a time, so he starts talking
after the first sentence instead of after the whole reply.

stop() cuts him off mid-sentence; the voice plugin calls it on barge-in.
"""
import shutil
import subprocess
import tempfile
import threading
import time

from . import config


class Speaker:
    def __init__(self, core):
        self.core = core
        self._proc = None
        self._lock = threading.Lock()
        self.piper_model = config.get("PIPER_MODEL")
        self._voice = None
        self._voice_failed = False
        self._voice_lock = threading.Lock()
        self._gen = 0          # bumped by every say()/stop(); a stale synth thread gives up
        if self._piper_wanted():
            threading.Thread(target=self._preload, daemon=True, name="piper-preload").start()

    # ---- state ----
    def speaking(self) -> bool:
        p = self._proc
        return p is not None and p.poll() is None

    def stop(self):
        with self._lock:
            self._gen += 1
            if self.speaking():
                self._proc.terminate()
                self.core.bus.emit("speech_stopped")
            self._proc = None

    # ---- Piper in process ----
    def _piper_wanted(self) -> bool:
        return bool(self.piper_model) and bool(shutil.which("aplay"))

    def _load_voice(self):
        with self._voice_lock:
            if self._voice is None and not self._voice_failed:
                try:
                    from piper import PiperVoice
                    self._voice = PiperVoice.load(self.piper_model)
                except Exception as e:  # old piper-tts or bad model: use the CLI path
                    self._voice_failed = True
                    self.core.bus.emit("piper_inprocess_unavailable", error=str(e)[:200])
        return self._voice

    def _preload(self):
        voice = self._load_voice()
        if voice is not None:
            try:
                list(voice.synthesize("Bonjour."))   # warm the ONNX session
            except Exception:
                pass

    def _stream_piper(self, text: str, voice, marks, t0, gen):
        """Synthesise sentence by sentence and feed raw PCM to aplay."""
        proc = None
        try:
            for chunk in voice.synthesize(text):
                if proc is None:
                    with self._lock:
                        if gen != self._gen:      # stop() or a newer say() took over
                            return
                        proc = subprocess.Popen(
                            ["aplay", "-q", "-t", "raw", "-f", "S16_LE", "-c", "1",
                             "-r", str(chunk.sample_rate), "-"],
                            stdin=subprocess.PIPE)
                        self._proc = proc
                    self._first_audio(marks, t0)
                elif self._proc is not proc:      # barge-in or a newer say()
                    break
                proc.stdin.write(chunk.audio_int16_bytes)
            if proc is not None:
                proc.stdin.close()
        except (BrokenPipeError, OSError):
            pass                                  # aplay was terminated (barge-in)
        except Exception as e:
            self.core.bus.emit("speech_error", error=str(e)[:200])
        if proc is not None:
            if self._proc is not proc and proc.poll() is None:
                proc.terminate()
            self._wait(proc)
        else:
            with self._lock:
                if gen == self._gen:
                    self.core.set_face("idle")

    def _first_audio(self, marks, t0):
        """First audio bytes are going to the sound card: log the latency breakdown."""
        if not marks:
            return
        now = time.monotonic()
        ev = {k: v for k, v in marks.items() if k != "speech_end"}
        ev["tts_first_audio_ms"] = round((now - t0) * 1000)
        if "speech_end" in marks:
            ev["since_speech_end_ms"] = round((now - marks["speech_end"]) * 1000)
        self.core.bus.emit("latency", **ev)

    # ---- public ----
    def say(self, text: str, marks: dict | None = None):
        text = text.strip()
        if not text:
            return
        self.stop()
        with self._lock:
            gen = self._gen
        t0 = time.monotonic()
        voice = self._load_voice() if self._piper_wanted() else None
        if voice is not None:
            self.core.set_face("talk")
            self.core.bus.emit("said", text=text[:200])
            threading.Thread(target=self._stream_piper, args=(text, voice, marks, t0, gen),
                             daemon=True, name="speech").start()
            return
        cmd = self._command(text)
        with self._lock:
            self._proc = subprocess.Popen(cmd)
            proc = self._proc
        self._first_audio(marks, t0)
        self.core.set_face("talk")
        self.core.bus.emit("said", text=text[:200])
        threading.Thread(target=self._wait, args=(proc,), daemon=True).start()

    def _command(self, text):
        if self.piper_model and shutil.which("piper"):
            wav = tempfile.NamedTemporaryFile(suffix=".wav", delete=False).name
            subprocess.run(["piper", "--model", self.piper_model, "--output_file", wav],
                           input=text.encode(), check=True, capture_output=True)
            return ["afplay", wav] if shutil.which("afplay") else ["aplay", wav]
        if shutil.which("say"):
            return ["say", text]
        print(f"[speech] no voice installed, would say: {text}")
        return ["true"]

    def _wait(self, proc):
        proc.wait()
        with self._lock:
            if self._proc is proc:
                self._proc = None
                self.core.set_face("idle")
