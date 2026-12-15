#pragma once
// Edit this file for your build. Everything else should not need changes.
// Elon Man 1.5 face: 2x GC9A01 1.28in round 240x240 (eyes) + 1x ST7789 1.47in
// 172x320 IPS (mouth, landscape), all on ONE shared SPI bus of the ESP32-S3 N16R8.

#define FW_VERSION "0.3.1-face15"

// Servo signal pins (unchanged since 0.1.0)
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

// ---------------------------------------------------------------- face, SPI
// Same pins as the round-head plan in hardware/NECK-CONNECTOR.md (conn A + B):
// SCK 12, MOSI 11, CS-L 10, DC 9 (conn B); CS-R 13, CS-M 14, RST 17, BLK-M 18 (conn A).
// No MISO: the panels are write-only. DC is shared (each panel listens only while
// its own CS is low). RST is shared: the firmware pulses it once, then inits the
// three panels one after the other, so no panel is reset after its init.
// All pins avoid straps 0/3/45/46, USB 19/20, UART0 43/44, flash/PSRAM 26-37.
#define PIN_TFT_SCK    12
#define PIN_TFT_MOSI   11
#define PIN_TFT_DC      9   // shared by the 3 panels
#define PIN_TFT_RST    17   // shared by the 3 panels
#define PIN_CS_EYE_L   10
#define PIN_CS_EYE_R   13
#define PIN_CS_MOUTH   14
#define PIN_BL_MOUTH   18   // ST7789 module BLK pin, LEDC PWM
// Teyleten GC9A01 modules are 7-pin (VCC GND SCL SDA DC CS RST): the backlight is
// wired on the module, always on, no BLK pin. Keep -1. With an 8-pin GC9A01 module
// (BLK pin, e.g. LCDWiki MSP1281) wire both eye BLK pins to GPIO 7 and set 7 here.
#define PIN_BL_EYES    -1

// Reserved by other parts of the robot (not driven by this firmware, listed so
// check_pins_s3.py catches a clash): MAX98357A I2S and LD2410C radar OUT.
#define PIN_I2S_BCLK_RESERVED  15
#define PIN_I2S_LRC_RESERVED   16
#define PIN_I2S_DIN_RESERVED   21
#define PIN_RADAR_OUT_RESERVED  2

// SPI clock for all three panels. 10 MHz for the first flash: the bus runs
// through a moving neck (~15-30 cm). When the face is clean, try 20000000
// (a ready 20 MHz build is in firmware/builds/). Short wires only: 40000000.
#ifndef FACE_SPI_HZ
#define FACE_SPI_HZ 10000000
#endif
// Rows sent per SPI chunk. Between chunks the head servos are stepped, so head
// moves stay smooth while the face redraws (24 rows ~ 9 ms per eye at 10 MHz).
#define FACE_PUSH_ROWS 24

// Panel orientation (Arduino_GFX setRotation: 0, 1 = 90°, 2 = 180°, 3 = 270°).
// Eyes: header pins down = 0. Mouth must be landscape (1 or 3); if the mouth is
// upside down in the head, swap 1 <-> 3. Confirm on the real head.
#define EYE_ROT_L   0
#define EYE_ROT_R   0
#define MOUTH_ROT   1
// ST7789 172x320: the glass sits in the middle of the 240-wide controller RAM,
// so columns start at 34 ((240-172)/2). If the mouth shows a stripe of noise on
// one long edge, this offset is wrong for your glass.
#define MOUTH_COL_OFFSET 34
#define MOUTH_ROW_OFFSET 0
// 1 = IPS colour inversion on (right for both module types; if black shows as
// white, flip the matching one to 0).
#define EYE_IPS     1
#define MOUTH_IPS   1

// Backlight PWM (LEDC). 20 kHz: above hearing, no visible flicker.
#define BL_PWM_HZ    20000
#define BL_PWM_BITS  10
#define BL_ACTIVE_LOW 0          // module BLK = high level lights (MakerCircuit / LCDWiki). Unverified:
                                 // {"cmd":"bl","inv":1} flips it at runtime (RAM only)
#define BACKLIGHT_PCT          100
#define STANDBY_BACKLIGHT_PCT   85   // in "sleep" (standby), like mini TV v0.4.1
#define BL_FADE_MS             400   // soft ramp between the two levels

// Eye drawing scale from the OLED engine units (face_anim.h) to the 240x240 eye.
#define EYE_CX       120
#define EYE_CY       120
#define EYE_SX       1.75f   // OLED eye width 104 px -> ~182 px
#define EYE_SY       3.50f   // OLED eye height 40 px -> ~140 px
#define EYE_GAZE_S   3.50f   // saccade / look-around offsets
// Mouth drawing scale from the OLED mouth window (100 x 26 px) to 320 x 172.
#define MOUTH_S      3.00f
#define MOUTH_CY_OFF 0       // move the mouth up (-) or down (+) in its window

// Frame pacing. A panel is pushed only when its picture changed, and only the
// changed rows are sent. These are minimum gaps between pushes per panel.
#define FACE_FRAME_MS            15
#define FACE_EYE_GAP_MS          40   // ~25 fps ceiling per eye
#define FACE_EYE_GAP_SPEAK_MS    66   // eyes yield bus time while the mouth talks
#define FACE_MOUTH_GAP_SPEAK_MS  33   // ~30 fps mouth while speaking
#define FACE_MOUTH_GAP_IDLE_MS   66

// ---------------------------------------------------------------- belly LEDs
// Belly-grille RGB (2x 5 mm ELEGOO EL-KIT-032, wired in parallel per colour).
// Same 3 PWM pins for both LEDs: they always show the same teal talk glow.
// Avoids everything above and onboard RGB 38/48.
#define PIN_GRILLE_LED_R  41
#define PIN_GRILLE_LED_G  42
#define PIN_GRILLE_LED_B  47

// 0 = common cathode (ELEGOO wiki lesson 2.2 for their ESP32 starter kits).
// 1 = common anode (invert PWM). FLAG: Pascal must check the physical LEDs
// with 3.3 V + a kit resistor before soldering — we could not inspect them.
#ifndef LED_COMMON_ANODE
#define LED_COMMON_ANODE  0
#endif
