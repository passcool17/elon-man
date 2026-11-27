# Câblage du visage OLED — Elon Man

26 novembre 2026, 7 h 26 (heure de Toronto, UTC-5).
**Mis à jour 7 h 38**, notes finales print-v2 (Impression 3D, via Chef 7 h 37).

Décision finale de Pascal : **3 OLED ELEGOO 0,96 po SSD1306 I2C 4 broches** (GND, VCC, SCL, SDA) — 2 yeux + 1 bouche. Le 4e module (celui du kit de départ) est une **rechange**. Le mode firmware par défaut est `FACE_OLED3`. `FACE_OLED4` (bouche double 256×64) et `FACE_GC9A01` restent disponibles dans `firmware/elonman_body/config.h`.

Carte : ESP32-S3 DevKit N16R8 (DORHEA). Alimentation des écrans : **3,3 V seulement**, pas 5 V. Masse commune avec la carte. Les modules ont déjà des résistances de rappel I2C (typiquement 4,7 kΩ) : deux modules sur I2C0 les mettent en parallèle (~2,4 kΩ), c’est correct à 400 kHz. Courant typique 20–30 mA par dalle, un peu plus en blanc plein : **≈ 60–120 mA** pour les trois, dans la capacité du régulateur 3,3 V du DevKit. Ne jamais alimenter les servos par ce 3,3 V (servos GPIO 4 / 5 / 6, rail 5 V à part).

Fréquence I2C par défaut : **400 kHz** (`OLED_I2C_HZ`). Une trame 128×64 ≈ 25 ms ; les trois dalles l’une après l’autre tiennent dans le tick d’animation de 140 ms.

## Table — FACE_OLED3 (défaut)

| Écran | Bus | SDA | SCL | Adresse 7 bits | Pont d’adresse au dos |
|---|---|---|---|---|---|
| Œil gauche | I2C0 (`Wire`) | GPIO **13** | GPIO **14** | **0x3C** | Aucun. Laisser le défaut 0x78 (SA0 bas). |
| Œil droit | I2C0 (`Wire`) | GPIO **13** | GPIO **14** | **0x3D** | **Oui : déplacer la résistance 0 Ω du pad 0x78 vers le pad 0x7A** (SA0 haut). Un seul œil, pas les deux. |
| Bouche | I2C1 (`Wire1`) | GPIO **17** | GPIO **18** | **0x3C** | **Aucun.** La bouche est seule sur I2C1, elle reste à 0x3C. |

VCC de chaque module → **3V3**. GND → **GND**. Broches à éviter : 0 / 3 / 45 / 46 (strapping), 35–37 (PSRAM octal N16R8), 19–20 (USB natif), 43–44 (UART0), 4 / 5 / 6 (servos). Les anciennes broches GC9A01 (7–12) restent libres.

Ce plan à **deux bus I2C** répond à la contrainte print-v2 : un SSD1306 n’a que 0x3C et 0x3D, donc **trois dalles ne tiennent pas sur un seul bus**. Un multiplexeur TCA9548A n’est **pas** nécessaire.

## Rotation firmware (print-v2, tous en paysage)

Constantes dans `config.h` : `OLED_ROT_EYE_L`, `OLED_ROT_EYE_R`, `OLED_ROT_MOUTH` (valeurs Adafruit `setRotation`).

| Écran | Broches (montage) | `setRotation` |
|---|---|---|
| Œil gauche | **en haut** | **0** |
| Œil droit | **en haut** | **0** |
| Bouche | **en bas** (module à l’envers) | **2** (180°) |

On dessine ensuite comme si (0, 0) était en haut à gauche du visage vu de face : le pilote tourne le tampon. Les formes de la bouche et l’orientation des yeux restent droites. print-v2 demande encore de **confirmer sur un module réel** ; si un écran est à l’envers, changer seulement la constante correspondante, sans retoucher le dessin.

## Fenêtres print-v2 (pixels, 27 nov 08:27)

Le firmware remplit les fenêtres, avec une marge intérieure d’environ 2 px. Détail des boîtes par humeur : [`oled3-mood-boxes.md`](oled3-mood-boxes.md). Aperçu : [`preview-oled3-windows.png`](preview-oled3-windows.png).

| Panneau | Fenêtre (x, y, w, h) | Dessin typique | Centre |
|---|---|---|---|
| Yeux (rot 0) | (10, 9, 108, 46) | ovale **104 × 42**, iris 12 (listen 15) | (64, 32) = centre AA |
| Bouche (rot 2) | (14, 10, 100, 26) | largeur **96**, hauteur 8–22 selon l’humeur | (64, **23**) — décalé de 1,60 mm vers les yeux, pas le centre du panneau |


## Jeu 0,1 mm et Kapton

Entre le **bord bas du PCB des yeux** et le **verre de la bouche**, le jeu nominal est de **0,1 mm** (enveloppes des composants du dos comprises). C’est serré. **Coller un ruban Kapton sur le bord bas de chaque PCB d’œil**, pour éviter un court-circuit. Ne pas épaissir plus que nécessaire.

## Fils de la bouche (sinon ça touche le cou)

Les barrettes des yeux, en haut, acceptent un Dupont droit de 17 mm, comme en v1.

La barrette de la **bouche** est en bas, vers le cou. Un Dupont droit de 8 mm laisse un jeu mini d’environ 1,29 mm (nod +12°, roulis −10°). Un plot droit de **≥ 10 mm touche le cou**. Donc :

- **souder les fils directement**, ou
- utiliser un **connecteur coudé 90°**, avec un stub droit d’au plus **8 mm**.

Les pastilles au dos sont souvent marquées **0x78** (= 0x3C) et **0x7A** (= 0x3D), d’après le wiki ELEGOO (SA0). Vérifier le marquage avant de déplacer la résistance. Si un écran reste noir ou décalé de 2 colonnes, c’est parfois un SH1106 : on change le constructeur dans `face.h`, les adresses restent les mêmes.

## Option FACE_OLED4 (rechange seulement)

Si on reprend le 4e écran pour une bouche large, I2C1 porte alors bouche gauche 0x3C **et** bouche droite 0x3D : il faut un **deuxième** pont 0x78 → 0x7A, sur une des deux demi-bouches. Les deux demi-bouches utilisent aussi `setRotation(2)` (broches en bas) ; le firmware tourne chaque moitié de 180° au moment de la copie, pour que le joint reste au milieu. Ce n’est plus le plan retenu.

## Encombrement print-v2

Dans `hardware/print-v2`, la variante **3 OLED** (option B) place les yeux à **±14,3 mm**, soit un **entraxe de 28,6 mm** (`EYE_X_B` dans `scripts/elonman_v2.py` ; `eye_spacing: 28.6` dans `renders/comparaison/build/trois-oled/renders/assets/oled_layout.json` ; `eye_centre_spacing_mm: 28.6` dans `renders/comparaison/dimensions.json`). **Aucun conflit avec la cote 28,6 mm indiquée par Chef.** Les fichiers d’impression n’ont pas été modifiés ici. Le README de comparaison dit encore que le choix de l’option B est « en attente » : c’est un texte périmé, pas une cote différente.

Le cache retenu est celui à **3 fenêtres**. La variante 4 OLED est archivée dans `hardware/print-v2/variants/bouche-large-4-oled/`. Le README officiel print-v2 (`hardware/print-v2/README.md`, décision 7 h 26) confirme l’entraxe **28,6 mm** et le visage 3 OLED. Les fichiers d’impression n’ont pas été modifiés ici.

Le README de `renders/comparaison/` peut encore dire que l’option B est « en attente » : texte périmé, pas une cote différente.
