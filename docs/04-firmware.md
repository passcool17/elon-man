# 4. Firmware (ESP32-S3)

The body is dumb on purpose. It moves servos, draws a face and answers over USB. All the thinking happens on the Mac and in Grok Bot.

Code: [../firmware/elonman_body/](../firmware/elonman_body/)

## Flash it

1. Install Arduino IDE 2.x.
2. Boards Manager: install **esp32 by Espressif** (3.x).
3. Library Manager: install **ESP32Servo**, **ArduinoJson** (7.x) and **GFX Library for Arduino** (1.6.x).
4. Open `elonman_body.ino`. Board: your ESP32-S3 module. Set **USB CDC On Boot: Enabled**, **Flash Size: 16MB**, **PSRAM: OPI PSRAM** (N16R8; the 1.5 face needs PSRAM).
5. Edit `config.h` if your pins differ. Upload.

The face shows "z" (sleep) and the head centers.

Or with arduino-cli:

```bash
arduino-cli core install esp32:esp32
arduino-cli lib install ESP32Servo ArduinoJson "GFX Library for Arduino"
arduino-cli compile --fqbn esp32:esp32:esp32s3:CDCOnBoot=cdc,FlashSize=16M,PSRAM=opi firmware/elonman_body
arduino-cli upload  --fqbn esp32:esp32:esp32s3:CDCOnBoot=cdc,FlashSize=16M,PSRAM=opi -p /dev/ttyACM0 firmware/elonman_body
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

Every line gets one reply, `{"ok":true,...}` or `{"ok":false,"err":"..."}`.

## Protocol

| Command | Fields | What it does |
|---|---|---|
| `ping` | | Returns firmware version, current angles and mood |
| `look` | `pan`, `nod`, `tilt` (degrees), `ms` | Eased move over `ms`. Angles are clamped to `config.h` limits |
| `face` | `mood`: sleep, idle, listen, think, talk, happy, alert, error; `job`: 1 (think only) | Sets the face. Blinks, saccades, idle look-around; think+job sweeps the eyes; error shows X eyes, then worried eyes |
| `mouth` | `d`, `dt`, `o`[], `w`[], `q`, `stop` | Mouth envelope from the PC (0.2.0 protocol): sample i shows d + i*dt ms after arrival; o = open 0..99, w = spread 0..99; q=1 = no reply |
| `bl` | `inv`: 0/1 (optional) | Reads or flips the mouth backlight polarity at runtime, RAM only (BLK polarity unverified). Replies `inv` and `bl` % |
| `trim` | `pan`, `left`, `right` | Center offsets until reboot |

Moves use smoothstep easing, so the head starts and stops softly instead of snapping.

## Big face board (2.1 inch, 480x480)

These boards use an RGB panel driver, not SPI. In `face.h`, replace the two lines that create `faceBus` and `gfx` with the bus and panel setup from the vendor's Arduino_GFX example for your exact board. The drawing code scales to `gfx->width()` and works unchanged.

## Want it different?

Ask a Bot to change it with you:

> "Here is my ESP32-S3 sketch [attach the folder]. Add an 8th face called 'wink' that closes only the left eye for 300 ms. Show me the diff, don't flash anything."

Next: [5. The core on your Mac](05-core.md)

## Elon Man 1.5 face (FW 0.3.1-face15)

Two GC9A01 1.28in round 240x240 eyes (Teyleten, 7-pin, no BLK) and one ST7789 1.47in 172x320 mouth (MakerCircuit, 8-pin, landscape) on **one SPI bus**: SCK 12, MOSI 11, DC 9 (shared), RST 17 (shared, pulsed once before the three inits), CS eye L 10, CS eye R 13, CS mouth 14, mouth BLK 18 (LEDC 20 kHz). These are the pins from the round-head plan in [hardware/NECK-CONNECTOR.md](../hardware/NECK-CONNECTOR.md). SPI runs at 10 MHz by default (moving neck); a 20 MHz build is in `firmware/builds/0.3.1-face15/`. Pixels go out in 24-row chunks and the head servos are stepped between chunks.

- Engine: `face_anim.h` (the 0.2.0 expressions, blinks, saccades, mouth envelope and error mood), scaled to the LCDs in `face_draw.h`. Panels and SPI are in `face.h`.
- Each panel has a full-frame canvas plus a copy of the last frame in PSRAM (about 680 KB in total). Only changed rows are sent.
- Standby (`sleep`): the mouth backlight goes to `STANDBY_BACKLIGHT_PCT` (85). The eyes have no BLK pin, so their colours are scaled by the same ratio.
- `ping` adds `face`: ok, fps, eye/mouth pushes per second, push time in us, rows sent, draw time, mouth source, backlight %, `bl_inv`, `spi_hz`, free PSRAM, and `err` (reason per panel) when a panel failed to start.
- Wiring and French flash steps: `hardware/face15/README-FR.md`. Host preview: `tools/face15_sim/`.
