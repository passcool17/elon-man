# « Hey Jarvis » sur ta voix

Le modèle de base entend mal un « Hey Jarvis » à l'accent québécois. Ces outils l'entraînent sur **tes** enregistrements (vérificateur openWakeWord: une petite correction par-dessus le modèle, pas un nouveau modèle).

## Ce que tu fais
**Une seule commande** (ou dis « prêt » à Chef de cabinet, qui la lance):

    ~/elon-man/core/tools/wake-pascal/hey-jarvis-ma-voix.sh

Durée: environ 5 minutes. Le robot te guide à voix haute et écrit aussi les consignes à l'écran. Après chaque **bip**, tu parles:
1. Test du micro (1 fois « Hey Jarvis »).
2. 24 fois « Hey Jarvis »: 6 normalement, 6 plus doucement, 6 en reculant d'un pas ou deux, 6 suivis d'une question.
3. 7 mots qui ressemblent (Hey Travis, Hey Harvey, Okay Google, Alexa, Hey Siri, Hé Marcel, Le service est bon).
4. 1 minute de conversation normale (sans dire Hey Jarvis), puis 10 secondes de silence.
Option: `--tv` ajoute 30 secondes de télé ou de musique.

Le robot (service elonman) est **arrêté** pendant l'enregistrement et **redémarre** à la fin, même avec Ctrl-C. À la fin, ça entraîne (1 à 2 minutes) et affiche un contrôle PASS / AVERTISSEMENT / ÉCHEC. **Rien n'est installé** tant que tu ne l'as pas dit.

## Installer / revenir en arrière
    hey-jarvis-ma-voix.sh install --restart      # copie de secours de .env faite, service redémarré
    hey-jarvis-ma-voix.sh rollback --restart     # retour à seuil 0.25 sans vérificateur
`install` refuse si le contrôle est en ÉCHEC (sauf `--force`).

## Contrôle (check_wake_verifier.py)
Validation croisée en 5 plis: chaque clip est testé par un modèle qui ne l'a pas vu.
- Réveil sur clips jamais vus: PASS ≥ 90 %, AVERTISSEMENT ≥ 75 %, sinon ÉCHEC; il doit aussi battre le réglage actuel (seuil 0.25).
- Faux réveils sur de la parole normale jamais vue: au plus 1 par tranche de 5 minutes.
- Clips que le modèle de base ne perçoit même pas (score sous la porte 0.05): le vérificateur ne peut rien pour eux.

## Fichiers
`record_wake.py`, `train_wake_verifier.py`, `check_wake_verifier.py`, `install_wake_verifier.py`, `selftest_wake.py` (test avec voix de synthèse, sans micro). Enregistrements: `~/.elonman/wake/session-AAAAMMJJ-HHMM/` (`latest` pointe sur le dernier). Réglages `.env`: `WAKE_VERIFIER`, `WAKE_VERIFIER_GATE`, et `WAKE_THRESHOLD` (devient le seuil du vérificateur, pas du modèle de base).
