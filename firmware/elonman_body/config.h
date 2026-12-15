#pragma once
// Edit this file for your build. Everything else should not need changes.

#define FW_VERSION "0.1.7-oled-burnin"

// Servo signal pins
#define PIN_PAN   4
#define PIN_LEFT  5
#define PIN_RIGHT 6

// Flip to -1 if a servo moves the wrong way
#define PAN_SIGN   1
#define LEFT_SIGN  1
#define RIGHT_SIGN -1

// Center trims in degrees (fix a horn mounted a few teeth off)
#define TRIM_PAN   0
#define TRIM_LEFT  0
#define TRIM_RIGHT 0

// Hard angle limits. A servo that hits the shell burns out.
#define PAN_MIN  -60
#define PAN_MAX   60
#define NOD_MIN  -20
#define NOD_MAX   25
#define TILT_MIN -20
#define TILT_MAX  20

// Face hardware.
// FACE_OLED3 = three 0.96in SSD1306 (2 eyes + 1 mouth). Default, Pascal 26 Nov 07:26.
// FACE_OLED4 = four 0.96in SSD1306 (2 eyes + 2 mouth halves as 256x64). Optional;
//              the 4th module is a spare.
// FACE_GC9A01 = original 1.28in round colour panel.
#define FACE_OLED4  2
#define FACE_OLED3  1
#define FACE_GC9A01 0
#ifndef FACE_KIND
#define FACE_KIND FACE_OLED3
#endif

// Two hardware I2C buses, no mux.
// I2C0: left eye 0x3C + right eye 0x3D (move the 0x78/0x7A jumper on one module).
// I2C1: mouth (OLED3: one module at 0x3C;
//              OLED4: mouth-left 0x3C + mouth-right 0x3D, second jumper).
// Pins avoid servos 4/5/6, former TFT 7-12 (left free for a later GC9A01),
// USB 19/20, UART0 43/44, strapping 0/3/45/46, and OPI flash/PSRAM 26-37 on N16R8.
#define OLED_I2C0_SDA 13
#define OLED_I2C0_SCL 14
#define OLED_I2C1_SDA 17
#define OLED_I2C1_SCL 18
#define OLED_I2C_HZ   400000UL   // try 800000UL or 1000000UL only on a short bus
#define OLED_ADDR_EYE_L   0x3C
#define OLED_ADDR_EYE_R   0x3D
#define OLED_ADDR_MOUTH   0x3C   // FACE_OLED3, or mouth-left on FACE_OLED4
#define OLED_ADDR_MOUTH_R 0x3D   // FACE_OLED4 mouth-right only
#define OLED_W 128
#define OLED_H 64
#define OLED_MOUTH_W 256         // logical canvas for FACE_OLED4

// Adafruit setRotation: 0 = 0°, 2 = 180°. print-v2 (final): eyes pins up,
// mouth pins down, all landscape. Confirm on a real module if a face looks
// inverted. FACE_OLED4 mouth halves use the same mouth rotation (pins down).
#define OLED_ROT_EYE_L   0
#define OLED_ROT_EYE_R   0
#define OLED_ROT_MOUTH   2
#define OLED_ROT_MOUTH_L OLED_ROT_MOUTH
#define OLED_ROT_MOUTH_R OLED_ROT_MOUTH

// print-v2 windows in panel pixels, FACE_OLED3 only.
// Pitch: AA 21.74 x 10.86 mm / 128 x 64 ≈ 0.170 mm/px (21.74/128 and 10.86/64).
// Eyes 18.5 x 7.8 mm, centred on AA: 108 x 46 px, origin (10, 9).
// Mouth 17.2 x 4.4 mm, margins top 1.63 / bottom 4.83 mm: 100 x 26 px, origin (14, 10).
// Mouth window centre is 1.60 mm toward the eyes from the AA centre, so after
// setRotation(2) (Y down from the visual top) cy = 23, not 32.
// Artwork stays ~2 px inside the window. OLED4 / GC9A01 ignore these.
#define OLED_EYE_WIN_X   10
#define OLED_EYE_WIN_Y    9
#define OLED_EYE_WIN_W  108
#define OLED_EYE_WIN_H   46
#define OLED_EYE_WIN_CX  64
#define OLED_EYE_WIN_CY  32
#define OLED_EYE_INSET    2
#define OLED_EYE_EW     104
#define OLED_EYE_EH      42
#define OLED_EYE_BLINK_H 12
#define OLED_EYE_IRIS    12
#define OLED_EYE_IRIS_LISTEN 15
#define OLED_EYE_GLINT    3
#define OLED_EYE_LOOK_THINK (-6)

#define OLED_MOUTH_WIN_X  14
#define OLED_MOUTH_WIN_Y  10
#define OLED_MOUTH_WIN_W 100
#define OLED_MOUTH_WIN_H  26
#define OLED_MOUTH_WIN_CX 64
#define OLED_MOUTH_WIN_CY 23
#define OLED_MOUTH_INSET   2
#define OLED_MOUTH_EW     96
#define OLED_MOUTH_EH     22

// GC9A01 240x240 round display on SPI (budget build, FACE_KIND == FACE_GC9A01).
// For a board with a built-in screen, replace the display setup in face.h
// with the bus/panel lines from the vendor's Arduino_GFX example.
#define TFT_SCK  12
#define TFT_MOSI 11
#define TFT_CS   10
#define TFT_DC    9
#define TFT_RST   8
#define TFT_BL    7   // backlight, set to -1 if tied to 3.3V

// Belly-grille RGB (2x 5 mm ELEGOO EL-KIT-032, wired in parallel per colour).
// Same 3 PWM pins for both LEDs: they always show the same teal talk glow,
// which leaves GPIOs 15/16/21 for a later MAX98357A I2S and GPIO 2 for LD2410C OUT.
// Avoids strapping 0/3/45/46, USB 19/20, OPI flash/PSRAM 26-37, UART0 43/44,
// servos 4/5/6, OLED I2C 13/14/17/18, reserved GC9A01 7-12, and onboard RGB 38/48.
#define PIN_GRILLE_LED_R  41
#define PIN_GRILLE_LED_G  42
#define PIN_GRILLE_LED_B  47

// 0 = common cathode (ELEGOO wiki lesson 2.2 for their ESP32 starter kits).
// 1 = common anode (invert PWM). FLAG: Pascal must check the physical LEDs
// with 3.3 V + a kit resistor before soldering — we could not inspect them.
#ifndef LED_COMMON_ANODE
#define LED_COMMON_ANODE  0
#endif

// OLED burn-in protection, FACE_OLED3 only (Pascal, 15 Dec 2026 06:32:
// "noir apres 1h et bouger apres 5 min. et baisser la luminosite apres 15min").
// Timer = ms since the last change into sleep/idle; any other mood or any
// parsed command restarts it and wakes the panels at once.
#define OLED_SHIFT_AFTER_MS   300000UL   // 5 min: start moving eyes + mouth 1 px
#define OLED_SHIFT_PERIOD_MS   45000UL   // next position every 45 s (30-60 s asked)
#define OLED_DIM_AFTER_MS     900000UL   // 15 min: lower contrast
#define OLED_OFF_AFTER_MS    3600000UL   // 60 min: SSD1306_DISPLAYOFF, all panels
#define OLED_DIM_CONTRAST       0x10     // SETCONTRAST value when dimmed
#define OLED_NORMAL_CONTRAST    0xCF     // Adafruit default for 128x64, SWITCHCAPVCC
