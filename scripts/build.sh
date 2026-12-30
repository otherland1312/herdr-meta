#!/usr/bin/env bash
# Runs at each installation and update: a small .venv, enough for the key F10. The speech recognition is added when the setup asks
# for it (build.sh speech), and stays after an update, because its folder in the cache is there. Nothing else outside is changed.
# @relation(R-SET-1, R-SET-6, scope=file)
set -euo pipefail
cd "$(dirname "$0")/.."
command -v uv >/dev/null || { echo "herdr-meta needs uv: https://docs.astral.sh/uv/getting-started/installation/"; exit 1; }
cache=${XDG_CACHE_HOME:-$HOME/.cache}/herdr-meta; extra=()
if [ "${1:-}" = speech ] || [ -d "$cache" ]; then
  extra=(--extra speech)
  if command -v nvidia-smi >/dev/null && nvidia-smi >/dev/null 2>&1; then extra+=(--extra cuda); echo "NVIDIA graphics card found: adding its libraries (about 2 GB)"; fi
fi
uv sync --frozen --no-dev ${extra[@]+"${extra[@]}"}
if [ "${1:-}" = speech ]; then mkdir -p "$cache"; fi
