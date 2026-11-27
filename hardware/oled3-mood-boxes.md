# FACE_OLED3 — boîtes pixels par humeur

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
| neutral | (12, 11, 104, 42) | (12, 11, 104, 42) | (16, 19, 96, 8) | (16, 19, 96, 8) | ovale 104×42, iris 12 ; bouche 96×8 |
| listen | (12, 11, 104, 42) | (12, 11, 104, 42) | (16, 17, 96, 12) | (16, 17, 96, 12) | même ovale 104×42, iris 15 |
| think | (12, 11, 104, 42) | (12, 11, 104, 42) | (24, 15, 81, 17) | (24, 15, 77, 17) | iris lookY=−6 ; points = union r=8 |
| talk | (12, 11, 104, 42) | (12, 11, 104, 42) | (16, 13, 96, 20) | (16, 13, 96, 20) | cadre max h=20 ; voir Animation |
| happy | (14, 16, 101, 27) | (14, 16, 101, 27) | (16, 13, 96, 20) | (17, 13, 95, 21) |  |
| alert | (12, 11, 104, 42) | (10, 9, 108, 46) | (16, 12, 96, 22) | (14, 10, 100, 26) ; feature noir (16, 12, 96, 22) | fenêtre entière allumée ; œil trait noir (12, 11, 104, 42) |
| sleep | (12, 29, 104, 6) | (12, 29, 104, 6) | (16, 15, 96, 17) | (16, 15, 96, 17) | ligne d’œil 104×6 + Z et lèvres |

## Animation

- **talk** : 4 hauteurs, `h = 8 + (frame % 4) * 4` → frame 0: h=8, box (16, 19, 96, 8), frame 1: h=12, box (16, 17, 96, 12), frame 2: h=16, box (16, 15, 96, 16), frame 3: h=20, box (16, 13, 96, 20). La boîte ci-dessus est le cadre max (h=20). Largeur toujours 96, cx=64, cy=23.
- **think** : 3 points à (32, 23), (64, 23), (96, 23) ; un point a r=8, les deux autres r=4, cycle 280 ms. La boîte glyph est l’union (r=8 sur les 3 positions). Iris des yeux décalée de **lookY = −6** (vers le haut), l’ovale reste centré (64, 32).
- **blink** (idle / listen / happy, phases 1 et 3) : fente d’œil (12, 26, 104, 12), rotation 0. Pas un mood à part.
- **alert** : on n’utilise pas `invertDisplay` sur tout le panneau (fuite de lumière hors fenêtre / PETG). Fond blanc seulement dans la fenêtre, traits noirs.

## Tailles ouvertes (rappel vs ancien)

| | Avant | Maintenant (dessin, marge 2 px) | Fenêtre |
|---|---|---|---|
| Œil (ew × eh) | 40 × 28 (listen 44 × 36) | **104 × 42** (iris 12, listen 15 ; blink 104 × 12) | 108 × 46 |
| Bouche largeur | 44–56 | **96** (alert haut. 22, talk max 20, listen 12, neutre 8) | 100 × 26 |

Aperçu : `hardware/preview-oled3-windows.png`.
