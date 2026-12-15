#!/usr/bin/env python
"""Installe le vérificateur dans .env (avec copie de secours) ou revient en arrière. Redémarre le service seulement avec --restart.
  install_wake_verifier.py [SESSION] [--restart] [--force]     installe
  install_wake_verifier.py --rollback [--restart]               revient au réglage d'avant (seuil 0.25, sans vérificateur)"""
import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from wake_common import ROOT, VAD, load_json, session_dir, say  # noqa: E402

ENV = Path(__file__).resolve().parents[2] / ".env"


def setkeys(kv, drop=()):
    s = ENV.read_text()
    for k, v in kv.items():
        s = re.sub(rf"^{k}=.*$", f"{k}={v}", s, flags=re.M) if re.search(rf"^{k}=", s, re.M) else s.rstrip("\n") + f"\n{k}={v}\n"
    for k in drop:
        s = re.sub(rf"^{k}=.*\n?", "", s, flags=re.M)
    ENV.write_text(s)
    ENV.chmod(0o600)


def main():
    args = sys.argv[1:]
    restart, force = "--restart" in args, "--force" in args
    if "--rollback" in args:
        setkeys({"WAKE_THRESHOLD": "0.25"}, drop=("WAKE_VERIFIER", "WAKE_VERIFIER_GATE"))
        say("Retour: WAKE_THRESHOLD=0.25, vérificateur retiré de .env (le .env.bak-verifier-* garde l'état d'avant).")
    else:
        pos = [a for a in args if not a.startswith("--")]
        d = session_dir(pos[0] if pos else None)
        rp, vp = d / "report.json", d / "hey_jarvis_verifier.pkl"
        if not (rp.exists() and vp.exists()):
            sys.exit("ÉCHEC: entraînement manquant.")
        r = load_json(rp)
        chk = subprocess.run([sys.executable, str(Path(__file__).parent / "check_wake_verifier.py"), str(d)], capture_output=True, text=True)
        say(chk.stdout.strip().splitlines()[-1])
        if chk.returncode == 2 and not force:
            sys.exit("Contrôle en ÉCHEC: rien d'installé (--force pour passer outre).")
        dest = ROOT / "current"
        dest.mkdir(parents=True, exist_ok=True)
        shutil.copy2(vp, dest / "hey_jarvis_verifier.pkl")
        shutil.copy2(rp, dest / "report.json")
        if not list(ENV.parent.glob(".env.bak-verifier-*")):
            shutil.copy2(ENV, ENV.parent / (".env.bak-verifier-" + datetime.now().strftime("%Y%m%d-%H%M%S")))
        setkeys({"WAKE_VERIFIER": str(dest / "hey_jarvis_verifier.pkl"), "WAKE_VERIFIER_GATE": r["gate"],
                 "WAKE_THRESHOLD": r["chosen"]["threshold"]})
        say(f"Installé: WAKE_VERIFIER, WAKE_VERIFIER_GATE={r['gate']}, WAKE_THRESHOLD={r['chosen']['threshold']}.")
    if restart:
        subprocess.run(["systemctl", "--user", "restart", "elonman"], check=False)
        say("Service redémarré.")
    else:
        say("Service PAS redémarré (ajoute --restart).")


if __name__ == "__main__":
    main()
