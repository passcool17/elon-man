#!/usr/bin/env python3
"""Host-side port of FACE_OLED3 drawing in face.h / config.h (FW 0.1.5-oled3).

Writes:
  hardware/preview-oled3-windows.png
  hardware/oled3-mood-boxes.md

Keep sizes in sync with firmware/elonman_body/config.h and face.h.

NOTE: this is a port of the FW 0.1.5 static faces. The animated faces (FW 0.2.0, face_anim.h)
are previewed by tools/face_sim/ from the firmware source itself; the window sizes are unchanged.
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

# --- constants, same as config.h ---
OLED_W, OLED_H = 128, 64
AA_W_MM, AA_H_MM = 21.74, 10.86
PITCH_X = AA_W_MM / OLED_W
PITCH_Y = AA_H_MM / OLED_H

EYE_WIN = dict(x=10, y=9, w=108, h=46, cx=64, cy=32, rot=0)
MOUTH_WIN = dict(x=14, y=10, w=100, h=26, cx=64, cy=23, rot=2)
EYE_EW, EYE_EH, EYE_BLINK_H = 104, 42, 12
EYE_IRIS, EYE_IRIS_LISTEN, EYE_GLINT = 12, 15, 3
EYE_LOOK_THINK = -6
MOUTH_EW, MOUTH_EH = 96, 22

# Face-plane centres (x right, z up, mm). Eyes: window = AA centre.
# Mouth window is 1.60 mm toward the eyes from the AA centre.
EYE_L_AA = (-14.3, 8.5)
EYE_R_AA = (14.3, 8.5)
MOUTH_AA = (0.0, -12.0)
MOUTH_WIN_C = (0.0, -10.40)
EYE_WIN_WH = (18.5, 7.8)
MOUTH_WIN_WH = (17.2, 4.4)

MOODS = ("neutral", "listen", "think", "talk", "happy", "alert", "sleep")
HERE = Path(__file__).resolve().parent
PNG_PATH = HERE / "preview-oled3-windows.png"
MD_PATH = HERE / "oled3-mood-boxes.md"


class Canvas:
    """1-bit buffer, (0,0) top-left, Y down. Matches Adafruit logical coords."""

    def __init__(self):
        self.w, self.h = OLED_W, OLED_H
        self.pix = [[0] * OLED_W for _ in range(OLED_H)]

    def _set(self, x, y, c):
        if 0 <= x < self.w and 0 <= y < self.h:
            self.pix[y][x] = 1 if c else 0

    def fill_rect(self, x, y, w, h, c):
        for yy in range(y, y + h):
            for xx in range(x, x + w):
                self._set(xx, yy, c)

    def fill_circle(self, cx, cy, r, c):
        # Midpoint fill, same coverage idea as Adafruit_GFX::fillCircle.
        for dy in range(-r, r + 1):
            for dx in range(-r, r + 1):
                if dx * dx + dy * dy <= r * r:
                    self._set(cx + dx, cy + dy, c)

    def fill_round_rect(self, x, y, w, h, r, c):
        r = max(0, min(r, w // 2, h // 2))
        self.fill_rect(x + r, y, w - 2 * r, h, c)
        self.fill_rect(x, y + r, r, h - 2 * r, c)
        self.fill_rect(x + w - r, y + r, r, h - 2 * r, c)
        # Clip corner disks to the rect (Adafruit fillRoundRect stays in bounds).
        x1, y1 = x + w, y + h
        for cy, cx in ((y + r, x + r), (y + r, x + w - 1 - r),
                       (y + h - 1 - r, x + r), (y + h - 1 - r, x + w - 1 - r)):
            for dy in range(-r, r + 1):
                for dx in range(-r, r + 1):
                    xx, yy = cx + dx, cy + dy
                    if dx * dx + dy * dy <= r * r and x <= xx < x1 and y <= yy < y1:
                        self._set(xx, yy, c)

    def draw_line(self, x0, y0, x1, y1, c):
        dx, dy = abs(x1 - x0), -abs(y1 - y0)
        sx, sy = (1 if x0 < x1 else -1), (1 if y0 < y1 else -1)
        err = dx + dy
        while True:
            self._set(x0, y0, c)
            if x0 == x1 and y0 == y1:
                break
            e2 = 2 * err
            if e2 >= dy:
                err += dy
                x0 += sx
            if e2 <= dx:
                err += dx
                y0 += sy

    def mask_window(self, win):
        x, y, w, h = win["x"], win["y"], win["w"], win["h"]
        self.fill_rect(0, 0, self.w, y, 0)
        self.fill_rect(0, y + h, self.w, self.h - (y + h), 0)
        self.fill_rect(0, y, x, h, 0)
        self.fill_rect(x + w, y, self.w - (x + w), h, 0)

    def bbox(self, color=1, clip=None):
        xs, ys = [], []
        x0 = clip["x"] if clip else 0
        y0 = clip["y"] if clip else 0
        x1 = x0 + (clip["w"] if clip else self.w)
        y1 = y0 + (clip["h"] if clip else self.h)
        for y in range(y0, y1):
            for x in range(x0, x1):
                if self.pix[y][x] == color:
                    xs.append(x)
                    ys.append(y)
        if not xs:
            return None
        return dict(x=min(xs), y=min(ys), w=max(xs) - min(xs) + 1, h=max(ys) - min(ys) + 1)


def draw_eye(mood: str, lid: int = 0, look_y: int = 0) -> Canvas:
    d = Canvas()
    cx, cy = EYE_WIN["cx"], EYE_WIN["cy"]
    alert = mood == "alert"
    fg, bg = (0, 1) if alert else (1, 0)
    if alert:
        d.fill_rect(EYE_WIN["x"], EYE_WIN["y"], EYE_WIN["w"], EYE_WIN["h"], bg)
    if mood == "sleep" or lid >= 2:
        d.fill_round_rect(cx - EYE_EW // 2, cy - 3, EYE_EW, 6, 3, fg)
    elif mood == "happy":
        for t in range(3):
            d.draw_line(cx - 50, cy + 8 + t, cx, cy - 16 + t, fg)
            d.draw_line(cx, cy - 16 + t, cx + 50, cy + 8 + t, fg)
    else:
        eh = EYE_BLINK_H if lid in (1, 3) else EYE_EH
        d.fill_round_rect(cx - EYE_EW // 2, cy - eh // 2, EYE_EW, eh, eh // 2, fg)
        iris = EYE_IRIS_LISTEN if mood == "listen" else EYE_IRIS
        ix, iy = cx, cy + look_y
        d.fill_circle(ix, iy, iris, bg)
        d.fill_circle(ix - EYE_GLINT, iy - EYE_GLINT, EYE_GLINT, fg)
    d.mask_window(EYE_WIN)
    return d


def draw_mouth(mood: str, talk_frame: int = 3, think_phase: int = 0) -> Canvas:
    d = Canvas()
    cx, cy = MOUTH_WIN["cx"], MOUTH_WIN["cy"]
    alert = mood == "alert"
    fg, bg = (0, 1) if alert else (1, 0)
    if alert:
        d.fill_rect(MOUTH_WIN["x"], MOUTH_WIN["y"], MOUTH_WIN["w"], MOUTH_WIN["h"], bg)
    if mood == "sleep":
        d.fill_round_rect(cx - MOUTH_EW // 2, cy + 4, MOUTH_EW, 5, 2, fg)
        d.draw_line(cx - 10, cy - 8, cx + 10, cy - 8, fg)
        d.draw_line(cx + 10, cy - 8, cx - 10, cy + 2, fg)
        d.draw_line(cx - 10, cy + 2, cx + 10, cy + 2, fg)
        d.draw_line(cx - 10, cy - 7, cx + 10, cy - 7, fg)
        d.draw_line(cx + 9, cy - 8, cx - 11, cy + 2, fg)
        d.draw_line(cx - 10, cy + 1, cx + 10, cy + 1, fg)
    elif mood == "think":
        for i in range(3):
            r = 8 if (think_phase % 3) == i else 4
            d.fill_circle(cx - 32 + i * 32, cy, r, fg)
    elif mood == "talk":
        h = 8 + (talk_frame % 4) * 4
        rad = min(h // 2, 8)
        d.fill_round_rect(cx - MOUTH_EW // 2, cy - h // 2, MOUTH_EW, h, rad, fg)
    elif mood == "happy":
        smile_h, smile_w = 20, MOUTH_EW
        r = smile_h // 2 + (smile_w * smile_w) // (8 * smile_h)
        y_bottom = cy + smile_h // 2
        y_top = y_bottom - smile_h
        cy_w = y_bottom - r
        d.fill_circle(cx, cy_w, r, fg)
        d.fill_circle(cx, cy_w - 8, r, bg)
        d.fill_rect(0, 0, OLED_W, y_top, bg)
    elif mood == "alert":
        d.fill_round_rect(cx - MOUTH_EW // 2, cy - MOUTH_EH // 2, MOUTH_EW, MOUTH_EH, 6, fg)
    elif mood == "listen":
        d.fill_round_rect(cx - MOUTH_EW // 2, cy - 6, MOUTH_EW, 12, 4, fg)
    else:
        d.fill_round_rect(cx - MOUTH_EW // 2, cy - 4, MOUTH_EW, 8, 3, fg)
    d.mask_window(MOUTH_WIN)
    return d


def intended_boxes(mood: str):
    """Boxes from the primitive arguments in face.h (logical px, after rotation)."""
    cx, cy = EYE_WIN["cx"], EYE_WIN["cy"]
    mcx, mcy = MOUTH_WIN["cx"], MOUTH_WIN["cy"]
    if mood == "sleep":
        eye = dict(x=cx - EYE_EW // 2, y=cy - 3, w=EYE_EW, h=6)
        mouth = dict(x=mcx - MOUTH_EW // 2, y=mcy - 8, w=MOUTH_EW, h=17)  # Z + lips
    elif mood == "happy":
        eye = dict(x=cx - 50, y=cy - 16, w=101, h=27)  # lines t=0..2, x 14..114, y 16..42
        mouth = dict(x=mcx - MOUTH_EW // 2, y=mcy - 10, w=MOUTH_EW, h=20)
    elif mood == "think":
        eye = dict(x=cx - EYE_EW // 2, y=cy - EYE_EH // 2, w=EYE_EW, h=EYE_EH)
        mouth = dict(x=mcx - 32 - 8, y=mcy - 8, w=81, h=17)  # union, diameter 2*r+1
    elif mood == "talk":
        eye = dict(x=cx - EYE_EW // 2, y=cy - EYE_EH // 2, w=EYE_EW, h=EYE_EH)
        mouth = dict(x=mcx - MOUTH_EW // 2, y=mcy - 10, w=MOUTH_EW, h=20)  # max frame
    elif mood == "alert":
        eye = dict(x=cx - EYE_EW // 2, y=cy - EYE_EH // 2, w=EYE_EW, h=EYE_EH)
        mouth = dict(x=mcx - MOUTH_EW // 2, y=mcy - MOUTH_EH // 2, w=MOUTH_EW, h=MOUTH_EH)
    elif mood == "listen":
        eye = dict(x=cx - EYE_EW // 2, y=cy - EYE_EH // 2, w=EYE_EW, h=EYE_EH)
        mouth = dict(x=mcx - MOUTH_EW // 2, y=mcy - 6, w=MOUTH_EW, h=12)
    else:
        eye = dict(x=cx - EYE_EW // 2, y=cy - EYE_EH // 2, w=EYE_EW, h=EYE_EH)
        mouth = dict(x=mcx - MOUTH_EW // 2, y=mcy - 4, w=MOUTH_EW, h=8)
    return eye, mouth


def box_s(b):
    if not b:
        return "—"
    return f"({b['x']}, {b['y']}, {b['w']}, {b['h']})"


def write_markdown(rows):
    talk_frames = []
    for fr in range(4):
        h = 8 + fr * 4
        talk_frames.append(
            f"frame {fr}: h={h}, box (16, {23 - h // 2}, 96, {h})"
        )
    md = f"""# FACE_OLED3 — boîtes pixels par humeur

