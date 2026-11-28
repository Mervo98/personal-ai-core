#!/usr/bin/env bash
# Installe et démarre le service personal-ai-core (à exécuter en root).
#   bash /opt/cyber-ai/deploy/install_service.sh            # installer / mettre à jour
#   bash /opt/cyber-ai/deploy/install_service.sh --uninstall
# Ne touche à rien d'autre que l'unité personal-ai-core.service.
set -euo pipefail

UNIT=personal-ai-core.service
SRC=/opt/cyber-ai/deploy/systemd/$UNIT
DST=/etc/systemd/system/$UNIT

[[ $EUID -eq 0 ]] || { echo "À exécuter en root." >&2; exit 1; }

if [[ "${1:-}" == "--uninstall" ]]; then
  systemctl disable --now "$UNIT" 2>/dev/null || true
  rm -f "$DST"
  systemctl daemon-reload
  echo "Service désinstallé."
  exit 0
fi

if ss -ltn | grep -qE '127\.0\.0\.1:8765\b' && ! systemctl is-active --quiet "$UNIT"; then
  echo "Le port 8765 est déjà utilisé par un autre processus : arrêt." >&2
  exit 1
fi

install -m 644 -o root -g root "$SRC" "$DST"
systemd-analyze verify "$DST"
systemctl daemon-reload
systemctl enable "$UNIT"
systemctl restart "$UNIT"

for _ in $(seq 1 20); do
  if curl -fsS -m 2 http://127.0.0.1:8765/health/ready >/dev/null 2>&1; then
    echo "OK : $(curl -fsS -m 2 http://127.0.0.1:8765/health/ready)"
    systemctl --no-pager --lines=0 status "$UNIT" | head -5
    exit 0
  fi
  sleep 1
done
echo "Le service ne répond pas. Journal :" >&2
journalctl -u "$UNIT" -n 30 --no-pager >&2
exit 1
