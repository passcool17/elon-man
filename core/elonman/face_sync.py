"""Face sync: the mouth follows the real audio, and the face follows the robot's state.

Everything about the face that lives on the PC is in this file, so the speech
and voice code only needs a few one-line hooks.

1. Mouth envelope.  When Piper has made a wav file, `envelope()` turns it into
   one (open, spread) pair every 40 ms.  `MouthStream` sends those pairs to the
   body a little ahead of time, each chunk saying "sample 0 shows in D ms", so
   the body can line them up with the sound even though the serial link has
   jitter.  The body falls back to a made-up syllable animation when nothing
   arrives (for example macOS `say`, which gives no wav file).

   open   = loudness (RMS), gated and compressed.
   spread = zero-crossing rate: low for vowels like "oo", high for "s" and "ee".
   This is a cheap stand-in for visemes, not phoneme-accurate lip sync.

2. Mood rules.  `FaceDirector.resolve()` turns "idle" into "think (job)" while a
   job is out with Grok Bot, and shows the "error" face when the brain or the
   bridge failed.
"""
import array
import threading
import time
import wave
from dataclasses import dataclass

from . import config

DT_MS = 40               # envelope step: 25 samples per second
CHUNK = 8                # samples per serial line (about 320 ms of mouth)
LOOKAHEAD_S = 0.45       # send a chunk this long before it is due

ZCR_LOW_HZ, ZCR_HIGH_HZ = 600.0, 3200.0


@dataclass
class Envelope:
    dt_ms: int
    open: list     # 0..99
    spread: list   # 0..99

    def __len__(self):
        return len(self.open)

    @property
    def seconds(self) -> float:
        return len(self.open) * self.dt_ms / 1000.0


# ---------------------------------------------------------------- audio -> envelope
def _read_wav(path):
    with wave.open(str(path), "rb") as w:
        if w.getsampwidth() != 2:
            raise ValueError("only 16-bit wav is supported")
        sr, ch = w.getframerate(), w.getnchannels()
        raw = w.readframes(w.getnframes())
    pcm = array.array("h")
    pcm.frombytes(raw)
    if ch > 1:
        pcm = pcm[::ch]
    return pcm, sr


def _features_np(pcm, sr, dt_ms):
    import numpy as np
    hop = max(1, int(sr * dt_ms / 1000))
    n = len(pcm) // hop
    x = np.frombuffer(pcm, dtype=np.int16)[: n * hop].astype(np.float32).reshape(n, hop)
    rms = np.sqrt((x ** 2).mean(axis=1)) / 32768.0
    sign = np.signbit(x).astype(np.int8)
    zc = np.abs(np.diff(sign, axis=1)).sum(axis=1) / (hop / sr) / 2.0
    return rms.tolist(), zc.tolist()


