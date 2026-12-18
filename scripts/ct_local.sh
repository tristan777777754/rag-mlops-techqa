#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
export PYTHONPATH=src OMP_NUM_THREADS=2 HF_HUB_OFFLINE=1 DVC_NO_ANALYTICS=1
export UV_PROJECT_ENVIRONMENT="$HOME/.cache/techqa/ct001-venv"
uv sync --locked --group dense --quiet
export PATH="$UV_PROJECT_ENVIRONMENT/bin:$PATH"
unset UV_PROJECT_ENVIRONMENT
exec python -m scripts.train_candidate "$@"
