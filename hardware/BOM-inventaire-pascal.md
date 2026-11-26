# Elon Man — inventaire Pascal vs BOM (tête BUDGET, visage OLED3)

25 novembre 2026, ~13 h 45 (heure de Toronto, UTC-5).
**Mis à jour vers 13 h 50**, après la photo de Pascal (13 h 38) : les 3 OLED du paquet du 20 nov. sont confirmés. Le plan **FACE_OLED3** était alors verrouillé.
**Mis à jour le 26 nov. 2026 vers 6 h 10** (heure de Toronto, UTC-5) : Pascal (via Chef, 6 h 00) dit avoir **4** OLED ELEGOO 0,96 po. **Écart de compte : ne pas le tenir pour acquis.** Le firmware a un mode **FACE_OLED4** (défaut) ; revenir à `FACE_OLED3` s’il n’y a que 3 modules.
**Mis à jour le 26 nov. 2026, 7 h 26** (heure de Toronto, UTC-5) : décision **finale** de Pascal : visage = **3 OLED** (2 yeux + 1 bouche). Le 4e (kit de départ) est une **rechange**. Défaut firmware : `FACE_OLED3`. `FACE_OLED4` reste une option.

Comparaison du [BOM.csv](BOM.csv) et de `docs/01-parts.md` avec l’inventaire connu de Pascal. **Rien n’a été acheté. Aucune carte de commande.** Prix Amazon.ca **revérifiés le 25 nov. 2026 vers 13 h 50**.

Tête retenue : **BUDGET**, visage = **3× OLED ELEGOO 0,96 po SSD1306 I2C 4 broches** (2 yeux + 1 bouche), sur une ESP32-S3 DevKit. Le 4e module est une rechange (`FACE_OLED4` optionnel). L’écran rond GC9A01 1,28 po est **retiré de la liste d’achat**. La passerelle tourne sur le **PC Ubuntu** (`pascoul-pc-rtx2070`), pas sur un Mac : le hub USB « un seul câble vers le Mac » est facultatif.

Prix **avant taxes**. En Ontario, ajouter la TVH 13 %. Les prix Prime exclusifs sont indiqués. Livraison et stock à reconfirmer dans le compte Prime de Pascal (le navigateur de la box n’est pas à son adresse).

---

## 0. Firmware (branche `bot/oled-triple-face`, plan verrouillé)

Le dépôt compile, par défaut, **FACE_OLED3** (trois SSD1306 I2C). `FACE_OLED4` (quatre dalles, bouche double) et `FACE_GC9A01` restent des options dans `config.h`. L’API (`faceBegin`, `faceSet`, `faceTick`, `faceMoodName`) et les 7 humeurs sont inchangées. Câblage : [FACE-OLED-cablage.md](FACE-OLED-cablage.md). **Compilé, pas flashé. Commit local seulement, pas poussé.**

| Élément | Détail | Source |
|---|---|---|
| Pilote par défaut | `Adafruit_SSD1306` + `Adafruit_GFX` (I2C, 128×64) | `firmware/elonman_body/face.h` |
| Bus (défaut OLED3) | I2C0 (`Wire`) : œil G 0x3C + œil D 0x3D ; I2C1 (`Wire1`) : bouche 0x3C seulement | `config.h`, [FACE-OLED-cablage.md](FACE-OLED-cablage.md) |
| Broches OLED | I2C0 SDA **13** SCL **14** ; I2C1 SDA **17** SCL **18** ; 400 kHz | `config.h` |
| Broches servos | pan **GPIO 4**, gauche **5**, droite **6** | `config.h`, `docs/03-wiring.md` |
| Broches GC9A01 (inutilisées) | SCK **12**, MOSI **11**, CS **10**, DC **9**, RST **8**, BL **7** — laissées libres | `config.h` |
| Carte | ESP32-S3, **USB CDC On Boot : Enabled** | `docs/04-firmware.md` |
| Compilation | `arduino-cli`, FQBN `esp32:esp32:esp32s3:CDCOnBoot=cdc`, ESP32 core 3.3.12 | 26 nov. 2026, ~7 h 30, défaut FACE_OLED3 + option FACE_OLED4 |
| Résultat | **PASS** les deux. Défaut FACE_OLED3 : 364 697 octets (27 %) flash, 24 848 octets (7 %) RAM. Option FACE_OLED4 : 366 049 octets (27 %) flash, 24 968 octets (7 %) RAM. Aucun flash. | 26 nov. 7 h 28 |
| FW_VERSION | `0.1.3-oled3` | `config.h` |

