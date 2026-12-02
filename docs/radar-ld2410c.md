# Radar: HLK-LD2410C presence (wake, greet, sleep)

Status: **written and compiled before the sensor arrived (Dec 6, 2026). The real sensor has never been tested.**

What it does:

- Pascal sits down at the desk: the face wakes, and Elon says one short French line ("Bonjour Pascal." before 18:00, "Bonsoir Pascal." after). At most once per 30 min, and only between 07:00 and 22:00 (the face still wakes outside those hours, silently).
- Nobody for 5 min: the face goes to `sleep`.
- No radar, or radar not working: nothing happens (no greeting, no sleep). The robot behaves exactly as before.

## How it fits together

```
LD2410C --UART 256000--> ESP32-S3 firmware (radar_ld2410.h)
                          debounce 1.5 s to arrive, 5 s to leave
                          one JSON line per change over USB serial
                              {"evt":"presence","present":1,"why":"arrive","dist":87,...}
                                   |
                                   v
core/hal.py (queues "evt" lines, never mistakes them for replies)
core/plugins/presence.py (greet / wake / sleep logic, cooldown, config)
```

Nothing in `policy.yaml` changed. The plugin uses only the face and speech the core already owns; it is not a new CLI command.

## Wiring

The LD2410C board is **16 x 22 mm** (HLK manual V1.00, drawing; the "7 x 35 mm" in the manual's spec table is a typo, that is the LD2410B). 5 holes, 2.54 mm pitch, **not soldered at the factory** (solder a 5-pin header, or Dupont wires directly). Order along the header, antenna side up, holes at the top: `TX, RX, OUT, GND, VCC`. Check the silkscreen before wiring.

| LD2410C | ESP32-S3 | Source |
|---|---|---|
| VCC | 5 V rail (same 5 V as the servos or the DevKit 5V pin) | HLK manual: 5 V, more than 200 mA supply (79 mA average) |
| GND | GND (common with everything) | |
| OUT | **GPIO 2** | **Already planned**: `docs/03-wiring.md` and `config.h` comment on `bot/oled-triple-face` (commit 31ba30f, "GPIO 2 for LD2410C OUT") |
| TX (sensor) | **GPIO 1** (ESP32 RX) | **PROPOSAL, needs Pascal OK** |
| RX (sensor) | **GPIO 40** (ESP32 TX) | **PROPOSAL, needs Pascal OK** |

Why those two pins: the repo only reserved OUT (GPIO 2); `hardware/print-v3/README.md` says "the choice of GPIO is up to the firmware (not fixed)". The UART needs two more. GPIO 1 sits next to GPIO 2 on the DevKit header, so TX and OUT are neighbors. Neither pin is used or avoided by the existing map: servos 4/5/6, I2C 13/14/17/18, I2S (reserved) 15/16/21, grille LEDs 41/42/47, USB 19/20, UART0 43/44, strapping 0/3/45/46, PSRAM/flash 26-37. Pin 40 is also a JTAG pin by default but nothing here uses JTAG. Pins 7-12 (old TFT) were kept free for a later GC9A01.

To move them, define `RADAR_RX_PIN`, `RADAR_TX_PIN`, `RADAR_OUT_PIN` in `config.h` (it is included first), or edit the defaults at the top of `firmware/elonman_body/radar_ld2410.h`. `RADAR_OUT_PIN -1` means OUT is not wired; the UART alone is enough, OUT is only a cross-check shown in the status.

3.3 V logic on TX/RX/OUT: wire straight to the ESP32, no level shifter. **Never put 5 V on the sensor's RX.** The print-v3 note planned 3 wires (OUT, 5 V, GND); with the UART it is **5 wires** to the header (TX, RX, OUT, GND, VCC). Check that the Dupont housing and the wire path in P01 take 5 conductors.

## Mounting (P01 radar pocket, Impression 3D)

From `hardware/print-v3/README.md` (not changed here): PCB 16 x 22 mm, antenna on the face **without components**, facing the room, behind a 3.6 mm PLA window (about half a wavelength at 24 GHz in PLA), antenna 12.4 mm behind the inner face of the front. Component side toward the inside.

- **No metal in front** of the antenna (no screws, foil, magnets, speaker frame). The speaker is under the sensor; keep at least 10 mm, as the model already does.
- Keep it away from the moving head and the servo wires. The radar sees a bit behind itself (back lobe); if it detects something that is not there, put aluminum tape **behind** the board, never in front.
- Window thickness depends on the real permittivity of the red PLA. If range through the shell is bad, try a 3.2 or 4.0 mm window before blaming the code.
- Header side: the plan puts the 5-pin header on the left edge (viewed from the inside).

## Settings

Firmware (top of `radar_ld2410.h`, override in `config.h`):

| Name | Default | Meaning |
|---|---|---|
| `RADAR_ENABLE` | 1 | 0 compiles the radar out completely |
| `RADAR_RX_PIN` / `RADAR_TX_PIN` / `RADAR_OUT_PIN` | 1 / 40 / 2 | see above |
| `RADAR_BAUD` | 256000 | factory default of the sensor |
| `RADAR_ARRIVE_MS` | 1500 | presence must hold this long to count as arrived |
| `RADAR_LEAVE_MS` | 5000 | no target for this long counts as left |
| `RADAR_MAX_CM` | 250 | targets farther than this are ignored |
| `RADAR_DEAD_MS` | 3000 | no frame this long = sensor missing (reported `ok:0`) |
| `RADAR_BEAT_MS` | 10000 | the state is re-sent so the core resyncs after a restart |

Core (`core/.env`, see `.env.example`). Add `presence` to `ELONMAN_PLUGINS` to turn the feature on:

| Name | Default | Meaning |
|---|---|---|
| `PRESENCE_ENABLE` | 1 | 0 = plugin does nothing |
| `PRESENCE_GREET_TEXT` | empty | empty = Bonjour/Bonsoir Pascal. Or your own line |
| `PRESENCE_GREET_COOLDOWN_MIN` | 30 | minutes between greetings |
| `PRESENCE_GREET_HOURS` | 07-22 | greet out loud only in these local hours |
| `PRESENCE_MIN_ABSENT_S` | 60 | away at least this long before a return is greeted |
| `PRESENCE_SLEEP_AFTER_S` | 300 | nobody for this long = sleep face |
| `PRESENCE_MAX_CM` | 250 | core-side distance filter (no reflash needed) |

Rules the core follows: it never greets on the first state it learns (a core restart while he is already sitting there stays silent); it never greets during a conversation (`listen`, `think`, `talk`); a wake word, a heard sentence or a spoken line holds off the sleep timer; the last greeting time survives a core restart (`~/.elonman/presence.json`); if the sensor goes silent (`ok:0`), the core forgets the presence state and does nothing until it is back.

## Test steps for Dec 6

Do nothing irreversible. Flashing is Pascal's call; this branch is only compiled, never flashed by a bot.

1. **Look at the board.** Calipers: 16 x 22 mm? Which edge has the 5 holes? Silkscreen order TX RX OUT GND VCC? Solder the header if there is none. Report the real size (the print-v3 pocket uses 16 x 22 from the listing).
2. **Bench wiring outside the shell**, 5 wires as in the table. Power the sensor from the DevKit 5V pin over USB for the bench.
3. **Flash this branch** (`bot/radar-ld2410c`, or the merged OLED + radar build) and open a serial monitor at 115200, newline.
4. Within 2-3 s expect, with nobody in front:
   `{"evt":"radar","ok":1,...}` then `{"evt":"presence","present":0,"why":"sync",...}`.
   Wave a hand 1 m away: about 1.5 s later `{"evt":"presence","present":1,"why":"arrive","target":"moving","dist":...}`. Stand still: `target` becomes `static`. Step out of view: `present":0,"why":"leave"` about 5 s later.
5. Send `{"cmd":"radar"}`: you get `frames` rising, `bad_frames` near 0, `out` equal to `present` (cross-checks the OUT wire). If `frames` stays 0: swap TX/RX wires first, then check GND and 5 V.
6. `{"cmd":"radar","eng":1}` turns on engineering mode: the reply then has `gate_mov` and `gate_sta` (9 gates, 0.75 m each). Use it to see what the sensor sees; `{"cmd":"radar","eng":0}` turns it off. The setting is not saved in the sensor beyond its own reset behavior.
7. **No sensor test:** unplug the sensor wires. After about 3 s expect `{"evt":"radar","ok":0}` every 10 s, and no greeting or sleep from the core.
8. **Core**: in `core/.env` set `ELONMAN_PLUGINS=...,presence` and for a quick test `PRESENCE_SLEEP_AFTER_S=30`, `PRESENCE_GREET_COOLDOWN_MIN=0`, `PRESENCE_MIN_ABSENT_S=10`. Leave for 40 s, check the face went to `sleep` (`elonman status` shows `presence` and `asleep`); come back, he should wake and greet once. Then put the real values back.
9. **Through the PLA window**, in P01: compare `dist` and energies with the sensor bare and in the shell. Check the false detections from the back lobe with the head moving and with the speaker playing.
10. Tell the Bot the real numbers: range through the shell, any false alarms, and whether the 250 cm limit and the 5 min sleep feel right.

Turn it off at any time: remove `presence` from `ELONMAN_PLUGINS`, or `RADAR_ENABLE 0` and recompile.

## Tests

- `firmware/tests/test_ld2410_parser.cpp`: frame parser (basic, engineering, ack, garbage, truncated), command builder, debounce, far target, silent sensor. Build with any C++11 compiler: `g++ -std=c++11 -Ifirmware/elonman_body firmware/tests/test_ld2410_parser.cpp -o /tmp/t && /tmp/t`.
- `core/tests/test_presence.py`: greeting, cooldown, quiet hours, sleep timer, missing radar, restart, plus a fake serial port feeding `Body` and the plugin.
- Compile only: `arduino-cli compile --fqbn esp32:esp32:esp32s3:CDCOnBoot=cdc firmware/elonman_body`.

## Not verified

The real sensor, the UART levels and wiring, whether the sensor ACKs the engineering-mode commands as the code expects (the code does not wait for the ACK), range through 3.6 mm of PLA, back-lobe false alarms, the distance thresholds, and the greeting timing in real life. The frame layout comes from the HLK serial protocol document as I know it; the test frames were built from it, not captured from a sensor.
