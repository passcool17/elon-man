#!/usr/bin/env python
"""Contrôle PASS / AVERTISSEMENT / ÉCHEC du vérificateur (lit report.json de l'entraînement + recharge le modèle).
Code de sortie: 0 PASS, 1 AVERTISSEMENT, 2 ÉCHEC."""
import pickle
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from wake_common import VAD, load_json, load_wav, new_model, run_frames, session_dir, say  # noqa: E402


def main():
    d = session_dir(sys.argv[1] if len(sys.argv) > 1 else None)
    rp, vp = d / "report.json", d / "hey_jarvis_verifier.pkl"
    if not rp.exists() or not vp.exists():
        say("ÉCHEC: pas de report.json / hey_jarvis_verifier.pkl (lance l'entraînement d'abord).")
        sys.exit(2)
    r = load_json(rp)
    ch, base = r["chosen"], r["baseline"]
    lines, level = [], 0

    def flag(lv, msg):
        nonlocal level
        level = max(level, lv)
        lines.append(("PASS", "AVERTISSEMENT", "ÉCHEC")[lv] + ": " + msg)

    n = r["n_pos"]
    flag(0 if n >= 20 else (1 if n >= 12 else 2), f"{n} clips « Hey Jarvis » (visé: 24, minimum utile: 12)")
    flag(0 if r["neg_minutes"] >= 1.2 else 1, f"{r['neg_minutes']} min de parole normale pour tester les faux réveils (visé: 1,2 min ou plus)")
    ur = r["n_pos_unreachable"] / max(n, 1)
    flag(0 if ur <= 0.1 else (1 if ur <= 0.25 else 2),
         f"{r['n_pos_unreachable']} clips que le modèle de base ne perçoit même pas (le vérificateur ne peut pas les rattraper)")
    hit = ch["hit_oof"]
    flag(0 if hit >= 0.9 else (1 if hit >= 0.75 else 2),
         f"réveil sur clips jamais vus: {hit:.0%} (PASS ≥ 90 %, AVERTISSEMENT ≥ 75 %) — avant: {base['hit']:.0%}")
    flag(0 if hit >= base["hit"] + 0.10 else (1 if hit >= base["hit"] else 2),
         f"gain contre le réglage actuel: {100 * (hit - base['hit']):+.0f} points")
    fw, allowed = ch["false_wakes_oof"], ch["allowed_false_wakes"]
    flag(0 if fw <= allowed else (1 if fw <= allowed + 2 else 2),
         f"faux réveils sur parole normale non vue: {fw} sur {r['neg_minutes']} min (permis: {allowed}) — avant: {base['false_wakes']}")
    # reload the final file exactly like the service will, and check it answers on the user's own clips
    try:
        pipe = pickle.load(open(vp, "rb"))
        m = new_model(VAD, pipe)
        pos = sorted((d / "pos").glob("*.wav"))
        sc = [float(run_frames(m, load_wav(p)).max()) for p in pos]
        seen = float(np.mean([s >= ch["threshold"] for s in sc]))
        flag(0 if seen >= 0.9 else 1, f"le fichier final rechargé comme le service le fait réagit sur {seen:.0%} de tes clips (vus à l'entraînement)")
    except Exception as e:  # noqa: BLE001
        flag(2, f"le fichier final ne se recharge pas: {e}")
    say(f"Seuil recommandé: {ch['threshold']} (porte du vérificateur: {r['gate']})")
    for l in lines:
        say(" ", l)
    say({0: "RÉSULTAT: PASS", 1: "RÉSULTAT: AVERTISSEMENT", 2: "RÉSULTAT: ÉCHEC"}[level])
    sys.exit(level)


if __name__ == "__main__":
    main()
