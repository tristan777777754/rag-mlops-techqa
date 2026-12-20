#!/usr/bin/env bash
# Local demo only. Keep the database and locked environment on the Linux filesystem.
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
export PYTHONPATH=src HF_HUB_OFFLINE=1 OMP_NUM_THREADS=2
export UV_PROJECT_ENVIRONMENT="$HOME/.cache/techqa/mon002-venv"
export TECHQA_FEEDBACK_DB="${TECHQA_FEEDBACK_DB:-$HOME/.local/share/techqa/feedback/feedback.sqlite3}"
uv sync --locked --group dense --quiet
python="$UV_PROJECT_ENVIRONMENT/bin/python"
if [[ ${1:-} == submit ]]; then
    if (echo >/dev/tcp/127.0.0.1/8002) 2>/dev/null; then
        echo "Local port 8002 in use" >&2
        exit 1
    fi
    unset TECHQA_ACTIVE_POINTER
    export TECHQA_EMBEDDINGS="${TECHQA_INDEX_DIR:-$HOME/techqa-runs/minilm-base.WP7SOB}/embeddings.parquet"
    TECHQA_FEEDBACK_TOKEN=$("$python" -c 'import secrets; print(secrets.token_hex(32))')
    export TECHQA_FEEDBACK_TOKEN
    env --default-signal=INT "$python" -m uvicorn techqa_rag.serving.api:app --host 127.0.0.1 --port 8002 --no-access-log &
    pid=$!
    trap 'kill -INT "$pid" 2>/dev/null || true; wait "$pid" 2>/dev/null || true' EXIT
    for i in {1..90}; do
        kill -0 "$pid" || exit 1
        if curl --noproxy '*' -fs http://127.0.0.1:8002/health/ready >/dev/null; then
            "$python" -m scripts.feedback "$@"
            exit 0
        fi
        sleep 1
    done
    echo "Search startup timed out. Check the index and model cache." >&2
    exit 1
fi
"$python" -m scripts.feedback "$@"
