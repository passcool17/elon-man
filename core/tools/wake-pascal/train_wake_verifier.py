#!/usr/bin/env python
"""Entraîne le vérificateur « Hey Jarvis » sur TES enregistrements, avec validation croisée (5 plis) pour mesurer:
 - le taux de réveil sur des clips que le modèle n'a PAS vus (hors-pli),
 - les faux réveils sur des morceaux de parole normale non vus.
Écrit: <session>/hey_jarvis_verifier.pkl, <session>/report.json. N'installe rien, ne touche pas au service.
"""
import argparse
import json
import pickle
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from wake_common import GATE, NAME, SR, VAD, load_wav, new_model, run_frames, session_dir, say  # noqa: E402

CS = [0.001, 0.01, 0.1]
TS = [round(0.3 + 0.05 * i, 2) for i in range(14)]     # 0.30 .. 0.95
BASE_THR = 0.25                                         # current service threshold without verifier


def make_pipeline(C):
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import FunctionTransformer, StandardScaler
    from openwakeword.custom_verifier_model import flatten_features
    return make_pipeline(FunctionTransformer(flatten_features), StandardScaler(),
                         LogisticRegression(random_state=0, max_iter=3000, C=C, class_weight="balanced"))


def pos_frames(pcm, base, rng):
    """Frames around the base model's peak, augmented by gain + start offset. Returns (X, reachable)."""
    X, reach = [], False
    for gain in (0.6, 1.0, 1.5):
        for off in (0, int(rng.integers(1, 1280))):
            x = np.clip(pcm[off:].astype(np.float32) * gain, -32768, 32767).astype(np.int16)
            sc, ft = run_frames(base, x, True)
            p = int(sc.argmax())
            if sc[p] >= GATE:
                reach = True
                for i in range(max(5, p - 2), min(len(sc), p + 3)):
                    if sc[i] >= GATE:
                        X.append(ft[i])
    return np.array(X), reach


def neg_frames(pcm, base, rng):
    X = []
    for gain in (1.0, 1.5):
        for off in (0, int(rng.integers(1, 1280))):
            x = np.clip(pcm[off:].astype(np.float32) * gain, -32768, 32767).astype(np.int16)
            sc, ft = run_frames(base, x, True)
            for i in range(5, len(sc)):
                if sc[i] >= GATE or rng.random() < 0.10:
                    X.append(ft[i])
    return np.array(X)


def segments(pcm, seg_s=5.0):
    n = int(seg_s * SR)
    return [pcm[i:i + n] for i in range(0, len(pcm), n) if len(pcm[i:i + n]) > SR] or [pcm]


def fit(pos_X, neg_X, C):
    X = np.vstack([pos_X, neg_X])
    y = np.array([1] * len(pos_X) + [0] * len(neg_X))
    pipe = make_pipeline(C)
    pipe.fit(X, y)
    return pipe


