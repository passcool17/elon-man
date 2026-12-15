#!/usr/bin/env python3
"""Elon Man 1.5 face wiring diagram (numbered parts P01..P06 + pin table).
Output: cablage-face15.png next to this script. Needs Pillow."""
import os
from PIL import Image, ImageDraw, ImageFont
HERE = os.path.dirname(os.path.abspath(__file__))
W, H = 1600, 1830
im = Image.new("RGB", (W, H), "white"); d = ImageDraw.Draw(im)
def font(sz, bold=False):
    for p in ["/usr/share/fonts/truetype/dejavu/DejaVuSans%s.ttf" % ("-Bold" if bold else "")]:
        if os.path.exists(p): return ImageFont.truetype(p, sz)
    return ImageFont.load_default()
F, FB, FS, FT = font(20), font(22, True), font(17), font(30, True)
d.text((30, 18), "Elon Man 1.5 - visage LCD - cablage (FW 0.3.1-face15)", font=FT, fill="black")
d.text((30, 58), "Un seul bus SPI, un CS par ecran, DC et RST partages. Tout en 3,3 V. Pieces numerotees P01-P06.", font=F, fill="#333")

COL = {"SCK": "#1f77b4", "MOSI": "#2ca02c", "DC": "#9467bd", "RST": "#8c564b",
       "CS_L": "#ff7f0e", "CS_R": "#d62728", "CS_M": "#e377c2", "BLK": "#bcbd22",
       "3V3": "#ff0000", "GND": "#000000"}

def box(x, y, w, h, title, sub, fill):
    d.rounded_rectangle((x, y, x + w, y + h), 14, outline="black", width=3, fill=fill)
    d.text((x + 12, y + 8), title, font=FB, fill="black")
    yy = y + 38
    for s in sub:
        d.text((x + 12, yy), s, font=FS, fill="#222"); yy += 22

# P01 ESP32-S3
ex, ey, ew, eh = 40, 130, 330, 560
box(ex, ey, ew, eh, "P01  ESP32-S3 N16R8", ["DevKit (corps du robot)", "USB -> mini PC /dev/ttyACM0"], "#e8f0ff")
s3pins = [("3V3", "3V3"), ("GND", "GND"), ("GPIO12", "SCK"), ("GPIO11", "MOSI"), ("GPIO9", "DC"),
          ("GPIO17", "RST"), ("GPIO10", "CS_L"), ("GPIO13", "CS_R"), ("GPIO14", "CS_M"), ("GPIO18", "BLK")]
pin_y = {}
for i, (p, sig) in enumerate(s3pins):
    y = ey + 120 + i * 42
    d.rectangle((ex + ew - 16, y - 8, ex + ew, y + 8), fill=COL[sig])
    d.text((ex + 20, y - 11), p if p == sig else "%s  (%s)" % (p, sig.replace("_", "-")), font=F, fill="black")
    pin_y[sig] = y

# P05 / P06 neck connectors
cx0 = 470
box(cx0, 130, 190, 260, "P05  Cou A", ["JST-GH 6P"], "#fff4e0")
box(cx0, 420, 190, 260, "P06  Cou B", ["JST-GH 6P"], "#fff4e0")
connA = [("1", "GND"), ("2", "3V3"), ("3", "CS_R"), ("4", "CS_M"), ("5", "RST"), ("6", "BLK")]
connB = [("1", "GND"), ("2", "5V"), ("3", "SCK"), ("4", "MOSI"), ("5", "CS_L"), ("6", "DC")]
conn_y = {}
for base, pins, tag in ((130, connA, "A"), (420, connB, "B")):
    for i, (n, sig) in enumerate(pins):
        y = base + 80 + i * 29
        c = COL.get(sig, "#999999")
        d.text((cx0 + 70, y - 10), "%s %s" % (n, sig.replace("_", "-")), font=FS, fill="black" if sig != "5V" else "#999")
        if sig == "5V":
            d.text((cx0 + 130, y - 10), "(libre)", font=FS, fill="#999"); continue
        conn_y.setdefault(sig, y)
        # wire S3 -> connector
        sy = pin_y[sig]
        d.line((ex + ew, sy, ex + ew + 40 + i * 6, sy, ex + ew + 40 + i * 6, y, cx0, y), fill=c, width=4)

