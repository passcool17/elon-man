#!/usr/bin/env python3
"""Render the FACE_OLED3 preview: GIFs per state, a contact sheet, a mouth-sync chart.

It drives the host simulator (face_host, built by build.sh from the firmware's own
face_anim.h) and, for the talking scenes, the real core/elonman/face_sync.py:
audio -> envelope -> MouthStream (with latency compensation and serial jitter) ->
simulator. So the preview exercises the same code as the robot except the I2C
timing, which is modelled (26 ms per panel flush).

Usage: python render.py [--out DIR] [--host /tmp/face_host] [--wav speech.wav]
"""
import argparse
import json
import random
import struct
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "core"))
from elonman import face_sync  # noqa: E402

OLED_W, OLED_H = 128, 64
SCALE = 2
MM = 11.78                         # px per mm at SCALE 2 (AA 21.74 mm = 256 px)
EYE_C = [(-14.3, 8.5), (14.3, 8.5)]
MOUTH_C = (0.0, -12.0)
BG = (18, 18, 22)
PLATE = (34, 34, 40)
PIX = (205, 232, 255)
FPS_GIF = 25


# ------------------------------------------------------------------ host runner
def run_host(host, cmds, end_ms):
    script = "\n".join(cmds + [f"X {end_ms}"]) + "\n"
    p = subprocess.run([host], input=script.encode(), capture_output=True, check=True)
    stats = json.loads(p.stderr.decode().strip().splitlines()[-1])
    ev, buf, i = [], p.stdout, 0
    while i < len(buf):
        t, mask = struct.unpack_from("<IB", buf, i)
        i += 5
        panels = {}
        for k in range(3):
            if mask & (1 << k):
                panels[k] = np.unpackbits(np.frombuffer(buf[i:i + 1024], dtype=np.uint8)).reshape(OLED_H, OLED_W)
                i += 1024
        ev.append((t, panels))
    return ev, stats


def screens_at(ev, times):
    """Yield the three panel images visible at each time (what was last flushed)."""
    cur = [np.zeros((OLED_H, OLED_W), np.uint8) for _ in range(3)]
    j = 0
    for t in times:
        while j < len(ev) and ev[j][0] <= t:
            for k, img in ev[j][1].items():
                cur[k] = img
            j += 1
        yield [c.copy() for c in cur]


# ------------------------------------------------------------------ drawing
def compose(panels, label=None, sub=None):
    W = int(2 * 14.3 * MM + OLED_W * SCALE + 80)
    H = int((8.5 + 12.0) * MM + OLED_H * SCALE + 90)
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((8, 8, W - 9, H - 9), 28, fill=PLATE)
    cx = W / 2
    top = 40
    centers = [(cx + EYE_C[0][0] * MM, top + OLED_H * SCALE / 2), (cx + EYE_C[1][0] * MM, top + OLED_H * SCALE / 2),
               (cx + MOUTH_C[0] * MM, top + OLED_H * SCALE / 2 + (EYE_C[0][1] - MOUTH_C[1]) * MM)]
    for k in range(3):
        a = Image.fromarray((panels[k] * 255).astype(np.uint8)).resize((OLED_W * SCALE, OLED_H * SCALE), Image.NEAREST)
        colored = Image.new("RGB", a.size, (0, 0, 0))
        colored.paste(Image.new("RGB", a.size, PIX), mask=a)
        x0, y0 = int(centers[k][0] - OLED_W * SCALE / 2), int(centers[k][1] - OLED_H * SCALE / 2)
        d.rectangle((x0 - 3, y0 - 3, x0 + OLED_W * SCALE + 2, y0 + OLED_H * SCALE + 2), outline=(70, 70, 80))
        img.paste(colored, (x0, y0))
    f = font(18)
    if label:
        d.text((24, 14), label, fill=(235, 235, 240), font=f)
    if sub:
        d.text((W - 24, 14), sub, fill=(150, 150, 160), font=font(14), anchor="ra")
    return img


