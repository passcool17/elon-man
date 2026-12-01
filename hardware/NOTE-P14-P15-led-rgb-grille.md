# Elon Man — addendum au plan numéroté print-v3 : P14 et P15 (DEL RGB grille)

Date : 1er décembre 2026 (America/Toronto).  
Go de Pascal, 15 h 45 : « go 2 DEL RGB derrière la grille d'Elon ».  
Pour : Impression 3D (groupe Entité / Elon). **Ne pas modifier P01–P13.** Aucune pièce approuvée ne bouge. P14 et P15 sont des pièces **nouvelles**, à ajouter après P13.

Source géométrie P01 (print-v3, `scripts/elonman_v3.py`, non mesurée sur pièce imprimée) :

- Grille HP : ellipse **44 × 27 mm** (`GRILLE_A=22`, `GRILLE_B=13.5`), **11 fentes** verticales 2.0 mm, pas 3.6 mm, centre monde **x = 0, z = 145**.
- Paroi avant : `Y_FO = -40`, `WALL = 2.4` donc `Y_FI = -37.6`, collerette HP `COLLAR_T = 2.0` (face intérieure de la collerette à **y = -35.6**).
- HP XINGQUAN 70 × 30 × 15 : le haut-parleur est **collé contre cette collerette**. Il n’y a **pas** de cavité de 5 mm juste derrière les fentes : le cône occupe toute la largeur de la grille (membrane 38 × 27, cadre 70 × 30, plus large que l’ellipse 44 × 27).

## P14 — support 2× DEL RGB 5 mm (nouveau)

Deux DEL 5 mm du kit ELEGOO EL-KIT-032, **une à gauche et une à droite du HP**, à hauteur du centre de la grille, qui lavent les fentes depuis les côtés. Pas dans l’ouverture de la grille (ça coincerait le HP et ça étoufferait le son).

Proposition de cotes (à caler sur le modèle, sans toucher P01) :

| Cote | Valeur proposée | Pourquoi |
|---|---|---|
| Centres des DEL | **x = ±40 mm, z = 145 mm** | Juste à l’extérieur du cadre HP (±35 mm), à la hauteur du centre de grille. Entraxe **80 mm**. On peut serrer jusqu’à x = ±36 mm si ça passe sans frotter le HP. |
| Axe optique | vers l’avant (−Y), légèrement incliné vers le centre de la grille | La lumière entre par les fentes latérales. |
| Dôme / paroi intérieure | dôme à **2–4 mm derrière Y_FI** (vers l’intérieur), pas dans le volume 15 mm du HP | Diffusion courte, sans déplacer le HP. |
| Trous de clip | **Ø 5.1 mm** (corps 5 mm) | Épaulement optionnel Ø 6.0 × 1.0 mm pour la collerette typique d’une 5 mm. |
| Fixation | clip / encastrement sur les **bords de la collerette existante**, ou un petit étrier PETG visé/collé **sans percer la façade** | P01 reste identique. Colle chaude acceptable pour un proto. |
| Fils | 4 conducteurs par DEL (commun + R/G/B), le long de la façade intérieure, vers le socle / ESP32, comme les fils MAX / radar | Commun des deux DEL reliés ensemble (GND si cathode commune). |

Le support peut être une seule pièce en U qui enjambe le HP (sans le toucher) avec deux portées gauche/droite, ou deux clips identiques. PETG noir (A3) irait avec le reste de la mécanique ; le PLA rouge n’est pas nécessaire.

**Ne pas mettre de plaque dans les fentes** : ça fermerait la surface ouverte (~59 % de la membrane) et ça changerait l’acoustique.

## P15 — capots / réflecteurs optionnels (nouveau, pas un diffuseur de grille)

Deux petits capots blancs PLA (ou un seul si P14 les intègre) autour de chaque DEL, ouverts vers la grille, pour renvoyer la lumière vers les fentes au lieu de l’intérieur du corps. Pièce optionnelle, à n’imprimer que si le halo est trop faible ou trop latéral.

## Ce qui est faible / non testé (pour le modèle)

- Il n’y a pas de place « derrière les fentes » : le halo sera **plus fort sur les côtés** de la grille qu’au centre. C’est le compromis pour ne pas bouger P01 ni le HP.
- Jeu sous le HP (bas du HP z ≈ 130, haut du radôme LD2410C z ≈ 119) ≈ **11 mm** : trop juste pour y loger une 5 mm proprement, et trop bas par rapport à l’ellipse (z 131.5–158.5). Ne pas y mettre les DEL.
- Cotes HP / collerette **non mesurées** sur une pièce réelle (print-v3 pas encore imprimée).
- Aucun STL P14/P15 dans ce dépôt pour l’instant : cotes et besoin seulement.

Câblage, résistances, cathode/anode à vérifier : `docs/03-wiring.md`. Firmware : GPIO 41 / 42 / 47, compile seulement, pas de flash.
