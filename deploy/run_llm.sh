#!/usr/bin/env bash
# Lance llama-server (Qwen3.5-9B) pour personal-ai-llm.service (ARCHITECTURE.md §15).
# La clé d'API est dérivée de APP_SECRET_KEY et passée par variable
# d'environnement : elle n'apparaît ni sur la ligne de commande (ps) ni dans un fichier.
set -euo pipefail

ROOT=/opt/cyber-ai
BIN="$ROOT/runtime/llama.cpp/b12835/llama-server"
MODEL="$ROOT/models/registry/qwen3.5-9b/Qwen3.5-9B-Q4_K_M.gguf"
THREADS="${LLM_THREADS:-6}"
CTX="${LLM_CONTEXT:-6144}"

cd "$ROOT/backend"
LLAMA_API_KEY="$("$ROOT/.venv/bin/python" -c 'from core.config import llm_token; print(llm_token())')"
export LLAMA_API_KEY

exec "$BIN" -m "$MODEL" --alias "Qwen3.5-9B-Q4_K_M@3885219" \
  --host 127.0.0.1 --port 8767 \
  -c "$CTX" -np 1 -t "$THREADS" \
  --jinja --no-webui --no-slots
