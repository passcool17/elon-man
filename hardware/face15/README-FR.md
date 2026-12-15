# Elon Man 1.5 — visage LCD (firmware 0.3.1-face15)

Prototype · **compilé, pas encore testé sur les vrais écrans**. Le bot ne flashe pas : c'est toi qui tapes les commandes sur le mini PC, une commande par bloc, sans `sudo`.

Visage : 2 yeux ronds GC9A01 1,28" (Teyleten, 7 broches) + 1 bouche ST7789 1,47" 172×320 (MakerCircuit, 8 broches), posée à l'horizontale. Les 3 écrans partagent un seul bus SPI de l'ESP32-S3 N16R8.

## Pièces

| N° | Pièce | Note |
|---|---|---|
| P01 | ESP32-S3 N16R8 (corps) | USB → mini PC `/dev/ttyACM0` |
| P02 | Œil gauche GC9A01 1,28" | 7 broches imprimées : RST CS DC SDA SCL GND VCC. **Pas de broche BLK** |
| P03 | Œil droit GC9A01 1,28" | idem |
| P04 | Bouche ST7789 1,47" | 8 broches : GND VCC SCL SDA RES DC CS BLK |
| P05 | Connecteur du cou A (JST-GH 6P) | plan [hardware/NECK-CONNECTOR.md](../NECK-CONNECTOR.md) |
| P06 | Connecteur du cou B (JST-GH 6P) | idem |

Schéma : [cablage-face15.png](cablage-face15.png) (script : `cablage_face15.py`). Aperçu des humeurs (simulation sur PC, pas une photo) : [apercu-humeurs.png](apercu-humeurs.png).

## Broches (mêmes broches que le plan de tête ronde du cou, [NECK-CONNECTOR.md](../NECK-CONNECTOR.md), aucune nouvelle broche)

| Signal | GPIO S3 | Cou | P02 | P03 | P04 |
|---|---|---|---|---|---|
| 3V3 | 3V3 | A2 | VCC | VCC | VCC |
| GND | GND | A1 + B1 | GND | GND | GND |
| SCK | 12 | B3 | SCL | SCL | SCL |
| MOSI | 11 | B4 | SDA | SDA | SDA |
| DC (partagé) | 9 | B6 | DC | DC | DC |
| RST (partagé) | 17 | A5 | RST | RST | RES |
| CS œil G | 10 | B5 | CS | – | – |
| CS œil D | 13 | A3 | – | CS | – |
| CS bouche | 14 | A4 | – | – | CS |
| BLK bouche (PWM) | 18 | A6 | – | – | BLK |

Inchangés : servos 4/5/6, LED du ventre 41/42/47. Réservés (pas utilisés ici) : I2S 15/16/21, radar 2. `check_pins_s3.py` : 17 PASS, 1 AVERT (GPIO 47, domaine VDD_SPI, 3,3 V sur N16R8 : déjà utilisé par la LED du ventre), 0 ÉCHEC.

**Avant de brancher :**
- Tout en **3,3 V**. La bouche MakerCircuit accepte 3,3 V seulement : ne mets jamais VCC sur 5 V.
- Vérifie l'ordre réel des broches sur la sérigraphie de chaque module avant de souder.
- Courant estimé : environ 100 mA sur le 3V3 pour les 3 écrans (rétroéclairages), à confirmer.

## Ce que fait le firmware

- Mêmes commandes série qu'avant (`ping`, `look`, `face`, `trim`) + celles de la 0.2.0 : humeur `error`, `"job":1` avec `think`, et la commande `mouth` (bouche synchronisée sur la voix).
- Humeurs : sleep, idle, listen, think, talk, happy, alert, error.
- Yeux : clignements, regards qui bougent (saccades) et petit regard autour au repos.
- Veille (`sleep`) : la bouche passe à **85 %** de rétroéclairage (PWM 20 kHz, comme la mini TV), puis revient à 100 % au réveil. Les yeux n'ont pas de broche BLK : leurs couleurs sont assombries à 85 % à la place. Leur rétroéclairage reste allumé.
- Ce sont des écrans LCD : pas de marquage, donc pas de décalage de pixels ni d'extinction.
- Bus SPI à **10 MHz** pour le premier flash (les fils passent dans le cou qui bouge). Une version à 20 MHz est prête (voir plus bas).
- La tête continue de bouger en douceur pendant que le visage se redessine.

## Flasher (sur le mini PC)

Ferme d'abord tout moniteur série. Port : **`/dev/ttyACM0`** (le robot). Jamais `/dev/ttyUSB0` : c'est la mini TV.

