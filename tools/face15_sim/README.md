# face15_sim — host preview of the Elon Man 1.5 LCD face

Builds the real `face_anim.h` + `face_draw.h` on a PC against a stub canvas and renders every mood to one PNG. Also counts drawing outside the canvas (clip) and eye pixels outside the round glass.

```bash
sh tools/face15_sim/build.sh /tmp/face15_sim            # CXX="python3 -m ziglang c++" if no g++
python3 tools/face15_sim/render.py /tmp/face15_sim hardware/face15/apercu-humeurs.png
```

It's a preview of the shapes only. Real panel colours, gamma and speed differ.