def maxscore(m, pcm):
    return float(run_frames(m, pcm).max())


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("session", nargs="?")
    ap.add_argument("--folds", type=int, default=5)
    a = ap.parse_args()
    d = session_dir(a.session)
    rng = np.random.default_rng(0)
    pos_files, neg_files = sorted((d / "pos").glob("*.wav")), sorted((d / "neg").glob("*.wav"))
    say(f"Session {d}: {len(pos_files)} clips « Hey Jarvis », {len(neg_files)} fichiers de parole normale.")
    pos = [load_wav(p) for p in pos_files]
    neg_segs = [s for p in neg_files for s in segments(load_wav(p))]
    neg_minutes = sum(len(s) for s in neg_segs) / SR / 60
    base = new_model()
    say("Extraction des caractéristiques…")
    PX, reach = [], []
    for x in pos:
        X, r = pos_frames(x, base, rng)
        PX.append(X), reach.append(r)
    NX = [neg_frames(s, base, rng) for s in neg_segs]
    unreachable = [pos_files[i].name for i, r in enumerate(reach) if not r]
    ok_idx = [i for i, r in enumerate(reach) if r]
    if len(ok_idx) < 6:
        raise SystemExit("ÉCHEC: moins de 6 clips utilisables (le modèle de base ne les reconnaît pas du tout).")
    folds = args_folds = max(2, min(a.folds, len(pos)))
    pf = {i: i % folds for i in range(len(pos))}
    nf = {j: j % folds for j in range(len(neg_segs))}
    # stream scores out-of-fold: base-only (service config) and verifier per C
    base_vad = new_model(VAD)
    oof_pos = {C: np.zeros(len(pos)) for C in CS}
    oof_neg = {C: np.zeros(len(neg_segs)) for C in CS}
    base_pos = np.array([maxscore(base_vad, x) for x in pos])
    base_neg = np.array([maxscore(base_vad, s) for s in neg_segs])
    for f in range(folds):
        tr_p = [PX[i] for i in range(len(pos)) if pf[i] != f and len(PX[i])]
        tr_n = [NX[j] for j in range(len(neg_segs)) if nf[j] != f and len(NX[j])]
        if not tr_p or not tr_n:
            continue
        for C in CS:
            pipe = fit(np.vstack(tr_p), np.vstack(tr_n), C)
            mv = new_model(VAD, pipe)
            for i in range(len(pos)):
                if pf[i] == f:
                    oof_pos[C][i] = maxscore(mv, pos[i])
            for j in range(len(neg_segs)):
                if nf[j] == f:
                    oof_neg[C][j] = maxscore(mv, neg_segs[j])
        say(f"  pli {f + 1}/{folds} fait")
    allowed = int(np.floor(neg_minutes / 5))          # 1 faux réveil par 5 min de parole normale au plus
    table = []
    for C in CS:
        for T in TS:
            table.append({"C": C, "T": T, "hit": round(float((oof_pos[C] >= T).mean()), 3),
                          "false_wakes": int((oof_neg[C] >= T).sum())})
    ok = [t for t in table if t["false_wakes"] <= allowed]
    if ok:
        top = max(t["hit"] for t in ok)
        # best hit rate within the false-wake budget; per C take the MIDDLE of the thresholds on that plateau
        # (not the edge: the final model trained on all clips is calibrated a bit differently)
        cands = {}
        for t in ok:
            if t["hit"] == top:
                cands.setdefault(t["C"], []).append(t["T"])
        C = min(cands, key=lambda c: (-len(cands[c]), CS.index(c)))
        Ts = sorted(cands[C])
        T = Ts[len(Ts) // 2]
        best = (None, C, T, top, next(t["false_wakes"] for t in table if t["C"] == C and t["T"] == T))
    else:                                              # nothing satisfies the budget: be strict
        C, T = CS[0], max(TS)
        best = (None, C, T, float((oof_pos[C] >= T).mean()), int((oof_neg[C] >= T).sum()))
    _, C, T, hit, fw = best
    say("Entraînement final sur tous les clips…")
    final = fit(np.vstack([x for x in PX if len(x)]), np.vstack([x for x in NX if len(x)]), C)
    pickle.dump(final, open(d / "hey_jarvis_verifier.pkl", "wb"))
    report = {
        "session": str(d), "n_pos": len(pos), "n_pos_unreachable": len(unreachable), "unreachable": unreachable,
        "neg_minutes": round(neg_minutes, 2), "folds": folds, "gate": GATE, "vad": VAD,
        "chosen": {"C": C, "threshold": T, "hit_oof": round(hit, 3), "false_wakes_oof": fw, "allowed_false_wakes": allowed},
        "baseline": {"threshold": BASE_THR,
                     "hit": round(float((base_pos >= BASE_THR).mean()), 3),
                     "false_wakes": int((base_neg >= BASE_THR).sum())},
        "table": table,
    }
    (d / "report.json").write_text(json.dumps(report, indent=1, ensure_ascii=False))
    say(f"Choisi: C={C}, seuil={T}: réveil hors-pli {hit:.0%} ({int(round(hit * len(pos)))}/{len(pos)}), "
        f"faux réveils {fw} sur {neg_minutes:.1f} min. Avant (sans vérificateur, seuil {BASE_THR}): "
        f"{report['baseline']['hit']:.0%}, {report['baseline']['false_wakes']} faux réveils.")
    say(f"Écrit: {d / 'hey_jarvis_verifier.pkl'} et report.json. Lance maintenant le contrôle.")


if __name__ == "__main__":
    main()