27 novembre 2026 (heure de Toronto, UTC-5). Firmware `0.1.5-oled3`, branche `bot/oled-triple-face`.
Coordonnées **logiques après `setRotation`**, origine = coin haut-gauche de la zone active (AA) vue de face, +x à droite, +y vers le bas (cou). Unités : pixels panneau (128×64).

À l’usage du bot de rendu pour refaire `hardware/print-v2/renders/comparaison/` (GC9A01 original vs 3 OLED agrandis). Les fichiers d’impression print-v2 ne sont pas modifiés ici.

## Repères communs (toutes les humeurs)

| Panneau | Rotation | Fenêtre découpe (x, y, w, h) | Centre fenêtre | AA (x, y, w, h) |
|---|---|---|---|---|
| Œil G | **0** | (10, 9, 108, 46) | (64, 32) | (0, 0, 128, 64) |
| Œil D | **0** | (10, 9, 108, 46) | (64, 32) | (0, 0, 128, 64) |
| Bouche | **2** (180°) | (14, 10, 100, 26) | (64, 23) | (0, 0, 128, 64) |

Les deux yeux ont le **même** dessin en pixels panneau (même boîte). Marge intérieure du dessin ≈ 2 px. Le firmware masque tout pixel hors fenêtre.

Pas des pixels (pitch) : **0,170 mm/px** environ (`21,74/128` en x, `10,86/64` en y). Fenêtres mécaniques : yeux 18,5×7,8 mm, bouche 17,2×4,4 mm.

