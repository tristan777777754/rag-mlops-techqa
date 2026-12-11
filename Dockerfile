FROM python:3.14-slim

ARG UV_VERSION
RUN pip install --no-cache-dir "uv==${UV_VERSION}"

WORKDIR /app

COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --group dense

COPY src/ ./src/
COPY reports/index_001/bundle.json ./reports/index_001/bundle.json
COPY data/manifests/raw_snapshot.json data/manifests/split_manifest.json ./data/manifests/

ENV PYTHONPATH=/app/src
ENV HF_HUB_OFFLINE=1
ENV TECHQA_EMBEDDINGS=/index/embeddings.parquet

CMD ["/app/.venv/bin/uvicorn", "techqa_rag.serving.api:app", "--host", "0.0.0.0", "--port", "8000"]