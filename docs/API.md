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

`question` 去除首尾空白後需有 1 到 1,000 個字元。`top_k` 預設為 5，範圍是 1 到 20。`include_scores` 預設為 `true`，設為 `false` 時省略 `score`。無效請求回 HTTP 422。預設 Docker Compose 使用 bundle manifest 的 SHA-256 作為 `release_id`。使用 Active pointer 時，API 回傳發布的 `release_id`、`model_revision` 和 `index_version`。

容器驗收時，上述搜尋回傳兩筆結果，首筆 `chunk_id` 為 `88e51d60eec4f6e29daefcb046fd314a01f5c6ad937c4efa76e2ca128d642c8a`，來源檔名為 `nas8N1015738.txt`。

可在瀏覽器開啟 [Swagger UI](http://127.0.0.1:8001/docs)，或使用 [OpenAPI JSON](http://127.0.0.1:8001/openapi.json) 查驗路由。API 整合測試可在 repo 根目錄執行。

```bash
uv run --locked --group dense pytest -q tests/test_serving_api.py
```

## OPS-002 本地發布與回滾

這一節的發布流程在 WSL 以本地 Uvicorn 執行。上面的 Docker Compose 是 INDEX-001 固定套件啟動方式。Staging manifest 使用產物的絕對路徑，所以請在能讀取相同路徑的環境啟動服務。正式使用時，將 staging manifest 存在持久目錄並保留原始模型快取、索引和語料。

先依 [README](../README.md#ops-002-staging-release) 建包並執行 staging smoke test。取得針對該 release 的品質 `PASS` 報告與人工批准後，把 `release_manifest`、`expected_sha256`、`quality_report`、`approval_record` 和 `active_pointer` 設成這次發布的實際檔案路徑或已記錄的 hash。Active pointer 的父目錄要先存在。

```bash
export PYTHONPATH=src HF_HUB_OFFLINE=1
uv run --locked --no-sync python -m scripts.promote_release \
  --manifest "$release_manifest" --expected-sha256 "$expected_sha256" \
  --quality-report "$quality_report" --approval "$approval_record" \
  --activate-pointer "$active_pointer"

TECHQA_ACTIVE_POINTER="$active_pointer" uv run --locked --no-sync \
  uvicorn techqa_rag.serving.api:app --host 127.0.0.1 --port 8001
```

服務在啟動時載入指標。每次 promote 或 rollback 後，重新啟動服務，再確認 readiness 為 200，並查詢核對回傳的 release、模型和索引版本。指標或套件驗證失敗時，liveness 維持 200，readiness 和搜尋回 503。

回滾時，將 `previous_release_id` 設為指標中已保留的上一版 ID。CLI 會核對舊版 manifest、語料和索引，再原子恢復指標並輸出耗時（秒）。回滾後 `previous` 清空，後續重新上線需再次走 promotion。

```bash
uv run --locked --no-sync python -m scripts.rollback_release \
  --active-pointer "$active_pointer" --release-id "$previous_release_id"
```

以測試資料重現品質退步被擋、向量維度錯誤導致 readiness 503、回滾拒絕受損舊套件及恢復舊版查詢結果：

```bash
HF_HUB_OFFLINE=1 uv run --locked --no-sync pytest -q tests/test_release_lifecycle.py
```

這套本地流程使用重新啟動載入版本。目前的驗收範圍涵蓋單機測試與回滾。