1. Crée le dossier :

```bash
mkdir -p ~/elon-man-face15
```

2. Télécharge le firmware :

```bash
curl -L -o ~/elon-man-face15/elonman_body-0.3.1-face15-app-0x10000.bin https://raw.githubusercontent.com/passcool17/elon-man/elonman-1.5-face/firmware/builds/0.3.1-face15/elonman_body-0.3.1-face15-app-0x10000.bin
```

3. Vérifie l'empreinte. Tu dois voir `67d727aad85d7d3796f21421f2876b1f9102b81cfdd8e923d3520de85519b597` :

```bash
sha256sum ~/elon-man-face15/elonman_body-0.3.1-face15-app-0x10000.bin
```

4. Arrête le cœur du robot (il garde le port ouvert) :

```bash
systemctl --user stop elonman
```

5. Flashe :

```bash
~/.venvs/esptool/bin/esptool.py --chip esp32s3 --port /dev/ttyACM0 --baud 460800 write_flash 0x10000 ~/elon-man-face15/elonman_body-0.3.1-face15-app-0x10000.bin
```

C'est réussi si tu vois `Hash of data verified.`.

6. Relance le cœur :

```bash
systemctl --user start elonman
```

7. Test :

```bash
~/.local/bin/elonman face idle
```

Si le robot ne démarre pas après l'étape 5 (carte jamais flashée avec Arduino, ou table de partitions différente), télécharge aussi `bootloader-0x0.bin`, `partitions-0x8000.bin` et `boot_app0-0xe000.bin` (même adresse que ci-dessus, empreintes dans `SHA256SUMS`) et écris les 4 fichiers en une commande :

```bash
~/.venvs/esptool/bin/esptool.py --chip esp32s3 --port /dev/ttyACM0 --baud 460800 write_flash 0x0 ~/elon-man-face15/bootloader-0x0.bin 0x8000 ~/elon-man-face15/partitions-0x8000.bin 0xe000 ~/elon-man-face15/boot_app0-0xe000.bin 0x10000 ~/elon-man-face15/elonman_body-0.3.1-face15-app-0x10000.bin
```

Pas d'`erase_flash`.

## Vérifier sur la carte

**Bouche noire ?** Le sens du signal BLK de la bouche n'est pas encore vérifié. Si les yeux s'allument mais que la bouche reste noire, inverse-le sans reflasher (jusqu'au prochain redémarrage) :

```bash
~/.local/bin/elonman status
```

Si `status` ne montre pas la bouche, envoie cette ligne dans un moniteur série à 115200 bauds (cœur arrêté, comme à l'étape 4) : `{"cmd":"bl","inv":1}`. La réponse dit `"inv":true`. Si la bouche s'allume, dis-le à Électronique : on mettra `BL_ACTIVE_LOW 1` dans `config.h` pour de bon. `{"cmd":"bl","inv":0}` remet le réglage d'origine.

**Essayer 20 MHz (plus fluide), seulement quand tout marche à 10 MHz :** télécharge `elonman_body-0.3.1-face15-spi20MHz-app-0x10000.bin` (même adresse que le fichier normal, empreinte dans `SHA256SUMS`), puis refais les étapes 4 à 6 avec ce fichier. Si l'image se brouille ou saute, reflashe le fichier normal (10 MHz). `ping` montre la vitesse dans `"spi_hz"`.


`elonman status` ou un `{"cmd":"ping"}` doit répondre `"fw":"0.3.1-face15"` et `"face":{"ok":true,...}`. Si `ok` est `false`, `ping` donne la raison par écran dans `"err"` (`no_mem_*` = PSRAM pas active). Un écran absent ou mal branché ne peut pas être détecté (pas de fil de retour) : il reste simplement noir.

Réglages dans `firmware/elonman_body/config.h` si l'image n'est pas bonne :
- bouche à l'envers : `MOUTH_ROT` 1 ↔ 3 ;
- bande de bruit sur un bord de la bouche : `MOUTH_COL_OFFSET` (34 par défaut) ;
- noir affiché en blanc : `EYE_IPS` ou `MOUTH_IPS` à 0 ;
- image qui saute même à 10 MHz : fils trop longs ou masse manquante dans le cou (vérifie A1 et B1).

## Pas encore testé

Vrais écrans, sens et décalage de la bouche, polarité du BLK de la bouche, vitesse d'affichage réelle (images par seconde), SPI à 10 et 20 MHz dans le cou, fluidité de la tête pendant les redessins, courant réel sur le 3V3.