# panels
def panel(x, y, title, sub, pins, fill):
    w, h = 400, 60 + 34 * len(pins) + 40
    box(x, y, w, h, title, sub, fill)
    out = {}
    for i, sig in enumerate(pins):
        yy = y + 90 + i * 34
        d.rectangle((x, yy - 8, x + 16, yy + 8), fill=COL.get(sig, "#999"))
        d.text((x + 24, yy - 11), sig.replace("_", "-"), font=F, fill="black")
        out[sig] = yy
    return out
pL = panel(1000, 110, "P02  Oeil gauche - GC9A01 1,28\"", ["Teyleten 7 broches, 240x240 rond"],
           ["3V3", "GND", "SCK", "MOSI", "DC", "CS_L", "RST"], "#eaffea")
pR = panel(1000, 470, "P03  Oeil droit - GC9A01 1,28\"", ["Teyleten 7 broches, 240x240 rond"],
           ["3V3", "GND", "SCK", "MOSI", "DC", "CS_R", "RST"], "#eaffea")
pM = panel(1000, 830, "P04  Bouche - ST7789 1,47\"", ["MakerCircuit 8 broches, 172x320", "posee a l'horizontale"],
           ["3V3", "GND", "SCK", "MOSI", "DC", "CS_M", "RST", "BLK"], "#ffeaf5")
# head-side bus rails from connectors to panels
rail_x = {"3V3": 720, "GND": 735, "SCK": 750, "MOSI": 765, "DC": 780, "RST": 795, "CS_L": 830, "CS_R": 850, "CS_M": 870, "BLK": 890}
for sig, rx in rail_x.items():
    c = COL[sig]
    ys = [conn_y[sig]]
    targets = []
    for p, px in ((pL, 1000), (pR, 1000), (pM, 1000)):
        if sig in p: targets.append((px, p[sig])); ys.append(p[sig])
    d.line((cx0 + 190, conn_y[sig], rx, conn_y[sig]), fill=c, width=4)
    d.line((rx, min(ys), rx, max(ys)), fill=c, width=4)
    for px, py in targets:
        d.line((rx, py, px, py), fill=c, width=3)
        d.ellipse((rx - 5, py - 5, rx + 5, py + 5), fill=c)

# table
tx, ty = 40, 1290
d.text((tx, ty - 40), "Tableau des broches", font=FB, fill="black")
rows = [("Signal", "GPIO S3", "Cou", "P02 oeil G", "P03 oeil D", "P04 bouche", "Note"),
        ("3V3", "3V3", "A2", "VCC", "VCC", "VCC", "3,3 V seulement (bouche: 3,3 V max)"),
        ("GND", "GND", "A1+B1", "GND", "GND", "GND", "2 masses dans le cou (retour SPI)"),
        ("SCK", "12", "B3", "SCL", "SCL", "SCL", "partage, 10 MHz par defaut (20 MHz en option)"),
        ("MOSI", "11", "B4", "SDA", "SDA", "SDA", "partage (pas de MISO)"),
        ("DC", "9", "B6", "DC", "DC", "DC", "partage"),
        ("RST", "17", "A5", "RST", "RST", "RES", "partage: 1 impulsion puis init 1 par 1"),
        ("CS oeil G", "10", "B5", "CS", "-", "-", ""),
        ("CS oeil D", "13", "A3", "-", "CS", "-", ""),
        ("CS bouche", "14", "A4", "-", "-", "CS", ""),
        ("BLK bouche", "18", "A6", "-", "-", "BLK", "PWM 20 kHz, 85 % en veille"),
        ("BLK yeux", "aucun", "-", "(pas de broche)", "(pas de broche)", "-", "7 broches: retro toujours allume")]
cw = [150, 120, 90, 170, 170, 150, 500]
for r, row in enumerate(rows):
    x = tx; y = ty + r * 34
    if r == 0: d.rectangle((tx, y - 4, tx + sum(cw), y + 28), fill="#ddd")
    for c, cell in enumerate(row):
        d.text((x + 6, y), cell, font=FB if r == 0 else FS, fill="black"); x += cw[c]
    d.line((tx, y + 30, tx + sum(cw), y + 30), fill="#bbb", width=1)
d.text((tx, ty + len(rows) * 34 + 10), "Hors visage, inchanges: servos 4/5/6, LED ventre 41/42/47. Reserves: I2S 15/16/21, radar 2. Libres: 7 (BLK yeux si modules 8 broches), 8.", font=FS, fill="#333")
d.text((tx, ty + len(rows) * 34 + 34), "A verifier au pied a coulisse / sur la serigraphie: ordre reel des broches de chaque module avant de souder.", font=FS, fill="#a00")
out = os.path.join(HERE, "cablage-face15.png")
im.save(out); print("wrote", out)