_fonts = {}


def font(size):
    if size not in _fonts:
        for name in ("DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
            try:
                _fonts[size] = ImageFont.truetype(name, size)
                break
            except OSError:
                continue
        else:
            _fonts[size] = ImageFont.load_default()
    return _fonts[size]


def save_gif(ev, path, end_ms, label_fn, start_ms=0):
    times = list(range(start_ms, end_ms, 1000 // FPS_GIF))
    frames = [compose(p, *label_fn(t)) for t, p in zip(times, screens_at(ev, times))]
    frames[0].save(path, save_all=True, append_images=frames[1:], duration=1000 // FPS_GIF, loop=0, optimize=True)
    return len(frames)


# ------------------------------------------------------------------ scenes
class VClock:
    """Virtual clock so MouthStream can run without waiting in real time."""

    def __init__(self, t0):
        self.t = t0

    def now(self):
        return self.t

    def sleep(self, s):
        self.t += s


def talk_cmds(env, t_start_ms, audio_lat=0.09, face_lat=0.12, jitter=True, seed=3):
    """Run face_sync.MouthStream on a virtual clock and return simulator commands."""
    rnd = random.Random(seed)
    clk = VClock(t_start_ms / 1000.0)
    out = []

    def send(d_ms, dt, o, w):
        arrive = int(round(clk.now() * 1000)) + (rnd.randint(3, 12) if jitter else 0)
        # the chunk takes a few ms on the wire; the body counts d from arrival
        d = max(0, d_ms - (arrive - int(round(clk.now() * 1000))) * 0)
        out.append(f"E {arrive} {d} {dt} {','.join(map(str, o))} {','.join(map(str, w))}")

    s = face_sync.MouthStream(env, t_play=t_start_ms / 1000.0, send=send, stop_send=lambda: None,
                              audio_latency_s=audio_lat, face_latency_s=face_lat, clock=clk.now, sleep=clk.sleep)
    s.run()
    return out


def scenes(env):
    S = {}
    S["sleep"] = dict(cmds=["M 0 sleep"], end=5000, label=lambda t: ("sleep", f"{t/1000:.1f}s"), note="eyes closed, breathing, z z z")
    S["idle"] = dict(cmds=["M 0 sleep", "M 500 idle"], end=9000,
                     label=lambda t: ("sleep → idle" if t < 500 else "idle", f"{t/1000:.1f}s"), note="wake-up, blinks, saccades, micro-smile")
    S["listen"] = dict(cmds=["M 0 idle", "M 1500 listen"], end=7000,
                       label=lambda t: ("idle" if t < 1500 else "listen (wake word)", f"{t/1000:.1f}s"), note="eyes pop wider, still gaze, small mouth")
    S["think"] = dict(cmds=["M 0 listen", "M 1000 think"], end=7000,
                      label=lambda t: ("listen" if t < 1000 else "think (waiting for the model)", f"{t/1000:.1f}s"), note="eyes up-left and drifting, dots")
    S["think-job"] = dict(cmds=["M 0 think", "M 800 think job"], end=9000,
                          label=lambda t: ("think" if t < 800 else "think (job out: Je cherche, une petite minute)", f"{t/1000:.1f}s"),
                          note="eyes sweep side to side, 5 travelling dots")
    S["happy"] = dict(cmds=["M 0 idle", "M 1200 happy", "M 4200 idle"], end=7000,
                      label=lambda t: ("idle" if t < 1200 or t >= 4200 else "happy", f"{t/1000:.1f}s"), note="eyes close through a blink, then ^ ^")
    S["alert"] = dict(cmds=["M 0 idle", "M 1200 alert", "M 3600 idle"], end=6000,
                      label=lambda t: ("idle" if t < 1200 or t >= 3600 else "alert", f"{t/1000:.1f}s"), note="inverted windows, snap")
    S["error"] = dict(cmds=["M 0 idle", "M 1200 error", "M 5200 idle"], end=8000,
                      label=lambda t: ("idle" if t < 1200 or t >= 5200 else "error", f"{t/1000:.1f}s"), note="X eyes 0.9 s, then worried eyes and a frown")
    # talk with real envelope
    t0 = 1500
    ecmds = talk_cmds(env, t0)
    end = t0 + int(env.seconds * 1000) + 1800
    S["talk-envelope"] = dict(cmds=["M 0 idle", f"M {t0} talk"] + ecmds + [f"M {t0 + int(env.seconds*1000)+100} idle"],
                              end=end, label=lambda t: ("idle" if t < t0 else "talk (mouth from audio)", f"{t/1000:.1f}s"),
                              note="envelope from a real synthesized sentence")
    S["talk-fallback"] = dict(cmds=["M 0 idle", f"M {t0} talk", f"M {t0 + 4000} idle"], end=t0 + 5800,
                              label=lambda t: ("idle" if t < t0 or t >= t0 + 4000 else "talk (no audio: fallback)", f"{t/1000:.1f}s"),
                              note="procedural syllables")
    S["talk-error"] = dict(cmds=["M 0 idle", f"M {t0} error"] + ecmds + [f"M {t0 + int(env.seconds*1000)+100} error", f"M {t0 + int(env.seconds*1000)+2600} idle"],
                           end=t0 + int(env.seconds * 1000) + 4200, label=lambda t: ("error (speaking the apology)" if t >= t0 else "idle", f"{t/1000:.1f}s"),
                           note="error face, mouth still follows the voice")
    # the whole story
    story, marks = [], []
    t = 0

    def at(dt, cmd, name):
        nonlocal t
        t += dt
        story.append(f"M {t} {cmd}")
        marks.append((t, name))

    at(0, "sleep", "sleep")
    at(2500, "idle", "idle")
    at(3500, "listen", "listen (Hey Jarvis)")
    at(2200, "think", "think")
    at(2200, "talk", "talk (job ack)")
    ack_t = t
    ack_env = env
    ecmds2 = talk_cmds(ack_env, ack_t, seed=7)
    story += ecmds2
    t += int(ack_env.seconds * 1000) + 100
    at(0, "think job", "think (job out)")
    at(5000, "talk", "talk (Grok Bot answers)")
    ecmds3 = talk_cmds(ack_env, t, seed=9)
    story += ecmds3
    t += int(ack_env.seconds * 1000) + 100
    at(0, "idle", "idle")
    at(2500, "error", "error")
    at(3500, "idle", "idle")
    at(2500, "sleep", "sleep")
    send_end = t + 3000

    def story_label(tt):
        cur = marks[0][1]
        for mt, mn in marks:
            if mt <= tt:
                cur = mn
        return (cur, f"{tt/1000:.1f}s")

    S["story"] = dict(cmds=story, end=send_end, label=story_label, note="full day in one loop")
    return S


# ------------------------------------------------------------------ sheets
def key_frames(host, out_dir):
    """Contact sheet: steady frames per state, a blink sequence, mouth shapes."""
    cells = []

    def steady(name, cmds, t, end=None, eyes_open=True):
        ev, _ = run_host(host, cmds, (end or t) + 700)
        cand = list(screens_at(ev, list(range(t, t + 600, 40))))
        # avoid catching a blink: take the candidate frame with the most lit eye pixels
        p = max(cand, key=lambda s: s[0].sum()) if eyes_open else cand[0]
        cells.append((name, compose(p)))

    steady("sleep", ["M 0 sleep"], 2300, eyes_open=False)
    steady("idle", ["M 0 sleep", "M 100 idle"], 2000)
    steady("listen", ["M 0 idle", "M 100 listen"], 1500)
    steady("think", ["M 0 think"], 1900)
    steady("think · job out", ["M 0 think job"], 1500)
    steady("talk · open", ["M 0 idle", "M 100 talk", "E 300 0 40 60,80,95,90,70 40,50,60,50,40"], 700)
    steady("happy", ["M 0 idle", "M 100 happy"], 1500, eyes_open=False)
    steady("alert", ["M 0 idle", "M 100 alert"], 1200)
    steady("error · X eyes", ["M 0 idle", "M 100 error"], 400, eyes_open=False)
    steady("error · worried", ["M 0 idle", "M 100 error"], 2500)
    # mouth shapes
    shapes = [("closed", 0, 50), ("oo", 70, 0), ("ah", 99, 40), ("ee", 45, 99), ("ss", 20, 99), ("mm", 5, 20)]
    for name, o, w in shapes:
        steady(f"mouth {name}", ["M 0 idle", "M 100 talk", f"E 200 0 40 {','.join([str(o)]*30)} {','.join([str(w)]*30)}"], 600)
    return cells


def sheet(cells, path, cols=4, thumb=0.5):
    tw, th = int(cells[0][1].width * thumb), int(cells[0][1].height * thumb)
    rows = (len(cells) + cols - 1) // cols
    pad, lab = 10, 26
    img = Image.new("RGB", (cols * (tw + pad) + pad, rows * (th + lab + pad) + pad + 40), (12, 12, 16))
    d = ImageDraw.Draw(img)
    d.text((pad, 10), "Elon Man FACE_OLED3 preview: host build of face_anim.h, 3 OLED panels in print-v2 geometry", fill=(230, 230, 235), font=font(18))
    for i, (name, c) in enumerate(cells):
        x, y = pad + (i % cols) * (tw + pad), 40 + pad + (i // cols) * (th + lab + pad)
        d.text((x + 4, y), name, fill=(190, 200, 215), font=font(16))
        img.paste(c.resize((tw, th), Image.LANCZOS), (x, y + lab))
    img.save(path)


def blink_strip(host, path):
    ev, _ = run_host(host, ["M 0 idle"], 9000)
    # find a blink: sample every 20 ms and look for the eye area shrinking
    times = list(range(1200, 9000, 20))
    scr = list(screens_at(ev, times))
    area = [int(s[0].sum()) for s in scr]
    base = max(area)
    start = next(i for i, a in enumerate(area) if a < base * 0.8)
    pick = [start - 1, start, start + 2, start + 4, start + 6, start + 8, start + 10, start + 13]
    imgs = [compose(scr[i], f"{times[i]-times[start-1]} ms") for i in pick]
    w, h = imgs[0].size
    th = int(h * 0.42)
    tw = int(w * 0.42)
    img = Image.new("RGB", (4 * tw, 2 * th), (12, 12, 16))
    for k, im in enumerate(imgs):
        img.paste(im.resize((tw, th), Image.LANCZOS), ((k % 4) * tw, (k // 4) * th))
    img.save(path)


def sync_chart(host, env, wav_path, path, t0=1500):
    """Audio level vs the mouth opening that was really lit, to check the plumbing and the lag."""
    cmds = ["M 0 idle", f"M {t0} talk"] + talk_cmds(env, t0, jitter=True)
    end = t0 + int(env.seconds * 1000) + 800
    ev, stats = run_host(host, cmds, end)
    times = list(range(t0, end, 10))
    mouth_open = []
    for s in screens_at(ev, times):
        m = s[2]
        cols = m[:, 64]
        mouth_open.append(int(cols.sum()))      # lit pixels in the centre column = opening height
    mo = np.array(mouth_open, float)
    # audio time axis: sample i at t0 + audio_lat + i*dt (that is when it is *heard*)
    aud_lat = 0.09
    heard_t = np.array([t0 + aud_lat * 1000 + i * env.dt_ms for i in range(len(env))])
    op = np.array(env.open, float) / 99.0
    # estimate the lag between heard envelope and displayed mouth by cross-correlation on a 10 ms grid
    grid = np.array(times, float)
    heard_i = np.interp(grid, heard_t, op, left=0, right=0)
    mo_n = (mo - mo.min()) / max(1e-6, (mo.max() - mo.min()))
    best, best_lag = -2, 0
    for lag in range(-150, 151, 10):  # positive: mouth lags audio
        a = heard_i[max(0, -lag // 10): len(grid) - max(0, lag // 10)]
        b = mo_n[max(0, lag // 10): len(grid) - max(0, -lag // 10)]
        n = min(len(a), len(b))
        if n < 10:
            continue
        c = np.corrcoef(a[:n], b[:n])[0, 1]
        if c > best:
            best, best_lag = c, lag
    # chart
    W, H = 1400, 520
    img = Image.new("RGB", (W, H), (14, 14, 18))
    d = ImageDraw.Draw(img)
    x0, x1, y0, y1 = 70, W - 30, 50, H - 60
    span = end - t0
    px = lambda t: x0 + (t - t0) / span * (x1 - x0)
    # waveform
    with wave.open(str(wav_path)) as w:
        sr = w.getframerate()
        pcm = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(float) / 32768
    mid = (y0 + y1) / 2 - 90
    for i in range(0, len(pcm) - 441, 441):
        seg = pcm[i:i + 441]
        t = t0 + aud_lat * 1000 + i / sr * 1000
        a = np.abs(seg).max() * 120
        d.line((px(t), mid - a, px(t), mid + a), fill=(90, 120, 170))
    d.text((x0, y0 - 28), "audio (blue) as heard · envelope sent (orange) · mouth opening actually lit (white)", fill=(220, 220, 230), font=font(18))
    # envelope
    pts = [(px(heard_t[i]), y1 - 20 - op[i] * 150) for i in range(len(op))]
    d.line(pts, fill=(255, 160, 60), width=2)
    pts = [(px(t), y1 - 20 - v * 150) for t, v in zip(times, mo_n)]
    d.line(pts, fill=(245, 245, 245), width=2)
    for k in range(0, span + 1, 500):
        d.line((px(t0 + k), y1 - 14, px(t0 + k), y1 - 8), fill=(120, 120, 130))
        d.text((px(t0 + k), y1 - 4), f"{k/1000:.1f}s", fill=(140, 140, 150), font=font(12), anchor="ma")
    d.text((x0, y1 + 28), f"lag of the lit mouth behind the heard audio, best cross-correlation: {best_lag} ms (r={best:.2f}); "
           f"settings audio {int(aud_lat*1000)} ms, face 120 ms, serial jitter 3-12 ms", fill=(200, 200, 210), font=font(15))
    img.save(path)
    return dict(lag_ms=best_lag, corr=round(float(best), 3), stats=stats)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="/workspace/robot/elon-man-face-preview")
    ap.add_argument("--host", default="/tmp/face_host")
    ap.add_argument("--wav", default=None)
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    wav = a.wav
    if not wav:
        wav = str(out / "speech-sample.wav")
        subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
                        "flite=text='Hello, I am looking into that for you. One little minute please.':voice=slt",
                        "-ar", "22050", "-ac", "1", "-y", wav], check=True)
    env = face_sync.envelope(wav)
    summary = {"wav": wav, "envelope_samples": len(env), "envelope_seconds": round(env.seconds, 2), "scenes": {}}
    for name, sc in scenes(env).items():
        ev, stats = run_host(a.host, sc["cmds"], sc["end"])
        n = save_gif(ev, out / f"face-{name}.gif", sc["end"], sc["label"])
        summary["scenes"][name] = {"gif_frames": n, "note": sc["note"], **stats}
        print(name, n, "frames", stats["fps"], "fps", stats["i2c_busy_pct"], "% i2c")
    sheet(key_frames(a.host, out), out / "face-sheet.png")
    blink_strip(a.host, out / "face-blink-sequence.png")
    summary["sync"] = sync_chart(a.host, env, wav, out / "face-mouth-sync.png")
    (out / "summary.json").write_text(json.dumps(summary, indent=2))
    print("sync", summary["sync"])


if __name__ == "__main__":
    main()