### Visage OLED — écart de compte (ne pas l’assumer)

| Source | Compte | Détail |
|---|---|---|
| Achat Amazon, 20 nov. 2026 | **3** | Paquet ELEGOO 0,96 po SSD1306 I2C 4 broches (GND VCC SCL SDA). |
| Photo Pascal, 25 nov. 13 h 38 | **3** | Même paquet, confirmé. Plan FACE_OLED3 alors verrouillé. |
| Notes antérieures (16 nov., mallette) | « 4 déjà en stock » / « 1 + un paquet de 3 » | Possible 4e module plus ancien, **jamais photographié dans ce fil**. |
| Pascal via Chef, 26 nov. 6 h 00 | **4** | « il a 4 ELEGOO 0,96 po ». **Pas encore recoupé** avec une photo ou un lieu. |

Les 3 (ou 4) vont à Elon Man. La mallette n’en a besoin d’aucun (chrono = TM1637). PCB typique 27×27 mm, zone active ≈ 22×11 mm. **SPI exclu** : ce sont des modules I2C 4 broches.

**Pont d’adresse (sources réelles).** Le wiki ELEGOO (I2C OLED) : l’adresse dépend de SA0. SA0 bas = 0x3C (écriture 8 bits 0x78, défaut ~90 % des modules 0,96 po) ; SA0 haut = 0x3D (0x7A). « Most modules reserve the SA0 solder pad. Shorting this pad switches the I2C address. » Les pastilles au dos sont souvent marquées 0x78 / 0x7A (résistance 0 Ω à déplacer). Pascal doit vérifier les 4 dos. S’il manque le pont sur un module, on ne peut pas mettre deux dalles sur le même bus sans mux.

**FACE_OLED4, sans achat et sans mux** (si les 4 modules et 2 ponts sont là) : I2C0 SDA 13 / SCL 14 = œil G 0x3C + œil D 0x3D ; I2C1 SDA 17 / SCL 18 = bouche G 0x3C + bouche D 0x3D. Deux modules à restrapper (un œil, une demi-bouche). Mêmes broches, servos 4/5/6 inchangés. Alim. **3,3 V** seulement. Courant typique 20–30 mA par dalle, plus en blanc plein : **≈ 80–160 mA** pour quatre, dans la capacité du régulateur 3,3 V du DevKit. Rappel I2C : deux modules par bus, pull-ups en parallèle ~2,4 kΩ, correct à 400 kHz.

**Cadence.** Une trame 128×64 = 1 Ko ≈ 25 ms à 400 kHz. Deux dalles par bus ~50 ms. Les deux bus écrits l’un après l’autre : **~100 ms, ≈ 10 im/s**, assez pour le tick d’animation de 140 ms. En parallèle (deux tâches, un bus chacun) : ~50 ms, ≈ 20 im/s. 800 kHz / 1 MHz est possible sur un faisceau court, non garanti sur ces modules (SSD1306 I2C officiel souvent 400 kHz). Tampons : 4×1 Ko + toile bouche 2 Ko sur le tas, négligeable sur le S3 N16R8.

**Encombrement, trou 62 mm.** Deux PCB bouche côte à côte = 54 mm de large, ça passe dans le cercle, mais la zone active fait 22 mm : **joint visible d’environ 5 mm** entre les deux demi-bouches si les circuits se touchent. Impression 3D devra un **cache à 4 fenêtres**, plus le cache à 3 fenêtres déjà signalé. Ne pas les relancer ici : juste le noter. Headers vers l’extérieur (yeux haut / côtés, bouches bas). Si le 4e module n’existe pas, rester sur FACE_OLED3 et le cache à 3 fenêtres.