## Placement sur le visage (mm, x à droite, z en haut)

Origine = centre du SVG / plaque, comme `hardware/print-v2/README.md`.

| Élément | Centre (x, z) mm | Taille mm |
|---|---|---|
| AA œil G | (−14,3, +8,5) | 21,74 × 10,86 |
| AA œil D | (+14,3, +8,5) | 21,74 × 10,86 |
| Fenêtre œil G | (−14,3, +8,5) — centrée sur l’AA | 18,5 × 7,8 |
| Fenêtre œil D | (+14,3, +8,5) — centrée sur l’AA | 18,5 × 7,8 |
| AA bouche | (0,0, −12,0) | 21,74 × 10,86 |
| Fenêtre bouche | (0,0, **−10,40**) — décalée de 1,60 mm vers les yeux | 17,2 × 4,4 |

Conversion pixel → mm dans une AA, après rotation (pixel 0,0 = haut-gauche visuel de l’AA) :

```
x_mm = aa_cx - 21.74/2 + (px + 0.5) * (21.74/128)
z_mm = aa_cz + 10.86/2 - (py + 0.5) * (10.86/64)
```

## Boîtes par humeur

`glyph` = boîte des primitives dans `face.h` (ce que le firmware dessine).
`lit` = boîte mesurée des pixels allumés (blancs) dans la fenêtre, d’après le port Python du même dessin. Pour **alert**, la fenêtre entière est allumée (fond blanc, trait noir) : `lit` = fenêtre, `feature` = trait noir.

