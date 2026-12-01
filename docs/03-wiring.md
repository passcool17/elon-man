# 3. Wiring

```
                 5V 4A SUPPLY
                 +5V      GND
                  │        │
          ┌───────┼────────┼──────────────┐
          │   [1000uF]     │              │
          │       │        │              │
   MG996R (pan)  red ─ +5V   brown ─ GND   orange ─ GPIO 4
   MG90S (left)  red ─ +5V   brown ─ GND   orange ─ GPIO 5
   MG90S (right) red ─ +5V   brown ─ GND   orange ─ GPIO 6
                           │
                 ESP32-S3 GND ──┘   (common ground, or nothing moves right)

   GC9A01 display      ESP32-S3
   VCC  ─────────────  3.3V
   GND  ─────────────  GND
   SCL/SCK ──────────  GPIO 12
   SDA/MOSI ─────────  GPIO 11
   CS   ─────────────  GPIO 10
   DC   ─────────────  GPIO 9
   RST  ─────────────  GPIO 8
   BL   ─────────────  GPIO 7  (or 3.3V)

   OLED 0.96in (default FACE_OLED3, 3 panels)
   All VCC ──────────  3.3V     All GND ──────────  GND
   Left eye  0x3C  ─┐
   Right eye 0x3D  ─┴─ I2C0  SDA GPIO 13, SCL GPIO 14
                    (move 0x78→0x7A jumper on the RIGHT eye only)
   Mouth     0x3C  ─── I2C1  SDA GPIO 17, SCL GPIO 18
                    (no jumper; mouth is alone on this bus)

   2x 5 mm RGB (belly grille, in parallel per colour)
   Common  ──────────  GND  (if common cathode — DEFAULT, see warning below)
                  or   3.3V (if common anode; set LED_COMMON_ANODE 1)
   Red  legs ── 220 Ω each ── GPIO 41
   Green legs ── 220 Ω each ── GPIO 42   (100 Ω only if measured Vf ≥ 2.8 V)
   Blue  legs ── 220 Ω each ── GPIO 47   (same as green)

   Reserved for later (not wired in this firmware yet):
   MAX98357A I2S  BCLK GPIO 15, LRC GPIO 16, DIN GPIO 21, +5V, GND
   LD2410C        OUT  GPIO 2, +5V, GND

   ESP32-S3 USB-C ──┐
   USB webcam ──────┼── powered USB hub ── one cable ── Mac
   USB speakerphone ┘
```

Pins are set in [../firmware/elonman_body/config.h](../firmware/elonman_body/config.h). Change them there if your board is different.
The default face is three monochrome OLEDs, not the GC9A01. Full address table, jumper, 3.3 V, print-v2 rotation (eyes 0, mouth 2), Kapton and mouth-connector notes: [../hardware/FACE-OLED-cablage.md](../hardware/FACE-OLED-cablage.md). The GC9A01 pins (7–12) stay free.

## Belly-grille RGB LEDs (2× 5 mm, ELEGOO EL-KIT-032)

Both LEDs share three PWM pins (GPIO 41 red, 42 green, 47 blue). Each colour leg has its own resistor; the two reds (then greens, then blues) are paralleled at the GPIO side. They always show the same teal talk glow, so six GPIOs would only burn pins needed later for the MAX98357A and the LD2410C.

**⚠ Common cathode vs common anode — check before soldering.** We could not inspect Pascal’s LEDs. The ELEGOO wiki lesson 2.2 for their ESP32 starter kits (https://wiki.elegoo.com/en/oshw-getting-started-&-kits/rgb) describes the kit RGB LED as **common cathode**: longest lead (also second from the flat side) to GND, colour leads to GPIOs through resistors. Some batches differ. Bench test with 3.3 V and one kit resistor:

1. Longest lead to GND, one colour lead to 3.3 V via 220 Ω. Lights = common cathode. Leave `LED_COMMON_ANODE` at `0`.
2. If it stays dark, put the longest lead on 3.3 V and the colour lead to GND via 220 Ω. Lights = common anode. Set `#define LED_COMMON_ANODE 1` in `config.h` (PWM is inverted). Do **not** tie the common lead to 5 V: ESP32-S3 pins are not 5 V tolerant.

**Resistors at 3.3 V, from the kit** (Amazon listing for EL-KIT-032: 10 / 100 / 220 / 330 / 1 k / 2 k / 5.1 k / 10 k / 100 k / 1 MΩ). Typical 5 mm RGB Vf: red ~2.0 V, green/blue ~3.0–3.2 V.

| Colour | Kit value | Current per LED | Two LEDs on one GPIO |
|---|---|---|---|
| Red    | **220 Ω** (use this) | (3.3−2.0)/220 ≈ **5.9 mA** | ≈ **11.8 mA** (under 20 mA) |
| Green  | **220 Ω** (safe default) | (3.3−3.0)/220 ≈ 1.4 mA, or 0.45 mA if Vf=3.2 V | ≈ 2.7 mA / 0.9 mA |
| Blue   | **220 Ω** (safe default) | same as green | same as green |

Green and blue **will likely look dim** at 3.3 V — there is only 0.1–0.3 V of headroom if Vf is 3.0–3.2 V. PWM already pushes them hard for teal #14C9A8 (R 8 %, G 79 %, B 66 %). If Pascal measures Vf of green and blue **≥ 2.8 V**, 100 Ω on those two colours is reasonable (~3 mA per LED at Vf 3.0 V, ~6 mA per GPIO). If Vf is closer to 2.2 V, keep 220 Ω: 100 Ω would be ~11 mA × 2 ≈ 22 mA, over the 20 mA budget.

Firmware: LEDs fade a gentle pulse while the face mood is `talk`, go off on `sleep` and on every other mood. An I2S envelope hook (`grilleLedSetEnvelope`) is compiled in but **not connected** — this firmware still has no MAX98357A playback.

Holder geometry for Impression 3D: [../hardware/NOTE-P14-P15-led-rgb-grille.md](../hardware/NOTE-P14-P15-led-rgb-grille.md). Do not move print-v3 P01.

## Rules

- **Servo power never comes from the board.** Red servo wires go to the 5V 4A supply. Only the signal wire goes to the ESP32.
- **Tie the grounds together.** Supply GND, servo GND and ESP32 GND on one rail.
- **Capacitor close to the servos**, long leg (+) to 5V. It soaks up the spikes when all three start at once.
- **Big face board:** the screen is already on it, skip the display table. Check the vendor's pinout before you pick servo pins, since some GPIOs are taken by the panel.
- Use the USB-C port marked **USB** (native), not **UART**, if your DevKit has two.

## Center before you close the shell

1. Flash the firmware (next page). On boot every servo goes to center.
2. With power on, push the horns on as close to straight as the teeth allow.
3. Fix the last few degrees in `config.h` (`TRIM_PAN`, `TRIM_LEFT`, `TRIM_RIGHT`) or live with `{"cmd":"trim",...}`.

Most "my robot twitches" problems are a horn mounted 20 degrees off.

## Mechanical tips

- Pan servo in the body, yoke on its horn, 608 bearing under the yoke. The head weighs more than you think with a camera and a screen.
- Push rods: servo horn to ball link, rod, ball link to the head. Equal length on both sides.
- Hot-glue the cables to the neck with some slack so they don't pull when he turns.
- Keep the angle limits in `config.h` and `core/policy.yaml`. A servo that hits the shell burns out.

Next: [4. Firmware](04-firmware.md)
