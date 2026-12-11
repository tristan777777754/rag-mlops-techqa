# 本地 TechQA 搜尋 API

FastAPI 使用 INDEX-001 套件載入 RET-002 的固定版 MiniLM 和完整 Parquet 索引。Docker Compose 將容器內的 8000 埠映射到本機 `127.0.0.1:8001`。

## 用 Docker Compose 啟動

在 WSL 的 repo 根目錄執行。索引目錄需包含 `embeddings.parquet` 和 `embeddings.manifest.json`。另需備妥 `data/processed/chunks.parquet`、`data/processed/documents.parquet` 與 Hugging Face 快取中的固定版 MiniLM。Compose 以唯讀方式掛載這些產物。

```bash
export UV_VERSION="$(uv --version | awk '{print $2}')"
export TECHQA_INDEX_DIR="$HOME/techqa-runs/minilm-base.WP7SOB"
export TECHQA_HF_HUB_CACHE="$HOME/.cache/huggingface/hub"

docker compose config --quiet && docker compose up --build
```

將 `TECHQA_INDEX_DIR` 和 `TECHQA_HF_HUB_CACHE` 設為實際路徑。等日誌顯示 `Application startup complete`，另開終端機驗證。

## 驗證 API

```bash
curl -i http://127.0.0.1:8001/health/live
curl -i http://127.0.0.1:8001/health/ready

curl -i http://127.0.0.1:8001/v1/search \
  -H 'Content-Type: application/json' \
  -d '{"question":"How do I configure a storage pool?","top_k":2}'
```

| 路由 | 行為 |
| --- | --- |
| `GET /health/live` | 程序可回應時回傳 HTTP 200 與 `{"status":"ok"}`。 |
| `GET /health/ready` | 套件載入成功時回傳 HTTP 200 與 `{"status":"ready"}`，載入失敗時回傳 HTTP 503。 |
| `POST /v1/search` | 回傳 `query_id`、`release_id` 與依分數排序的 `results`。每筆包含 `chunk_id`、`doc_id`、`text` 與 `source_filename`。 |

`question` 去除首尾空白後需有 1 到 1,000 個字元。`top_k` 預設為 5，範圍是 1 到 20。`include_scores` 預設為 `true`，設為 `false` 時省略 `score`。無效請求回 HTTP 422。此本地服務以 bundle manifest 的 SHA-256 作為 `release_id`。

容器驗收時，上述搜尋回傳兩筆結果，首筆 `chunk_id` 為 `88e51d60eec4f6e29daefcb046fd314a01f5c6ad937c4efa76e2ca128d642c8a`，來源檔名為 `nas8N1015738.txt`。

可在瀏覽器開啟 [Swagger UI](http://127.0.0.1:8001/docs)，或使用 [OpenAPI JSON](http://127.0.0.1:8001/openapi.json) 查驗路由。API 整合測試可在 repo 根目錄執行。

```bash
uv run --locked --group dense pytest -q tests/test_serving_api.py
```