Œil G et œil D : même (x, y, w, h) panneau, rotation 0.

| Humeur | Œil G / Œil D glyph (x,y,w,h) rot 0 | Œil lit | Bouche glyph (x,y,w,h) rot 2 | Bouche lit | Notes |
|---|---|---|---|---|---|
"""
    for mood in MOODS:
        r = rows[mood]
        feat = r.get("mouth_feature")
        feat_s = f" ; feature noir {box_s(feat)}" if feat else ""
        md += (
            f"| {mood} | {box_s(r['eye_glyph'])} | {box_s(r['eye_lit'])} | "
            f"{box_s(r['mouth_glyph'])} | {box_s(r['mouth_lit'])}{feat_s} | {r['note']} |\n"
        )

    md += f"""
## Animation

- **talk** : 4 hauteurs, `h = 8 + (frame % 4) * 4` → {', '.join(talk_frames)}. La boîte ci-dessus est le cadre max (h=20). Largeur toujours 96, cx=64, cy=23.
- **think** : 3 points à (32, 23), (64, 23), (96, 23) ; un point a r=8, les deux autres r=4, cycle 280 ms. La boîte glyph est l’union (r=8 sur les 3 positions). Iris des yeux décalée de **lookY = −6** (vers le haut), l’ovale reste centré (64, 32).
- **blink** (idle / listen / happy, phases 1 et 3) : fente d’œil (12, 26, 104, 12), rotation 0. Pas un mood à part.
- **alert** : on n’utilise pas `invertDisplay` sur tout le panneau (fuite de lumière hors fenêtre / PETG). Fond blanc seulement dans la fenêtre, traits noirs.

## Tailles ouvertes (rappel vs ancien)