Câblage à éviter inchangé : 0/3/45/46, 35–37, 19–20, 43–44, et 4/5/6 (servos).

---

## 1. Tableau inventaire (chaque ligne du BOM)

Légende : **HAVE** = déjà en main et libre pour ce projet ; **PARTIAL** = en partie, ou en conflit d’affectation ; **NEED** = à acheter.

| Groupe | Pièce BOM | Qté | Statut | Source / note |
|---|---|---|---|---|
| head | Écran rond 2,1 po + ESP32-S3 intégré | 1 | — | *Non retenu* (option « big face »). |
| head | **BUDGET : ESP32-S3 DevKit** | 1 | **PARTIAL** | **3× DORHEA ESP32-S3 N16R8** libérées de RuView. 2 cartes prévues pour la mallette (option A) ; **la 3e est en réserve** et peut aller à Elon Man. Les autres ESP32 sont pris (APRS, wifi-radar, CYD mallette). **Conflit à confirmer** : voir §3. |
| head | **Visage : 3× OLED ELEGOO 0,96 po SSD1306 I2C** + 1 rechange | 4 en stock, **3 sur le visage** | **HAVE** (décision 7 h 26) | Paquet de 3 (20 nov.) + 1 du kit de départ (confirmé 6 h 17). Visage = 2 yeux + 1 bouche (`FACE_OLED3`). Le 4e est une rechange (`FACE_OLED4` optionnel). GC9A01 **retiré**. |
| head | Petite webcam USB 1080p | 1 | **NEED** | Aucune webcam USB libre documentée. À sortir du boîtier pour le logement de la tête. |
| neck | Servo MG996R (pan) | 1 | **NEED** | Les SG90 restent à la mallette. Pas un remplaçant. |
| neck | Servo micro MG90S métal (tiges nod/tilt) | 2 | **NEED** | Pas de MG90S en stock. |
| neck | Tige acier ou laiton 2 mm, 100 mm | 2 | **NEED** | Rien d’en stock pour ce rôle. |
| neck | Chappe / rotule M2 (ball link) | 4 | **NEED** | Aucune mention en inventaire. |
| neck | Roulement 608 | 1 | **NEED** | Aucune mention en inventaire. |
| voice | Haut-parleur-micro USB avec annulation d’écho | 1 | **NEED** | Les HP de la mallette ne sont pas un speakerphone USB. |
| power | Alim. 5 V 4 A (jack ou bornier) | 1 | **NEED** | Les LM2596 3 A ne remplacent pas un bloc 4 A pour les pics des 3 servos. Ne pas alimenter les servos par l’USB de la carte. |
| power | Condensateur 1000 µF, 10 V ou plus | 1 | **NEED** | Aucun pack en stock documenté. |
| power | Hub USB alimenté 4 ports | 1 | **PARTIAL** (facultatif) | Inutile si le PC Ubuntu a 3 ports alimentés (carte + caméra + speakerphone). |
| power | Fils Dupont + plaque d’essai + gaine thermo | 1 | **PARTIAL** | Fil silicone : **HAVE**. Dupont probable, non confirmé. Plaque d’essai : non vue. |
| print | PLA ou PETG rouge, 350 g | 1 bobine | **NEED** | AMS : blanc, vert, orange seulement. |
| print | PLA noir, 120 g | 1 bobine | **NEED** | Pas de noir documenté dans l’AMS. |
| print | PLA or ou jaune, 20 g | 1 | **PARTIAL** | Chevrons possibles en orange (déjà en AMS). |
| print | PETG n’importe quelle couleur, 60 g | 1 bobine | **NEED** | Joug et supports de servos. |
| fasteners | Kit vis M2 + M3 et inserts thermofusibles M3 | 1 | **HAVE** (commandé 25 nov., partagé mallette) | LuKaiSen M2–M5 + inserts M3 déjà commandés pour la mallette le 25 nov. 2026, stock partagé. Le kit M6 BESITU **ne les remplace pas**. |
| fasteners | Kit BESITU M6, 510 pces, tête bombée hex, acier 12.9 zingué noir | 1 | **HAVE** (26 nov., 6 h 43) | M6×10 22, M6×12 20, M6×14 18, M6×16 16, M6×20 15, M6×25 13, M6×30 12, M6×35 10, écrous 128, rondelles plates 128, Grower 128. Voir mise à jour 6 h 43. **Aucun achat retiré.** |
| print (nouveau) | Cache / bague de visage à **3 fenêtres** | 1 | **NEED** (impression, pas un achat) | print-v2 variante 3 OLED, yeux entraxe **28,6 mm** (option B, confirmé dans les fichiers, aucun conflit). La bague ronde GC9A01 n’est plus le visage retenu. |

