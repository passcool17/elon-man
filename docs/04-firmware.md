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

Every line gets one reply, `{"ok":true,...}` or `{"ok":false,"err":"..."}`.

## Protocol

| Command | Fields | What it does |
|---|---|---|
| `ping` | | Returns firmware version, current angles and mood |
| `look` | `pan`, `nod`, `tilt` (degrees), `ms` | Eased move over `ms`. Angles are clamped to `config.h` limits |
| `face` | `mood`: sleep, idle, listen, think, talk, happy, alert | Draws the face. idle/listen/talk blink, talk and think animate |
| `trim` | `pan`, `left`, `right` | Center offsets until reboot |

Moves use smoothstep easing, so the head starts and stops softly instead of snapping.

## Big face board (2.1 inch, 480x480)

These boards use an RGB panel driver, not SPI. In `face.h`, replace the two lines that create `faceBus` and `gfx` with the bus and panel setup from the vendor's Arduino_GFX example for your exact board. The drawing code scales to `gfx->width()` and works unchanged.

## Want it different?

Ask a Bot to change it with you:

> "Here is my ESP32-S3 sketch [attach the folder]. Add an 8th face called 'wink' that closes only the left eye for 300 ms. Show me the diff, don't flash anything."

Next: [5. The core on your Mac](05-core.md)

## Protection anti-brûlure des OLED, v0.1.7-oled-burnin (branche `oled-burnin-v1`, non fusionnée)

Demande de Pascal, 15 déc. 2026, 6 h 32 (heure de Toronto) : « noir apres 1h et bouger apres 5 min. et baisser la luminosité apres 15min ».
Seulement pour le visage `FACE_OLED3` (3 OLED). Le minuteur part au dernier passage en `sleep` ou `idle`.

- Après 5 min : les yeux et la bouche se décalent de 1 pixel, toutes les 45 s : (1,0) → (1,1) → (0,1) → (0,0) → …
- Après 15 min : contraste baissé sur les 3 OLED (`SETCONTRAST` 0x10 au lieu de 0xCF).
- Après 60 min : les 3 OLED s'éteignent (`DISPLAYOFF`).
- Toute commande série (`ping`, `look`, `face`, `trim`, même inconnue) ou tout changement d'humeur rallume tout de suite, remet le contraste normal et le décalage à 0.
- Réglages dans `config.h` : `OLED_SHIFT_AFTER_MS`, `OLED_SHIFT_PERIOD_MS`, `OLED_DIM_AFTER_MS`, `OLED_OFF_AFTER_MS`, `OLED_DIM_CONTRAST`, `OLED_NORMAL_CONTRAST`.

### Flash (Pascal flashe lui-même, sur le mini PC)

L'ESP32-S3 d'Elon Man apparaît en `/dev/ttyACM0` sur le mini PC. La mini TV, elle, est en `/dev/ttyUSB0` : ne pas la flasher par erreur.
Le croquis est dans le worktree `/workspace/robot/wt-oled-burnin/` (branche `oled-burnin-v1`).

Ces étapes compilent puis envoient avec `arduino-cli upload`, qui n'efface pas toute la puce : la zone NVS (0x9000) n'est pas touchée.
Ce firmware ne garde d'ailleurs rien en NVS (les `trim` sont perdus au redémarrage). Ne pas utiliser `erase_flash` ni `erase-flash`.
Si le service du robot (cœur Elon Man) tient le port série, l'arrêter avant l'upload, puis le relancer après.

Une commande par bloc :

```bash
cd /workspace/robot/wt-oled-burnin
```

```bash
arduino-cli board list
```

```bash
arduino-cli compile --fqbn esp32:esp32:esp32s3:CDCOnBoot=cdc --output-dir /workspace/oled-burnin-build/pascal firmware/elonman_body
```

```bash
sha256sum /workspace/oled-burnin-build/pascal/elonman_body.ino.bin
```

```bash
arduino-cli upload --fqbn esp32:esp32:esp32s3:CDCOnBoot=cdc -p /dev/ttyACM0 --input-dir /workspace/oled-burnin-build/pascal firmware/elonman_body
```

Vérification : envoyer `{"cmd":"ping"}` (115200, fin de ligne Newline). La réponse doit contenir `"fw":"0.1.7-oled-burnin"`.
