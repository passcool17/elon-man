# face_sim: host preview of the FACE_OLED3 face

Builds the firmware's own `face_anim.h` on a PC (against the real Adafruit_GFX, with a few Arduino stubs),
runs it on a fake clock and renders what the three OLEDs would show. Nothing here touches hardware.

```
CXX="g++" ./build.sh /tmp/face_host            # any C++17 compiler; "python -m ziglang c++" also works
python render.py --out ../../../elon-man-face-preview --host /tmp/face_host   # needs numpy, pillow, ffmpeg with flite
```

`render.py` writes one GIF per state, `face-story.gif` (a whole day), `face-sheet.png`, `face-blink-sequence.png`,
`face-mouth-sync.png` and `summary.json` (frame rate, I2C busy share, mouth lag). The talking scenes run the real
`core/elonman/face_sync.py` (audio, envelope, `MouthStream`, latency compensation) on a virtual clock with 3-12 ms of serial jitter.

What is modelled, not measured: each panel send costs 26 ms (1024 bytes at 400 kHz), sends are sequential as in
`faceTick()`, and the panel gap policy is the same `FlushGate` the firmware uses. Draw time on the PC says nothing about the ESP32.
