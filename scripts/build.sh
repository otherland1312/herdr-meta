#!/usr/bin/env bash
# Runs once at installation: the speech recognition in its own .venv. Nothing outside this folder is changed.
# Requirements: R-SET-1
set -euo pipefail
cd "$(dirname "$0")/.."
command -v uv >/dev/null || { echo "herdr-meta needs uv: https://docs.astral.sh/uv/getting-started/installation/"; exit 1; }
extra=()
if command -v nvidia-smi >/dev/null && nvidia-smi >/dev/null 2>&1; then extra=(--extra cuda); echo "NVIDIA graphics card found: adding its libraries (about 2 GB)"; fi
uv sync --frozen --no-dev ${extra[@]+"${extra[@]}"}
