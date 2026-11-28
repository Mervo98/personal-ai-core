#!/usr/bin/env bash
# Installe et (re)démarre les services Personal AI Core (à exécuter en root).
#   bash /opt/cyber-ai/deploy/install_service.sh            # installer / mettre à jour
#   bash /opt/cyber-ai/deploy/install_service.sh --uninstall
# Ne touche qu'aux unités personal-ai-embedder, personal-ai-llm et personal-ai-core.
set -euo pipefail

SRC_DIR=/opt/cyber-ai/deploy/systemd
# Ordre de démarrage : embeddings, puis modèle de langage, puis l'API.
declare -A PORT=( [personal-ai-embedder.service]=8766 [personal-ai-llm.service]=8767 [personal-ai-core.service]=8765 )
declare -A CHECK=( [personal-ai-embedder.service]=/health [personal-ai-llm.service]=/health [personal-ai-core.service]=/health/ready )
UNITS=(personal-ai-embedder.service personal-ai-llm.service personal-ai-core.service)

[[ $EUID -eq 0 ]] || { echo "À exécuter en root." >&2; exit 1; }

if [[ "${1:-}" == "--uninstall" ]]; then
  for u in "${UNITS[@]}"; do
    systemctl disable --now "$u" 2>/dev/null || true
    rm -f "/etc/systemd/system/$u"
  done
  systemctl daemon-reload
  echo "Services désinstallés."
  exit 0
fi

for u in "${UNITS[@]}"; do
  if ss -ltn | grep -qE "127\.0\.0\.1:${PORT[$u]}\b" && ! systemctl is-active --quiet "$u"; then
    echo "Le port ${PORT[$u]} est déjà utilisé par un autre processus : arrêt." >&2
    exit 1
  fi
done

for u in "${UNITS[@]}"; do
  install -m 644 -o root -g root "$SRC_DIR/$u" "/etc/systemd/system/$u"
  systemd-analyze verify "/etc/systemd/system/$u"
done
systemctl daemon-reload

for u in "${UNITS[@]}"; do
  systemctl enable "$u" >/dev/null
  systemctl restart "$u"
  url="http://127.0.0.1:${PORT[$u]}${CHECK[$u]}"
  ok=
  for _ in $(seq 1 90); do
    if body=$(curl -fsS -m 2 "$url" 2>/dev/null) && [[ "$body" != *loading* ]]; then ok=1; break; fi
    sleep 1
  done
  if [[ -z $ok ]]; then
    echo "$u ne répond pas sur $url. Journal :" >&2
    journalctl -u "$u" -n 30 --no-pager >&2
    exit 1
  fi
  echo "OK $u : $body"
done
