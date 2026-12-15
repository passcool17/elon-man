#!/usr/bin/env python3
"""Run the host sim through every mood and make a contact sheet PNG.
Usage: render.py <sim binary> <out.png>   (needs Pillow)"""
import os, subprocess, sys, tempfile
from PIL import Image, ImageDraw
sim, outpng = sys.argv[1], sys.argv[2]
script = """M 0 idle
F 1600 idle
F 2300 idle_b
M 2400 listen
F 3200 listen
M 3300 think
F 4200 think
M 4300 think job
F 5200 think_job
M 5300 talk
E 5400 0 40 0,30,80,95,60,20,70,99,40,10,0 50,40,60,80,30,50,90,20,50,50,50
F 5520 talk_env
F 6400 talk_fallback
M 7000 happy
F 7800 happy
M 7900 alert
F 8500 alert
M 8600 error
F 8900 error_x
F 10500 error
M 10600 sleep
F 11600 sleep
"""
tmp = tempfile.mkdtemp()
res = subprocess.run([sim, tmp], input=script, capture_output=True, text=True, check=True)
print(res.stdout.strip())
def load(p, w, h):
    raw = open(p, "rb").read(); im = Image.new("RGB", (w, h)); px = im.load()
    for i in range(w * h):
        c = raw[2*i] | (raw[2*i+1] << 8)
        px[i % w, i // w] = (((c >> 11) & 31) * 255 // 31, ((c >> 5) & 63) * 255 // 63, (c & 31) * 255 // 31)
    return im
names = [l.split()[0] for l in res.stdout.splitlines() if l and not l.startswith("TOTAL")]
cols = 2
cell_w, cell_h = 240*2 + 20 + 320 + 20, 250
rows = (len(names) + cols - 1) // cols
sheet = Image.new("RGB", (cell_w * cols + 10, cell_h * rows + 10), (60, 60, 60))
d = ImageDraw.Draw(sheet)
mask = Image.new("L", (240, 240), 0); ImageDraw.Draw(mask).ellipse((0, 0, 239, 239), fill=255)
for k, n in enumerate(names):
    x0 = 10 + (k % cols) * cell_w; y = 10 + (k // cols) * cell_h
    for j, side in enumerate("LR"):
        im = load(os.path.join(tmp, n + "_" + side + ".565"), 240, 240)
        bg = Image.new("RGB", (240, 240), (60, 60, 60)); bg.paste(im, (0, 0), mask)
        sheet.paste(bg, (x0 + j * 245, y))
    sheet.paste(load(os.path.join(tmp, n + "_M.565"), 320, 172), (x0 + 495, y + 34))
    d.text((x0 + 495, y + 8), n, fill=(255, 255, 255))
sheet.save(outpng)
print("wrote", outpng)