def _features_py(pcm, sr, dt_ms):
    hop = max(1, int(sr * dt_ms / 1000))
    rms, zc = [], []
    for i in range(len(pcm) // hop):
        seg = pcm[i * hop:(i + 1) * hop]
        rms.append((sum(v * v for v in seg) / hop) ** 0.5 / 32768.0)
        c = sum(1 for a, b in zip(seg, seg[1:]) if (a < 0) != (b < 0))
        zc.append(c / (hop / sr) / 2.0)
    return rms, zc


def _features(pcm, sr, dt_ms):
    """RMS (0..1) and zero-crossing rate (crossings per second / 2, roughly Hz) per hop.
    numpy when it is installed (voice extras), plain Python otherwise."""
    try:
        return _features_np(pcm, sr, dt_ms)
    except ImportError:
        return _features_py(pcm, sr, dt_ms)


def envelope_from_pcm(pcm, sr, dt_ms=DT_MS) -> Envelope:
    rms, zc = _features(pcm, sr, dt_ms)
    if not rms:
        return Envelope(dt_ms, [], [])
    ranked = sorted(rms)
    ref = ranked[int(0.95 * (len(ranked) - 1))]
    if ref < 1e-4:                      # silence: mouth stays shut
        return Envelope(dt_ms, [0] * len(rms), [50] * len(rms))
    floor = 0.08 * ref                  # gate out the room noise between words
    op, sp = [], []
    for r, z in zip(rms, zc):
        v = max(0.0, min(1.0, (r - floor) / (ref - floor)))
        v = v ** 0.7                    # lift quiet syllables so they still move the lips
        s = (z - ZCR_LOW_HZ) / (ZCR_HIGH_HZ - ZCR_LOW_HZ)
        s = max(0.0, min(1.0, s))
        op.append(v)
        sp.append(0.5 + (s - 0.5) * min(1.0, v * 3.0))   # no shape info when silent: stay neutral
    # 3-tap smoothing on the shape only; the body smooths the opening itself
    sm = [sp[0]] + [0.25 * sp[i - 1] + 0.5 * sp[i] + 0.25 * sp[i + 1] for i in range(1, len(sp) - 1)] + [sp[-1]]
    return Envelope(dt_ms, [int(round(v * 99)) for v in op], [int(round(v * 99)) for v in sm])


def envelope(path, dt_ms=DT_MS):
    """Envelope for a wav file, or None if it cannot be read (the body then falls back)."""
    try:
        pcm, sr = _read_wav(path)
        return envelope_from_pcm(pcm, sr, dt_ms)
    except Exception as e:
        print(f"[face] no mouth envelope: {e}")
        return None


# ---------------------------------------------------------------- streaming
class MouthStream(threading.Thread):
    """Feeds an envelope to the body, timed against the moment the audio started.

    Sample i is due on screen at
        t_play + audio_latency + (i + 0.5) * dt - face_latency
    t_play is when the player process was started. audio_latency is how long
    the speakers take to make that sound. face_latency is how long the body
    needs to turn a sample into lit pixels (frame gap + I2C flush + serial).
    A sample is the average over its 40 ms step, so it is placed at the middle of the step.
    Both are set in core/.env (FACE_AUDIO_LATENCY_MS, FACE_LATENCY_MS). The defaults
    (90 and 120) come from the host simulator, whose I2C timing is a model, so
    tune them by eye on the real robot.
    """

    def __init__(self, env, t_play, send, stop_send, audio_latency_s=None, face_latency_s=None,
                 clock=time.monotonic, sleep=time.sleep):
        super().__init__(daemon=True, name="face-mouth")
        self.env, self.t_play = env, t_play
        self.send, self.stop_send = send, stop_send
        self.audio_lat = (config.get_int("FACE_AUDIO_LATENCY_MS", 90) / 1000.0
                          if audio_latency_s is None else audio_latency_s)
        self.face_lat = (config.get_int("FACE_LATENCY_MS", 120) / 1000.0
                         if face_latency_s is None else face_latency_s)
        self.clock, self.sleep = clock, sleep
        self._cancel = threading.Event()
        self.sent_chunks = 0

    def due(self, i):
        return self.t_play + self.audio_lat + (i + 0.5) * self.env.dt_ms / 1000.0 - self.face_lat

    def cancel(self):
        self._cancel.set()

    def run(self):
        env, n, dt = self.env, len(self.env), self.env.dt_ms
        i = 0
        try:
            while i < n and not self._cancel.is_set():
                wait = self.due(i) - LOOKAHEAD_S - self.clock()
                if wait > 0:
                    self.sleep(min(wait, 0.05))
                    continue
                d_ms = int(round((self.due(i) - self.clock()) * 1000))
                if d_ms < -dt:              # we are late: drop what is already in the past
                    skip = min(n - i, (-d_ms) // dt)
                    i += skip
                    continue
                j = min(i + CHUNK, n)
                self.send(max(d_ms, 0), dt, env.open[i:j], env.spread[i:j])
                self.sent_chunks += 1
                i = j
        except Exception as e:  # the face must never take speech down with it
            print(f"[face] mouth stream stopped: {e}")
            return
        if self._cancel.is_set():
            try:
                self.stop_send()
            except Exception:
                pass


# ---------------------------------------------------------------- mood rules
class FaceDirector:
    """Decides which face to show. Core.set_face() asks it before talking to the body.

    - idle while a job is out with Grok Bot -> think with job=True (eyes sweep, dots).
      Cleared when Grok Bot answers with `elonman say`, or after FACE_JOB_TIMEOUT_S.
    - after brain_error / webhook_error / mail_error the next speech and the
      moment after it show the error face (about 2.5 s), then back to idle.
    """

    ERROR_HOLD_S = 2.5

    def __init__(self, core, timer=threading.Timer):
        self.core = core
        self._timer = timer
        self._lock = threading.Lock()
        self.job_since = None
        self.err = None                 # None | "pending" | "shown"
        self._err_timer = None
        self._job_timer = None
        self.job_timeout = float(config.get_int("FACE_JOB_TIMEOUT_S", 300))
        bus = core.bus
        bus.on("job_sent", lambda ev: self.job_start())
        for name in ("brain_error", "webhook_error", "mail_error"):
            bus.on(name, lambda ev: self.error_start())

    # -- events
    def job_start(self):
        with self._lock:
            self.job_since = time.monotonic()
            self._restart_job_timer()

    def job_done(self):
        with self._lock:
            self.job_since = None
            if self._job_timer:
                self._job_timer.cancel()
                self._job_timer = None

    def error_start(self):
        with self._lock:
            self.err = "pending"
            if self._err_timer:
                self._err_timer.cancel()
            self._err_timer = self._timer(6.0, self._error_expire)
            self._err_timer.daemon = True
            self._err_timer.start()

    # -- decisions
    def resolve(self, mood: str):
        """(mood, job) to actually send to the body for a requested mood."""
        with self._lock:
            if self.err == "pending" and mood in ("talk", "alert"):
                if mood == "talk":
                    self.err = "shown"
                return "error", False
            if self.err == "shown" and mood == "idle":
                if self._err_timer:
                    self._err_timer.cancel()
                self._err_timer = self._timer(self.ERROR_HOLD_S, self._error_expire)
                self._err_timer.daemon = True
                self._err_timer.start()
                return "error", False
            if self.err == "shown" and mood == "talk":
                return "error", False
            if mood == "idle" and self.job_since is not None and self.err is None:
                return "think", True
        return mood, False

    # -- timers
    def _error_expire(self):
        with self._lock:
            self.err = None
        self._back_to_idle(lambda st: st.get("mood") == "error")

    def _restart_job_timer(self):
        if self._job_timer:
            self._job_timer.cancel()
        self._job_timer = self._timer(self.job_timeout, self._job_expire)
        self._job_timer.daemon = True
        self._job_timer.start()

    def _job_expire(self):
        with self._lock:
            self.job_since = None
        self.core.bus.emit("face_job_timeout")
        self._back_to_idle(lambda st: bool(st.get("face_job")))

    def _back_to_idle(self, only_if):
        try:
            if only_if(self.core.state) and not self.core.speaker.speaking():
                self.core.set_face("idle")
        except Exception:
            pass
