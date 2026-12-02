# 4. Firmware (ESP32-S3)

The body is dumb on purpose. It moves servos, draws a face and answers over USB. All the thinking happens on the Mac and in Grok Bot.

Code: [../firmware/elonman_body/](../firmware/elonman_body/)

## Flash it

1. Install Arduino IDE 2.x.
2. Boards Manager: install **esp32 by Espressif** (3.x).
3. Library Manager: install **ESP32Servo**, **ArduinoJson** (7.x) and **GFX Library for Arduino**.
4. Open `elonman_body.ino`. Board: your ESP32-S3 module. Set **USB CDC On Boot: Enabled**.
5. Edit `config.h` if your pins differ. Upload.

The face shows "z" (sleep) and the head centers.

Or with arduino-cli:

```bash
arduino-cli core install esp32:esp32
arduino-cli lib install ESP32Servo ArduinoJson "GFX Library for Arduino"
arduino-cli compile --fqbn esp32:esp32:esp32s3:CDCOnBoot=cdc firmware/elonman_body
arduino-cli upload  --fqbn esp32:esp32:esp32s3:CDCOnBoot=cdc -p /dev/cu.usbmodem1101 firmware/elonman_body
```

## Test it by hand

Open Serial Monitor at 115200, line ending "Newline", and send:

```
{"cmd":"ping"}
{"cmd":"face","mood":"happy"}
{"cmd":"look","pan":30,"nod":-5,"tilt":0,"ms":600}
{"cmd":"look","pan":0,"nod":0,"tilt":15,"ms":400}
{"cmd":"face","mood":"talk"}
{"cmd":"trim","pan":2,"left":-3,"right":0}
```

Every line gets one reply, `{"ok":true,...}` or `{"ok":false,"err":"..."}`, except `mouth` lines with `"q":1`.

Mouth test by hand (a short "ah" then closing; each sample is 40 ms):

```
{"cmd":"face","mood":"talk"}
{"cmd":"mouth","d":100,"dt":40,"o":[20,60,90,99,99,80,50,20,0],"w":[50,50,45,40,40,45,50,50,50]}
```

`ping` also returns a `face` object on the three-OLED face: `fps`, `eye_flush_s`, `mouth_flush_s`, `eye_us`/`mouth_us` (I2C time per panel), `draw_us`, and `mouth_src` (0 none, 1 envelope from the PC, 2 made-up syllables).

## Protocol

| Command | Fields | What it does |
|---|---|---|
| `ping` | | Returns firmware version, current angles and mood |
| `look` | `pan`, `nod`, `tilt` (degrees), `ms` | Eased move over `ms`. Angles are clamped to `config.h` limits |
| `face` | `mood`: sleep, idle, listen, think, talk, happy, alert, error. Optional `job`:1 (think only) | Sets the expression. Eyes blink and glance around by themselves, and changes ease in. With `job`:1 the eyes sweep side to side and five dots travel (a long wait for Grok Bot) |
| `mouth` | `d` (ms until sample 0), `dt` (ms per sample), `o` (openness 0..99 list), `w` (spread 0..99 list), `q`:1 or `stop`:1 | Mouth envelope from the PC, see below. With `q`:1 the body sends no reply |
| `trim` | `pan`, `left`, `right` | Center offsets until reboot |

Moves use smoothstep easing, so the head starts and stops softly instead of snapping.

## The three-OLED face (FACE_OLED3)

`face_anim.h` holds the whole face and has no hardware code, so `tools/face_sim/` builds the same file on a PC and renders GIFs (see its README). `face.h` only sends the pictures over I2C, and only for a panel whose picture changed, with a minimum gap per panel (`FACE_EYE_GAP_MS` 66, mouth 33 while speaking).

| State | Eyes | Mouth |
|---|---|---|
| sleep | closed line, slow breathing | thin line, z z z |
| idle | open, glance around every 1-3 s, blink every 2-5 s, sometimes a double blink | slight smile, now and then a bigger one |
| listen | wider, bigger pupils, a quick "pop" when the wake word fires, almost still | short flat line |
| think | narrowed, up and left, drifting | three dots |
| think + `job` | sweeping left and right | five dots |
| talk | like idle, a little wider on loud syllables | follows the voice |
| happy | `^ ^` after a blink | smile |
| alert | inverted window, small pupils | wide block |
| error | X eyes for 0.9 s, then worried eyes | frown, still follows the voice when speaking |

The mouth follows the real audio. The core turns Piper's wav file into an openness and a width every 40 ms (`core/elonman/face_sync.py`) and sends it a little ahead of time, each line saying "sample 0 shows in D ms". The body places the samples on its own clock, so serial jitter does not matter. Without an envelope (macOS `say`, or the stream stops for 500 ms) the talk mood falls back to made-up syllables. Width comes from the zero-crossing rate, so "s" and "ee" look wide and "oo" looks round. This is a rough stand-in for visemes, not phoneme-accurate lip sync.

## Big face board (2.1 inch, 480x480)

These boards use an RGB panel driver, not SPI. In `face.h`, replace the two lines that create `faceBus` and `gfx` with the bus and panel setup from the vendor's Arduino_GFX example for your exact board. The drawing code scales to `gfx->width()` and works unchanged.

## Want it different?

Ask a Bot to change it with you:

> "Here is my ESP32-S3 sketch [attach the folder]. Add an 8th face called 'wink' that closes only the left eye for 300 ms. Show me the diff, don't flash anything."

Next: [5. The core on your Mac](05-core.md)