| | Avant | Maintenant (dessin, marge 2 px) | Fenêtre |
|---|---|---|---|
| Œil (ew × eh) | 40 × 28 (listen 44 × 36) | **104 × 42** (iris 12, listen 15 ; blink 104 × 12) | 108 × 46 |
| Bouche largeur | 44–56 | **96** (alert haut. 22, talk max 20, listen 12, neutre 8) | 100 × 26 |

Aperçu : `hardware/preview-oled3-windows.png`.
"""
    MD_PATH.write_text(md)
    print("wrote", MD_PATH)


def render_png(canvases):
    px_per_mm = 10
    # Face local bounds with padding
    # AA tops/bottoms
    z_top = 8.5 + AA_H_MM / 2 + 3
    z_bot = -12.0 - AA_H_MM / 2 - 3
    x_left = -14.3 - AA_W_MM / 2 - 3
    x_right = 14.3 + AA_W_MM / 2 + 3
    face_w = x_right - x_left
    face_h = z_top - z_bot
    row_gap = 5  # mm
    label_w = 16  # mm
    title_h = 14
    footer_h = 10
    n = len(MOODS)
    img_w = int((label_w + face_w + 8) * px_per_mm)
    img_h = int((title_h + n * (face_h + row_gap) + footer_h) * px_per_mm)
    im = Image.new("RGB", (img_w, img_h), (18, 18, 20))
    dr = ImageDraw.Draw(im)
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 18)
        font_s = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 14)
        font_t = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 22)
    except OSError:
        font = font_s = font_t = ImageFont.load_default()

    def face_to_px(x_mm, z_mm, row):
        origin_x = (label_w + 4) * px_per_mm
        origin_z_top = (title_h + row * (face_h + row_gap) + 2) * px_per_mm
        px = origin_x + (x_mm - x_left) * px_per_mm
        py = origin_z_top + (z_top - z_mm) * px_per_mm
        return px, py

    def blit_aa(canvas, aa_c, win_c, win_wh, row, is_mouth):
        aa_cx, aa_cz = aa_c
        # AA rectangle in mm
        aa_x0, aa_z1 = aa_cx - AA_W_MM / 2, aa_cz + AA_H_MM / 2
        p0 = face_to_px(aa_x0, aa_z1, row)
        p1 = face_to_px(aa_cx + AA_W_MM / 2, aa_cz - AA_H_MM / 2, row)
        box = [p0[0], p0[1], p1[0], p1[1]]
        # window
        wx, wz = win_c
        ww, wh = win_wh
        w0 = face_to_px(wx - ww / 2, wz + wh / 2, row)
        w1 = face_to_px(wx + ww / 2, wz - wh / 2, row)
        win_box = [w0[0], w0[1], w1[0], w1[1]]

        # pixels: map each OLED pixel into the AA rectangle
        for py in range(OLED_H):
            for px in range(OLED_W):
                on = canvas.pix[py][px]
                # even off pixels inside window stay black; outside window stay empty
                in_win = (
                    EYE_WIN["x"] <= px < EYE_WIN["x"] + EYE_WIN["w"]
                    and EYE_WIN["y"] <= py < EYE_WIN["y"] + EYE_WIN["h"]
                    if not is_mouth
                    else MOUTH_WIN["x"] <= px < MOUTH_WIN["x"] + MOUTH_WIN["w"]
                    and MOUTH_WIN["y"] <= py < MOUTH_WIN["y"] + MOUTH_WIN["h"]
                )
                x0m = aa_cx - AA_W_MM / 2 + px * PITCH_X
                z1m = aa_cz + AA_H_MM / 2 - py * PITCH_Y
                x1m = x0m + PITCH_X
                z0m = z1m - PITCH_Y
                a = face_to_px(x0m, z1m, row)
                b = face_to_px(x1m, z0m, row)
                rect = [round(a[0]), round(a[1]), max(round(b[0]), round(a[0]) + 1), max(round(b[1]), round(a[1]) + 1)]
                if on:
                    color = (240, 236, 210) if in_win else (80, 70, 40)
                    dr.rectangle(rect, fill=color)
                elif in_win:
                    dr.rectangle(rect, fill=(8, 8, 10))

        dr.rectangle(box, outline=(70, 70, 76), width=1)
        dr.rectangle(win_box, outline=(80, 200, 230), width=2)

    title = "Elon Man FACE_OLED3 — fenêtres print-v2 (échelle mm)"
    dr.text((16, 14), title, fill=(230, 230, 230), font=font_t)
    dr.text(
        (16, 44),
        "Yeux 18,5×7,8 mm (108×46 px, rot 0)   Bouche 17,2×4,4 mm (100×26 px, rot 2, centre décalé)   10 px / mm",
        fill=(160, 160, 168),
        font=font_s,
    )

    for i, mood in enumerate(MOODS):
        eye, mouth = canvases[mood]
        look = EYE_LOOK_THINK if mood == "think" else 0
        # already rendered in canvases
        ly = (label_w * 0.2) * px_per_mm
        # vertical centre of row
        _, y_lab = face_to_px(0, 0, i)
        dr.text((16, y_lab - 10), mood, fill=(230, 230, 230), font=font)
        blit_aa(eye, EYE_L_AA, EYE_L_AA, EYE_WIN_WH, i, False)
        blit_aa(eye, EYE_R_AA, EYE_R_AA, EYE_WIN_WH, i, False)
        blit_aa(mouth, MOUTH_AA, MOUTH_WIN_C, MOUTH_WIN_WH, i, True)

    # scale bar 20 mm
    sb0 = face_to_px(8, z_bot + 2.5, n - 1)
    # place in footer
    fy = img_h - int(6 * px_per_mm)
    fx = int((label_w + 4) * px_per_mm)
    bar = 20 * px_per_mm
    dr.line([(fx, fy), (fx + bar, fy)], fill=(200, 200, 200), width=3)
    dr.line([(fx, fy - 6), (fx, fy + 6)], fill=(200, 200, 200), width=2)
    dr.line([(fx + bar, fy - 6), (fx + bar, fy + 6)], fill=(200, 200, 200), width=2)
    dr.text((fx + bar + 10, fy - 12), "20 mm", fill=(200, 200, 200), font=font_s)
    dr.text((fx, fy + 10), "cyan = contour fenêtre    gris = AA 21,74 x 10,86 mm    talk = cadre max (h=20)", fill=(140, 140, 148), font=font_s)

    im.save(PNG_PATH, "PNG")
    print("wrote", PNG_PATH, im.size)


def main():
    canvases = {}
    rows = {}
    for mood in MOODS:
        look = EYE_LOOK_THINK if mood == "think" else 0
        eye = draw_eye(mood, lid=0, look_y=look)
        mouth = draw_mouth(mood, talk_frame=3, think_phase=0)
        canvases[mood] = (eye, mouth)
        eg, mg = intended_boxes(mood)
        eye_lit = eye.bbox(1, EYE_WIN)
        mouth_lit = mouth.bbox(1, MOUTH_WIN)
        mouth_feat = mouth.bbox(0, MOUTH_WIN) if mood == "alert" else None
        eye_feat = eye.bbox(0, EYE_WIN) if mood == "alert" else None
        note = ""
        if mood == "talk":
            note = "cadre max h=20 ; voir Animation"
        elif mood == "think":
            note = "iris lookY=−6 ; points = union r=8"
        elif mood == "alert":
            note = f"fenêtre entière allumée ; œil trait noir {box_s(eye_feat)}"
        elif mood == "sleep":
            note = "ligne d’œil 104×6 + Z et lèvres"
        elif mood == "listen":
            note = "même ovale 104×42, iris 15"
        elif mood == "neutral":
            note = "ovale 104×42, iris 12 ; bouche 96×8"
        rows[mood] = dict(
            eye_glyph=eg,
            eye_lit=eye_lit,
            mouth_glyph=mg,
            mouth_lit=mouth_lit,
            mouth_feature=mouth_feat,
            note=note,
        )
        # verify no lit pixels outside window for non-alert? alert has lit=window
        for name, c, win in (("eye", eye, EYE_WIN), ("mouth", mouth, MOUTH_WIN)):
            outside = 0
            for y in range(OLED_H):
                for x in range(OLED_W):
                    if c.pix[y][x] and not (
                        win["x"] <= x < win["x"] + win["w"] and win["y"] <= y < win["y"] + win["h"]
                    ):
                        outside += 1
            if outside:
                raise SystemExit(f"{mood} {name}: {outside} lit pixels outside window")
        print(mood, "eye lit", box_s(eye_lit), "mouth lit", box_s(mouth_lit))

    write_markdown(rows)
    render_png(canvases)


if __name__ == "__main__":
    main()
