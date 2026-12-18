# TechQA 本機操作手冊

適用 WSL2 Ubuntu、Bash、Git、uv、Python 3.14。所有指令從 Git checkout 根目錄開始。評估需讀取 Git HEAD，單純解壓縮原始碼會在寫報告時失敗。先記錄 `git rev-parse HEAD` 和 `git status --short`。請使用獨立開發環境，以下流程不需要切換正式版本。

## 1　準備環境與資料

```bash
export UV_PROJECT_ENVIRONMENT="$HOME/.cache/techqa/doc001-venv"
uv sync --locked --group dense
export PATH="$UV_PROJECT_ENVIRONMENT/bin:$PATH"
export HF_HUB_OFFLINE=1 PYTHONPATH=src OMP_NUM_THREADS=2
python -m pytest -q
```

初次安裝需連網，套件已快取時可在 sync 加上 `--offline`。沒有模型與資料時，仍能執行測試。下一步需要以下產物。

| 檔案 | 來源與核對方式 |
|---|---|
| data/manifests/raw_snapshot.json、split_manifest.json | Git 中的固定版本，勿為通過驗證而改寫 |
| data/processed/ 下的 chunks、documents、queries、qrels 四個 Parquet | 從可信資料備份還原。從頭整理見 [資料稽核](../README.md#資料稽核) 和 [切分](../README.md#data-002-題目切分)，另需人工審核的 near_duplicate_review.csv |
| embeddings.parquet、embeddings.manifest.json | 同一份 INDEX-001 產物，指紋由 [bundle](../reports/index_001/bundle.json) 固定 |
| Hugging Face 模型快取 | [固定模型與 revision](../configs/dense.yaml)。缺件時另開連網環境依 [Dense 建置](../README.md#ret-002-dense-驗證集基準) 準備，重建結果須另行驗證 |

## 2　核對索引並重跑驗證

範例路徑取自驗收主機，可改成實際還原位置。禁止將候選 checkpoint 配上基準向量。若套件核對失敗，先修正資料來源，不要繼續啟動。

```bash
export TECHQA_INDEX_DIR="$HOME/techqa-runs/minilm-base.WP7SOB"
export TECHQA_HF_HUB_CACHE="$HOME/.cache/huggingface/hub"
export TECHQA_EMBEDDINGS="$TECHQA_INDEX_DIR/embeddings.parquet"
export UV_VERSION="$(uv --version | awk '{print $2}')"
python -m scripts.verify_index_bundle --manifest reports/index_001/bundle.json \
  --embeddings "$TECHQA_EMBEDDINGS" --query "How do I configure a storage pool?"
```

預期 195348 段、384 維、manifest SHA256 起始為 `1cd4293e3df6`。以獨立目錄保存結果，避免覆寫基準報告。

```bash
OUT=$(mktemp -d)
python -m scripts.run_baseline --retriever dense --split val \
  --embeddings "$TECHQA_EMBEDDINGS" --output "$OUT/dense_val.json"
python - "$OUT/dense_val.json" <<'PY'
import json, sys
from pathlib import Path
a, b = [json.loads(Path(p).read_bytes()) for p in ("reports/baselines/dense_val.json", sys.argv[1])]
for key in ("counts", "evaluation_policy", "metrics"):
    assert a[key] == b[key], key
for x, y in zip(a["rankings"], b["rankings"], strict=True):
    for key in ("query_id", "known_relevant_doc_ids", "metrics"):
        assert x[key] == y[key], key
    assert [r["doc_id"] for r in x["top_documents"]] == [r["doc_id"] for r in y["top_documents"]], x["query_id"]
print(b["counts"], b["metrics"])
PY
```

預期 89/136 題計分、Recall@5 0.5843。這是重現性檢查，若不同請保留輸出並比對 run_manifest、版本、題號與排名。

## 3　啟動檢索與監控

兩種方法擇一。使用既有本機服務前先確認埠號和版本。只在自己的測試實例注入 422。

**WSL 直接啟動**　沿用上方終端機。停用該程序的外部指標與回饋庫，避免誤寫入。用 Ctrl+C 結束自己啟動的程序。

```bash
env -u TECHQA_ACTIVE_POINTER -u TECHQA_FEEDBACK_DB TECHQA_METRICS=1 \
  python -m uvicorn techqa_rag.serving.api:app --host 127.0.0.1 --port 8001
```

**Docker Compose 與 Grafana**　先執行 `docker info`。若 WSL 呼叫 Windows docker.exe，可在同一個 shell 先執行下列設定，讓 Windows 端取得環境變數。確認 Docker 能讀取掛載路徑。依[監控手冊](MONITORING.md)輸入臨時管理密碼、合併設定、啟動三個容器。不要公開含密碼的展開設定。

```bash
export WSLENV="${WSLENV:+$WSLENV:}UV_VERSION:TECHQA_INDEX_DIR/p:TECHQA_HF_HUB_CACHE/p:GRAFANA_ADMIN_PASSWORD"
```

**在第二個 WSL 終端機驗收**　切回 repo 根目錄。ready 為 200 才送搜尋。下列負載測試刻意送出一次無效 top_k。

```bash
API=http://127.0.0.1:8001
curl -fsS "$API/health/live"
curl -fsS "$API/health/ready"
curl -fsS "$API/v1/search" -H 'Content-Type: application/json' \
  -d '{"question":"How do I configure a storage pool?","top_k":2}' \
  | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d["release_id"],len(d["results"]),d["results"][0]["source_filename"])'
python3 scripts/monitor_load.py --port 8001 --count 5 --invalid-every 5
curl -fsS "$API/metrics" | grep '^techqa_requests_total'
```

首筆來源應為 nas8N1015738.txt。負載應為 4 次 200、1 次 422。加上前面的單次搜尋，無其他流量時 2xx 累計增加 5、4xx 增加 1。Compose 可再查看 [Targets](http://127.0.0.1:9090/targets) 與 [Grafana](http://127.0.0.1:3000/d/techqa/techqa-search)。WSL 單獨啟動只提供 metrics。

## 4　驗證發布與回滾

先在第一節的 Python 環境執行合成測試。測試以暫存檔模擬兩個版本，涵蓋未放行、損毀索引、拒絕損毀回滾目標與恢復原查詢結果。

```bash
python -m pytest -q tests/test_release_lifecycle.py tests/test_continuous.py
```

已部署環境先查 release_id、5xx、延遲和 readiness。只有確認與版本有關且取得人工批准，才依 [OPS-002](API.md#ops-002-本地發布與回滾) 核對 previous 及校驗碼、回復指標並重啟。再次比對 ready、版本與相同查詢。若舊檔損壞，保留現狀並從可信備份恢復整組產物。固定 Compose 不讀取外部指標。

## 5　故障排除

| 現象 | 檢查與處置 |
|---|---|
| live 200、ready 503 | 查看啟動日誌，檢查模型快取、掛載權限、維度及索引雜湊，重做第 2 節 |
| Docker 無法連線或變數缺失 | 確認 Desktop 引擎、WSL 整合、WSLENV 與路徑，再跑 compose config --quiet。可改走 WSL |
| Grafana 無資料 | 檢查 /metrics 是否 200、Prometheus 的 techqa target 是否 UP，建立流量後等兩次抓取。無請求時比例可能空白 |
| MLflow 找不到 run | 依 [CT 手冊](CONTINUOUS_TRAINING.md) 指向 ~/techqa-mlflow/tracking/mlflow.db，選實驗 TechQA CT-001。若訓練提前中止，先查 run 的 failure.json |
| DVC 缺檔或狀態不符 | 進入該 run 根目錄執行 dvc status，核對 .dvc 指紋。從配對的本機快取或可信備份恢復，僅有 .dvc 指標無法還原資料內容 |
| GPU OOM | 用 nvidia-smi 查可用顯存，保留失敗紀錄，避免多個 GPU 工作並行。依 CT 手冊移除 --cuda 另建 CPU run |
| Qdrant 連線問題 | 本機路徑直接使用 Parquet，無 Qdrant 依賴。先核對啟動的是本專案 API 與正確設定 |
| Gate FAIL | 保留報告、現役模型及索引，不登錄候選。用 [Phase B 報告](../reports/ct_001_phase_b.md) 比對相同分母與指標 |

## 6　恢復工作環境

保留 git commit、uv.lock、資料 manifest、完整資料與模型快取、DVC 產物、MLflow SQLite 與對應 artifacts。回饋資料庫與審核記錄分開保管，勿放入 Git。換機先還原對應路徑與權限，再依第 1 至 3 節逐項核對。重新建立依賴不會還原實驗資料。最終測試集維持封存。
