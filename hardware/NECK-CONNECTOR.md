> Dec 15 2026: Pascal go for Elon Man 1.5 SPI head (2× GC9A01 + ST7789); replaces the Dec 4 C3-head plan.

# Elon Man — neck connector for swappable heads (P02 OLED3 / P02b 3x GC9A01)

Dec 3, 2026, 9:0x PM (America/Toronto). Pascal 20:56 via Chef: keep P02 3x OLED 0.96, P02b round-screen head = swappable 2nd head on same body; ELEC picks neck connector. Paper only. No buy, no flash, no code. Approved parts not moved.

## Pick
One **12-pin locking 1.25 mm connector (JST-GH 12P)**, body-side female pigtail ending inside the head floor, head-side male on a short pigtail. Latch = stays put when neck pans ±60° / nods. ~17 × 4.5 mm housing. Pre-crimped pigtails exist (no crimping for Pascal). **Not in stock** — needs an order card. Servo cables (4/5/6) stay separate, unchanged.

Fallback if GH too small to handle: 2×6 2.54 mm box header (IDC), ~20 × 9 mm, keyed, no latch.

## Pinout (same body wiring for both heads)

| Pin | Body S3 | Head A: P02 OLED3 (default) | Head B: P02b 3x GC9A01 via S3 SPI |
|---|---|---|---|
| 1 | GND | GND | GND |
| 2 | 3V3 | VCC all 3 OLED | VCC all 3 panels (7-pin, BL tied on module) |
| 3 | 5V | unused | unused (feeds C3 boards if ESP-NOW option B) |
| 4 | GND | GND | GND |
| 5 | GPIO13 | SDA0 (eyes) | CS eye R |
| 6 | GPIO14 | SCL0 (eyes) | CS mouth |
| 7 | GPIO17 | SDA1 (mouth) | RST (shared) |
| 8 | GPIO18 | SCL1 (mouth) | spare |
| 9 | GPIO12 | unused | SCK |
| 10 | GPIO11 | unused | MOSI |
| 11 | GPIO10 | unused | CS eye L |
| 12 | GPIO9 | unused | DC |

All 8 GPIOs are non-strapping on S3 N16R8 and match pins already reserved in `firmware/elonman_body/config.h` (OLED 13/14/17/18, GC9A01 8–12). GPIO8 freed (RST moved to 17). No new body pins.

## Firmware (later, not written)
Boot: probe I2C0 13/14 for 0x3C/0x3D. ACK → `FACE_OLED3`. No ACK → `FACE_GC9A01x3` on SPI above. Probe is open-drain, safe for CS lines.

## Risks / untested
- SPI ~30–40 cm on moving neck: weak, untested. Start slow (≤10 MHz). If it fails: option B (C3 in head, only pins 1/3/4 used).
- GND on 2 pins on purpose (return path for SPI).
- Connector spot in head floor: Impression 3D to place without moving approved parts (bracket/strap).
- OLED mouth header stub ≤8 mm rule still applies.

## Update 9:05 PM — split into 2× 6-pin GH (Amazon.ca stock)
No 12P GH male+female pair with reviews found on Amazon.ca. Use **two 6-pin JST-GH latch pairs** side by side.
- **Conn A (6P) = full OLED head:** 1 GND, 2 3V3, 3 GPIO13, 4 GPIO14, 5 GPIO17, 6 GPIO18. P02 OLED head plugs A only.
- **Conn B (6P) = round-head extras:** 1 GND, 2 5V, 3 GPIO12 SCK, 4 GPIO11 MOSI, 5 GPIO10 CS-L, 6 GPIO9 DC. P02b plugs A + B (A pins then = 3V3, CS-R 13, CS-M 14, RST 17, spare 18).
Same signals as the 12-pin table above; only the housings changed. Key A/B with different wire colours or a label so they cannot swap.
Link: SING F LTD 10 pairs GH 6P, https://www.amazon.ca/SING-LTD-Connector-Adapter-Lighting/dp/B0DMNRFJH7 (CA$16.39, 5.0★, 5 reviews). **ORDERED by Pascal Dec 3 2026, arriving Wed Dec 9** (per Chef 9:44 PM).

## Dec 4, 2026 8:0x AM — v2 concept mouth (paper only)
Pascal go 7:58 (via Chef/IMPR): v2 concept = 2 round GC9A01 eyes + rectangular mouth. Mouth pick: 1.9in IPS ST7789V2 170x320, landscape. Waveshare ref: 51.2 x 27.3 mm outline, AA 42.72 x 22.70. On the same SPI bus: CS = GPIO14 (conn A pin 4), BLK = GPIO18 (conn A pin 6, spare). No pin change. Nothing owned fits. Amazon.ca B0DDKJJD68 CA$24.35, not ordered.

## Update Dec 4, 2026, ~4 PM — C3 head on Conn B only (pointer; content above unchanged)
Pascal go: one ESP32-C3 SuperMini per screen. New map: **Conn A stays as is for the OLED head (P02). The C3 head plugs into Conn B only**: 1 GND, 2 5V, 3 GPIO12 (UART TX to the 3 C3), 4 GPIO11 (reserved return), 5 GPIO10 (reserved), 6 GPIO9 (head-ID, grounded in the C3 head). This supersedes the "P02b round head by SPI on A+B" plan above. Full reasoning, power budget (about 0.23 A typical, 0.37 A max at 5 V) and risks: `concept-v2/V2-C3-EYES-WIRING.md`. Cables are 28 AWG about 15 cm (B0DMNRFJH7 listing); JST's 1 A rating is for AWG 26.