Outils déjà là (hors BOM) : Bambu P1S Combo + AMS, pied à coulisse Kynup, Pascal est électronicien.

---

## 2. À acheter (NEED seulement) — Amazon.ca, Prime de préférence

Prix relus le 25 nov. 2026 vers 13 h 50 (heure de Toronto, UTC-5). Une ligne = la proposition retenue.

**Retiré :** écran Waveshare GC9A01 [B08V5538C6](https://www.amazon.ca/dp/B08V5538C6) (32,99 $) et l’alternative CANADUINO. Pas de multiplexeur TCA9548A.

**Remplacé aujourd’hui (meilleures pages Prime / avis) :**

- Alim. 5 V 4 A : l’ancien Dpofirs [B0DL5P1V1D](https://www.amazon.ca/dp/B0DL5P1V1D) (12,22 $, **0 avis**) est remplacé par **Arkare** (15,99 $, 4,1★ / 66, Amazon’s Choice, expédié par Amazon).
- Tiges 2 mm : l’ancien uxcell [B098KDK2H6](https://www.amazon.ca/dp/B098KDK2H6) (10,09 $, **sans avis**) est remplacé par **MECCANIXITY** 8× 2×100 mm (10,79 $, 4,4★ / 102, Amazon’s Choice, longueur déjà à 100 mm).

| # | Pièce | Proposition | Lien | Prix CA$ | Notes | Avis | Prime / envoi |
|---|---|---|---|---|---|---|---|
| 1 | Webcam USB 1080p | Logitech Brio 101 | [B0BXGFFSL1](https://www.amazon.ca/dp/B0BXGFFSL1) | **34,99** | Vendue et expédiée par Amazon.ca. **À sortir du boîtier.** La box a vu 4,30 $ de livraison (session sans Prime) : le compte Prime de Pascal devrait l’annuler, à confirmer au panier. | 4,4★ / **8 199** | Expédié / vendu par Amazon.ca |
| 2 | MG996R | Miuzei, **paquet de 2** (1 + rechange) | [B0BZ4QMSM2](https://www.amazon.ca/dp/B0BZ4QMSM2) | **22,99** | Métal, 15,2 kg·cm @ 6 V. Amazon’s Choice. | 4,4★ / **167** | Expédié par Amazon, vendu par Miuzeipro |
| 3 | MG90S métal ×2 | Miuzei, **paquet de 4** | [B0CP98TZJ2](https://www.amazon.ca/dp/B0CP98TZJ2) | **24,99** | 2,0 kg·cm, 180°. Plus d’avertissement de zone sur la page relue. Confirmer quand même l’adresse de Pascal. | 4,5★ / **837** | Expédié par Amazon, vendu par Miuzeipro |
| 4 | Tiges 2 mm × 100 mm | MECCANIXITY, **8** tiges laiton Ø 2 mm × 100 mm | [B0DRPD1DVG](https://www.amazon.ca/dp/B0DRPD1DVG) | **10,79** | Longueur déjà bonne (2 suffisent, 6 de rab). Amazon’s Choice. ~10 en stock au relevé. Les 102 avis peuvent inclure d’autres cotes de la fiche. | 4,4★ / **102** | Expédié par Amazon, vendu par MECCANIXITY |
| 5 | Rotules M2 ×4 | uxcell, **5** chappes métal M2 | [B07Q2WQ1RP](https://www.amazon.ca/dp/B07Q2WQ1RP) | **13,99** | Besoin + 1 de rab. Un avis US : rotule un peu lâche. 4 restantes au relevé. | 4,1★ / **36** | Expédié par Amazon, vendu par Amadeo City |
| 6 | Roulement 608 | E-TING, **20× 608-2RS** (8×22×7 mm) | [B0CWL9JQ2P](https://www.amazon.ca/dp/B0CWL9JQ2P) | **10,99** | 1 suffit ; bon ratio. Amazon’s Choice. | 4,6★ / **132** | Expédié par Amazon, vendu par Magic Red |
| 7 | Speakerphone USB + AEC | EMEET M1A, USB-C/A, Zoom certified | [B09WWYKP42](https://www.amazon.ca/dp/B09WWYKP42) | **53,68** (prix Prime exclusif ; 69,99 $ hors Prime) | Nécessaire au *barge-in*. | 4,4★ / **478** | Expédié par Amazon, vendu par EMEET Direct CA, **prix Prime** |
| 8 | Alim. 5 V 4 A | Arkare, 5 V 4 A, 8 embouts (dont 5,5×2,1 mm et bornier), centre + | [B0F23XPCJ6](https://www.amazon.ca/dp/B0F23XPCJ6) | **15,99** | Amazon’s Choice. Un paragraphe de la fiche écrit « DC 20 V » par erreur : **mesurer 5 V** à vide et sous charge avant les servos. Polarité centre +. | 4,1★ / **66** | Expédié par Amazon, vendu par Arkare-US |
| 9 | Condensateur 1000 µF ≥ 10 V | ALLECIN, **10× 1000 µF 25 V** | [B0CMQC14TZ](https://www.amazon.ca/dp/B0CMQC14TZ) | **12,99** | 1 pour Elon Man, le reste utile (mallette aussi). Amazon’s Choice. | 4,7★ / **145** | Expédié par Amazon, vendu par ALLECIN E.C. CA |
| 10 | PLA rouge ~350 g | ELEGOO PLA RFID 1,75 mm, 1 kg, rouge | [B0FZVFD7KL](https://www.amazon.ca/dp/B0FZVFD7KL) | **20,39** | Le RFID est pour Elegoo Canvas, **pas** l’AMS Bambu : on charge quand même en PLA. Bobine à adapter / rembobiner. | 4,6★ / **1 602** | Expédié par Amazon, vendu par ELEGOO Official CA |
| 11 | PLA noir ~120 g | ELEGOO PLA 1,75 mm, 1 kg, noir | [B0D421Q2Q2](https://www.amazon.ca/dp/B0D421Q2Q2) | **19,99** | Amazon’s Choice. Même note de bobine AMS. | 4,7★ / **4 153** | Expédié par Amazon, vendu par ELEGOO Official CA |
| 12 | PETG ~60 g (joug, supports) | ELEGOO PETG 1,75 mm, 1 kg, noir | [B0D41Y3WWZ](https://www.amazon.ca/dp/B0D41Y3WWZ) | **17,84** (prix Prime exclusif ; 20,99 $ hors Prime) | Fiche : compatible P1S. N’importe quelle couleur suffit. | 4,5★ / **2 397** | Expédié par Amazon, vendu par ELEGOO Official CA, **prix Prime** |
| 13 | Kit vis M2/M3 | LuKaiSen 2404 pces, M2–M5, tête bombée noire 10.9 | [B0FLQGZ9RP](https://www.amazon.ca/dp/B0FLQGZ9RP) | **24,19** (prix Prime exclusif ; 30,24 $ hors Prime) | **Déjà recommandé pour la mallette** le 24 nov. Un seul achat pour les deux projets. | 4,6★ / **1 615** | Expédié par Amazon, vendu par Yuezhong Store, **prix Prime** |
| 14 | Inserts M3 | *Budget Elon Man :* CANIPHA 100 pces laiton | [B0CH32W3W5](https://www.amazon.ca/dp/B0CH32W3W5) | **10,49** | Avis CA utiles. Un avis : plus courts que du M3×4×5 (plutôt ~M3×3×5). | 4,5★ / **98** | Expédié par Amazon, vendu par KXINHUI |
| 14b | *Si achat aussi pour la mallette* | ruthex Voron M3×5×4, 100 pces | [B0CDH36ZMX](https://www.amazon.ca/dp/B0CDH36ZMX) | **32,71** | Cote des plans mallette. Offre principale : vendeur tiers (CA - Best Deals), livr. 30 nov.–2 déc., **pas clairement Prime**. Une offre Fasteners Pro expédiée par Amazon a existé. **Prendre ruthex OU CANIPHA, pas les deux.** | 4,9★ / **220** | Offre 32,71 $ : pas clairement Prime |

### Optionnel (pas dans le total recommandé)

| Pièce | Proposition | Lien | Prix | Note |
|---|---|---|---|---|
| PLA or, 20 g (chevrons) | ELEGOO PLA Silk Gold 1 kg | [B0C8J61SRT](https://www.amazon.ca/dp/B0C8J61SRT) | 27,96 $, 4,8★ / 1 056 (prix antérieur, non relue à 13 h 50) | On peut imprimer les chevrons en **orange déjà en AMS**. |
| Hub USB 4 ports alimenté | — | — | — | Facultatif sur le PC de bureau. |
| Mux I2C TCA9548A | Walfront, 5 pièces | [B0BRYB8DGQ](https://www.amazon.ca/dp/B0BRYB8DGQ) | 11,30 $, 4,0★ / 1 avis | Inutile : un pont d’adresse suffit. Qualité douteuse. |

---

## 3. Conflits et questions ouvertes

1. **ESP32-S3 (conflit mallette).** Pascal a 3 DORHEA N16R8. La mallette réserve **2 cartes** (option A) et garde **la 3e en réserve**. Elon Man peut prendre cette 3e carte si l’option A tient toujours. À confirmer.

2. **Servos SG90.** Ils restent à la mallette (trappes).

3. **Visserie / inserts.** Le kit LuKaiSen + inserts est aussi sur la liste mallette du 24 nov. **Un seul achat pour les deux projets.** CANIPHA suffit à Elon Man ; ruthex M3×5×4 est la cote mallette (offre moins clairement Prime).

4. **Alim. Arkare.** Bien mieux documentée que l’ancienne (0 avis), mais mesurer 5 V et la polarité centre + avant les servos. Un paragraphe de la fiche mentionne 20 V par erreur.

5. **Livraison.** Confirmer dans le compte Prime : Brio 101 (la box a vu 4,30 $), Miuzei MG90S, et le reste, vers l’adresse de Pascal.

6. **Chevrons or.** Premier tirage possible en orange (AMS).

7. **Hub USB.** Inutile si le PC Ubuntu a assez de ports alimentés.

8. **Bobines Elegoo dans l’AMS.** Adaptateur de bobine carton, ou rembobiner sur une bobine Bambu vide.

9. **Nouveau cache de visage.** Décision 7 h 26 : cache à **3 fenêtres**, yeux à **28,6 mm** d’entraxe (print-v2 option B, cote vérifiée). Ne pas imprimer la bague ronde ni la variante 4 fenêtres, sauf si Pascal revient à FACE_OLED4.

10. **4e OLED.** Confirmé (kit de départ). C’est une **rechange**. Un seul pont d’adresse à déplacer : œil droit 0x78 → 0x7A. La bouche reste à 0x3C, sans pont.

---

## 4. Totaux (propositions retenues, avant taxes)

**Panier recommandé** (Brio 101, Miuzei 2× MG996R, Miuzei 4× MG90S, tiges MECCANIXITY, rotules, roulements, EMEET M1A au prix Prime 53,68 $, alim. Arkare 5 V 4 A, condensateurs, 3 filaments Elegoo, LuKaiSen, inserts CANIPHA) :

**294,30 $ CA** avant taxes, soit **≈ 332,56 $ CA** avec TVH 13 % (Ontario).

C’est 32,99 $ de moins que le premier panier avec l’écran rond (322,82 $), et 4,47 $ de plus que le panier intermédiaire 289,83 $ (meilleure alim. et meilleures tiges).

Variantes :

- Si le kit vis + inserts est déjà acheté pour la mallette : retirer 24,19 + 10,49 = **259,62 $** (≈ 293,37 $ taxes incluses).
- Si inserts ruthex (mallette + robot) à la place de CANIPHA : +22,22 $, total **316,52 $** (≈ 357,67 $ taxes incluses). L’offre ruthex à 32,71 $ n’est pas clairement Prime.
- PLA or en option : +27,96 $ (prix non relue à 13 h 50).

Le speakerphone et la webcam pèsent le plus. La tête réutilise une S3 déjà là et les trois OLED déjà là.

---

*Rédigé pour Chef de cabinet / Impression 3D / Pascal. Aucun achat, aucune commande. Firmware compilé sur `bot/oled-triple-face`, non flashé, commit local seulement, non poussé.*


## Mise à jour 25 nov. 2026
- Webcam : Logitech Brio 101 remplacée par EMEET C960 1080P (B07M6Y7355), 28,48 $, **COMMANDÉE par Pascal le 25 nov. 2026**, arrivée prévue vendredi 27 nov. Elle sert aussi de micro (2 micros), avec un champ de 90°.
- Servos nod/tilt : 2 SG90 de Pascal au lieu des 2 MG90S (la mallette passe à 2 trappes depuis le 25 nov. 2026 à 06h28 ; 5 SG90 en tout, 2 vont à la mallette, 2 au robot et 1 en rechange). Le paquet MG90S B0CP98TZJ2 (24,99 $) est retiré du panier ; on le rachète seulement si les SG90 tremblent ou s'usent. Le MG996R pour le pan reste à acheter.
- Visserie : retirer LuKaiSen (24,19 $) et CANIPHA (10,49 $) du panier. Déjà commandés pour la mallette le 25 nov. 2026 : kit LuKaiSen 2404 pces M2–M5, environ 200 inserts M3 (100 avec le fer Preciva et 100 HANGLIFE M3×5×4) et 100 aimants TRYMAG. Ce stock est partagé avec Elon Man.
- **COMMANDÉS par Pascal le 25 nov. 2026, arrivée vendredi 27 nov.** : tiges laiton MECCANIXITY 8 pces (10,79 $), roulements QWORK 20× 608ZZ (9,97 $), rotules uxcell 5 pces 2 mm/M2 (13,99 $), RGBZONE 4× MG996R (27,51 $). Il reste à acheter : alim. 5 V 4 A, condensateurs, filaments et éventuellement un haut-parleur USB.

## Mise à jour 26 nov. 2026, ~6 h 10 (heure de Toronto, UTC-5)

Question Pascal (via Chef, 6 h 00) : 4 OLED, 2 yeux + bouche double 256×64.

- **Verdict :** oui, l’ESP32-S3 N16R8 peut piloter 4 dalles I2C, **sans multiplexeur et sans achat**, en mettant les deux demi-bouches sur I2C1 (0x3C + 0x3D), comme les yeux sur I2C0. Le SPI n’est pas une option (modules 4 broches I2C seulement). Un TCA9548A n’est utile que si un module n’a pas de pastille d’adresse.
- **Écart de compte :** nos dossiers et la photo du 25 nov. disent **3** (paquet du 20 nov.). Pascal dit **4**. Ne pas assumer. FACE_OLED4 est le défaut du firmware ; `FACE_OLED3` reste compilable.
- **Firmware :** `FACE_OLED4` dans `config.h` / `face.h` (toile 256×64 découpée en deux 128×64). Compilé `esp32:esp32:esp32s3:CDCOnBoot=cdc`, **PASS** (366 049 / 24 968). Non flashé, commit local seulement, non poussé.
- **Achat :** aucun pour cette idée.


## Confirmation 26 nov. 2026, 6 h 17 (heure de Toronto)
Pascal confirme : 4 écrans OLED 0,96" (le pack de 3 + 1 venant du kit de départ). FACE_OLED4 reste le mode par défaut. Écart de quantité réglé.

## Mise à jour 26 nov. 2026, 6 h 43 (heure de Toronto, UTC-5)

Pascal possède un **kit BESITU M6, 510 pièces**, tête bombée hexagonale, acier allié **12.9**, zingué noir :

- Vis : M6×10 **22**, M6×12 **20**, M6×14 **18**, M6×16 **16**, M6×20 **15**, M6×25 **13**, M6×30 **12**, M6×35 **10** (126 vis).
- Écrous **128**, rondelles plates **128**, Grower **128**. Total 126+128+128+128 = **510**.

**Aucun composant du plan déplacé. Aucun achat.** Le kit est en stock, partagé mallette / Elon Man.

### Peut-il remplacer un achat prévu ? Non, aucun article du panier ne tombe.

| Article prévu | Verdict |
|---|---|
| LuKaiSen M2–M5 [B0FLQGZ9RP](https://www.amazon.ca/dp/B0FLQGZ9RP) | **Non.** Déjà commandé le 25 nov. pour la mallette, partagé. Les vis de servos, OLED, cornes du joug (trous Ø 2,2 mm) et inserts M3 exigent du **M2/M3**. Une vis M6 (Ø 6 mm, tête beaucoup plus grosse) ne passe pas dans ces trous. |
| Inserts M3 CANIPHA / HANGLIFE / ruthex | **Non.** Un insert M3 et une vis M6 ne vont pas ensemble. Les inserts M3 déjà commandés restent nécessaires. |
| Roulement 608 (E-TING 608-2RS [B0CWL9JQ2P](https://www.amazon.ca/dp/B0CWL9JQ2P) ; QWORK 608ZZ déjà commandé le 25 nov.) | **Pas un axe direct.** Un 608 a un alésage de **8 mm**. Une vis M6 fait **6 mm**. Pour s’en servir d’axe, il faudrait une bague / un manchon imprimé Ø ext. 8 mm / Ø int. 6 mm, ou une vis **M8** (absente de ce kit). Le roulement reste nécessaire ; le M6 ne le remplace pas. |
| Joug / base Elon Man | Le joug a des vis de corne Ø 2,2 (M2) et des trous de bras Ø 3,2 (M3). La lèvre de la base reçoit des **inserts M3** (`docs/02-print.md`). Trop petit pour du M6, et on ne redessine rien. |
| Tiges 2 mm et rotules M2 | Sans rapport avec du M6. |

Usage possible plus tard, **seulement si un nouveau trou est dessiné** (pas maintenant) : boulon de structure dans un bossage PETG épais. Ce n’est dans aucun plan actuel.

**Total Elon Man :** inchangé. Le kit M6 n’enlève aucune ligne encore à acheter (alim. 5 V 4 A, condensateurs, filaments, haut-parleur USB éventuel). LuKaiSen, inserts, tiges, rotules, 608 et MG996R étaient déjà traités dans la mise à jour du 25 nov.

## Décision finale 26 nov. 2026, 7 h 26 (heure de Toronto, UTC-5)

Pascal : visage Elon Man = **3 OLED** (2 yeux + 1 bouche), pas 4. Le 4e reste en **rechange**.

- Firmware : défaut `FACE_KIND FACE_OLED3` (`FW_VERSION` `0.1.3-oled3`). `FACE_OLED4` et `FACE_GC9A01` restent compilables. Câblage : [FACE-OLED-cablage.md](FACE-OLED-cablage.md). Compilations **PASS** : OLED3 364 697 / 24 848 ; OLED4 366 049 / 24 968.
- Pont : **un seul**, sur l’œil droit (0x78 → 0x7A, adresse 0x3D). Œil gauche et bouche restent à 0x3C. I2C0 GPIO 13/14 (yeux), I2C1 GPIO 17/18 (bouche seule).
- print-v2 : entraxe des yeux **28,6 mm** (option B), vérifié dans `elonman_v2.py` et `oled_layout.json`. Aucun conflit, fichiers d’impression non modifiés.
- Aucun achat, rien flashé, commit local seulement.
