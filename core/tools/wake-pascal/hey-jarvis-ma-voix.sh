#!/usr/bin/env bash
# « Hey Jarvis » sur ta voix. Une seule commande:  ~/elon-man/core/tools/wake-pascal/hey-jarvis-ma-voix.sh
#   (sans argument = enregistre ~5 min, entraîne, contrôle; N'INSTALLE RIEN)
# Autres: record | train | check | install | rollback | selftest
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
PY="$HERE/../../.venv311/bin/python"
cmd="${1:-all}"; shift || true
case "$cmd" in
  record)   exec "$PY" "$HERE/record_wake.py" "$@" ;;
  train)    exec "$PY" "$HERE/train_wake_verifier.py" "$@" ;;
  check)    exec "$PY" "$HERE/check_wake_verifier.py" "$@" ;;
  install)  exec "$PY" "$HERE/install_wake_verifier.py" "$@" ;;
  rollback) exec "$PY" "$HERE/install_wake_verifier.py" --rollback "$@" ;;
  selftest) exec "$PY" "$HERE/selftest_wake.py" "$@" ;;
  all)
    "$PY" "$HERE/record_wake.py" "$@" || exit 1
    "$PY" "$HERE/train_wake_verifier.py" || exit 1
    "$PY" "$HERE/check_wake_verifier.py"
    echo "Rien n'est installé. Dis « installe » à Chef de cabinet pour l'activer (retour arrière possible)."
    ;;
  *) echo "Usage: $0 [all|record|train|check|install|rollback|selftest]"; exit 2 ;;
esac
