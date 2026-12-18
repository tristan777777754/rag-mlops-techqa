# TechQA RAG MLOps

以 IBM 技術支援文件為例，這個專案管理 RAG 的**檢索與發布流程**。FastAPI 從 195,348 個片段中找出相關證據，回傳文字、文件來源和版本。服務目前只做檢索，沒有生成式回答。

**一次被擋下的發布**　加入五筆人工審核回饋後，模型在前五名仍命中 52/89 題，但第一名命中從 36 題降到 33 題。兩項排序指標退步，品質檢查阻止候選登錄。現有 API 繼續使用預訓練 MiniLM 與配套索引。[查看完整實驗](reports/ct_001_phase_b.md)

[快速操作與故障排除](docs/RUNBOOK.md) · [五分鐘展示](docs/DEMO.md) · [API](docs/API.md) · [驗證報告](reports/doc_001.md) · [專案進度](TASK_TRACKER.md)

## 快速開始

在 WSL Ubuntu 的 Git checkout 根目錄使用 Python 3.14 和 uv。先用合成資料驗證品質門檻和回滾，無須下載語料、GPU 或 Docker。首次安裝依賴需要網路。

```bash
uv sync --locked
HF_HUB_OFFLINE=1 uv run --locked --no-sync pytest -q tests/test_continuous.py tests/test_release_lifecycle.py
```

已有模型與 Parquet 產物時，從 [RUNBOOK](docs/RUNBOOK.md) 啟動實際搜尋。Git 不含完整語料、訓練權重、使用者回饋庫或索引。

## 系統架構

![以實測數據重現搜尋、重訓、驗證與阻擋退步模型的四個步驟](docs/assets/techqa-demo.gif)

```mermaid
flowchart TD
    A["NVIDIA TechQA 快照 + IBM 原始人工標註"] --> B["資料稽核、去重、凍結切分"]
    B --> C["文件切塊與共享語料"]
    B --> D["Train 配對 + 人工核准回饋"]
    D --> E["DVC 資料版本 → MiniLM 微調"]
    E --> F["候選模型 + 重建的完整索引"]
    C --> F
    B -->|val| G["同一組題目與標註評估"]
    F --> G
    H["BM25 / Dense / Hybrid 基準"] --> G
    G --> I{"三項指標均未退步？"}
    I -->|否| J["保留目前版本"]
    I -->|是| K["MLflow 候選登錄"]
    G --> L["MLflow 實驗與報告"]
    K -.-> M["另行驗證相容性與人工批准"]
    C --> N["INDEX-001 固定模型與索引"]
    N --> O["FastAPI /v1/search"]
    O --> P["Prometheus → Grafana"]
    O -->|另行啟用與同意| Q["SQLite 回饋 → 人工複核"]
    Q --> D
```

Docker Compose 載入固定 INDEX-001。另有 [Active pointer 發布與回滾](docs/API.md#ops-002-本地發布與回滾) 路徑。微調 checkpoint 仍需部署相容性工作，候選登錄不會自動更換線上模型。

## 檢索品質

同一份凍結驗證集共 136 題。以有已知正向文件的 89 題計分，排除 45 題不可回答與 2 題缺少正例。以文件首次出現的名次計分，未評估拒答或生成品質。

| 方法 | Recall@5 | MRR@10 | nDCG@10 | 用途 |
|---|---:|---:|---:|---|
| BM25 | 0.5393 | 0.4582 | 0.4961 | 關鍵字基準 |
| MiniLM Dense | 0.5843 | 0.4761 | 0.5129 | INDEX-001 與品質門檻基準 |
| Hybrid RRF | **0.6292** | **0.5061** | **0.5498** | 離線比較，尚未部署 |
| MiniLM 微調 V1 | 0.5730 | 0.4558 | 0.4903 | 原始 284 組配對 |
| MiniLM 微調 V3 | 0.5843 | 0.4511 | 0.4892 | 284 組含五筆替換，未放行 |

[基準比較](reports/baseline_results.md) · [微調與延遲](reports/eval_002_candidate.md) · [訓練流程](docs/CONTINUOUS_TRAINING.md) · [回饋審核](docs/FEEDBACK.md)

## 監控與錯誤處理

![Grafana 顯示兩批搜尋、刻意注入的 4xx 與持續正常的指標抓取](docs/assets/grafana-monitoring.png)

2026-12-15 本機演練截圖。第二批 30 次請求包含 6 次刻意送出的無效輸入，產生 20% 的批次錯誤率。恢復正常輸入後，下一批 30 次均成功。圖中的百分比刻度與版本顯示後續已調整。[監控操作](docs/MONITORING.md) · [量測範圍與報告](reports/mon_001.md)

## 資料與授權範圍

NVIDIA 資料卡與 [MiniLM 設定](configs/dense.yaml) 標示 Apache-2.0。原始 IBM TechQA 文件的使用與再散布須另核對下載包中的授權條款。來源 contexts 僅作候選，以 [IBM 標註對齊結果](reports/data003_labels.md) 作為已知正例。訓練與驗證共用搜尋語料，題目和監督訊號按群組隔離。Frozen test 保留給最終評估。

以下保留各階段的重建指令。設計見 [PROJECT.md](PROJECT.md) 與 [EXECUTION_GUIDE.md](EXECUTION_GUIDE.md)。

## 開發環境

已在 WSL2 Ubuntu 使用 Python 3.14.4 驗證基本環境，細節記錄於 [reports/environment.md](reports/environment.md)。

在 VS Code 的 PowerShell 終端機輸入 `wsl` 進入 Ubuntu。確認目前位於專案根目錄，再執行：

```bash
source ~/.local/bin/env
uv sync --locked
```

`uv sync --locked` 依照 `pyproject.toml` 和 `uv.lock` 建立 `.venv` 並安裝套件。若尚未安裝 uv，依照 [官方安裝文件](https://docs.astral.sh/uv/getting-started/installation/) 在 Ubuntu 安裝，再執行上述命令。

確認工具可用：

```bash
uv run python --version
uv run ruff --version
uv run pytest --version
```

之後執行專案 Python 程式時，使用 `uv run python ...` 以選用專案虛擬環境。執行目前的離線依賴匯入測試與程式碼檢查：

```bash
uv run pytest -q
uv run ruff check .
uv run ruff format --check .
```

## 資料稽核

資料來源是 [NVIDIA TechQA-RAG-Eval](https://huggingface.co/datasets/nvidia/TechQA-RAG-Eval)，資料卡標示 Apache-2.0 授權，內容源自 [IBM TechQA](https://github.com/ibm/techqa)。`configs/data.yaml` 固定資料集 commit。於專案根目錄執行：

本次固定版本下載與雜湊驗證日期為 2026-11-25。資料卡寫 908 組問答，實際原始檔與載入結果均為 910 列；以實測為準。

```bash
uv run python scripts/audit_dataset.py
```

此命令下載該 commit 的 `train.json`、`corpus.zip`、資料卡與 `.gitattributes` 到 Git 排除的 `data/raw/`，計算來源檔 SHA-256，產生 [稽核報告](reports/dataset_audit.md)、`reports/dataset_audit.json`、`data/manifests/raw_snapshot.json` 與固定種子的 `data/manifests/relevance_review_sample.json`。人工審核表為 `reports/relevance_review.csv`，重跑稽核時會保留已填寫內容。包含原始問題、答案和 context 的審核包保存在 Git 排除的 `data/review/review_packets.json`。

執行指令會核對 pinned revision、來源 schema、原始 JSON 列數與 Datasets loader 列數。稽核報告將來源 contexts 視為待確認的 relevance 候選。原始檔案未納入 Git，其他機器可用相同 config 重新下載並核對 manifest 中的雜湊。

人工審核時，依 `query_id` 在本地審核包查 question、answer 和 contexts，將結果填入 `reports/relevance_review.csv`。可回答題判斷 context 是否切題及能否支持答案；不可回答題檢查標記是否合理，沒有 context 的兩個欄位填 `N/A`。每列填審核者與理由。判斷標準和待決事項見稽核報告的「人工審核樣本」。

37 筆樣本已填入逐筆初審結果，統計與爭議案例見 [審核摘要](reports/relevance_review_summary.md)。其中 34 筆為 AI 初審，不能視作新的人類 gold 標註。

## DATA-003：對齊原始人工標註

於 WSL 的 repo 根目錄執行：

```bash
uv run python -m scripts.extract_original_techqa
uv run python -m scripts.build_data003_labels
```

第一個命令取得固定版本的原始 TechQA 壓縮檔（約 2.96 GB），只抽出需要的問答、Technote 與授權檔到 Git 排除的 `data/raw/`。第二個命令核對兩份資料的版本、雜湊、題目、答案、正確文件及答案位置，產生 [595 筆正向 qrels](data/manifests/curated_upstream_qrels.csv)、[15 筆排除清單](data/manifests/data003_exclusions.csv)、[原始候選文件範圍](data/manifests/original_candidate_pools.json)與 [結果報告](reports/data003_labels.md)。重跑說明及限制見 [DATA-003 標註計畫](docs/DATA003_LABEL_PLAN.md)。

## DATA-002 題目切分

有固定版原始題目以及本地的 `data/processed/queries.parquet`、`qrels.parquet` 和已審查的 `near_duplicate_review.csv` 後，在 WSL 專案根目錄執行：

```bash
uv run python scripts/freeze_data002_split.py
```

此命令以 seed 42 分配 761 個群組，更新題目表的 `split`、`group_id` 並核對 [切分 manifest](data/manifests/split_manifest.json)。Train／val／test 為 638／136／136 題。審查 CSV 與 Parquet 為本地輸入，須備妥相同資料才能重跑。所有 split 共用搜尋語料。Training 與 negative mining 只使用 train 的題目與標註，validation 用於選型，test 留到最終評估。不可回答標記適用原始候選範圍，已知正向 qrels 的覆蓋也有限。

### 建立文件切塊

備妥本地 `data/processed/documents.parquet` 後，在 WSL 專案根目錄執行：

```bash
uv run python scripts/build_data002_chunks.py
```

`uv` 依鎖檔安裝 `tokenizers`。第一次執行會下載固定 MiniLM revision 的 `tokenizer.json`。輸出 `data/processed/chunks.parquet`，正文上限 200 tokens，目標重疊 32 tokens，embedding 輸入上限 256 tokens。腳本會保留既有輸出。

## EVAL-001 評估指標測試

```bash
uv run --locked pytest -q tests/test_retrieval_metrics.py
```

這組測試使用合成的文件 ID 與已知正向標註驗證單題 Recall、reciprocal rank 和二元 nDCG。把 chunk ID 映射成母文件 ID 後再傳入指標函式。函式保留每份文件第一次出現的位置，再取前 K 名。正式評估時，對有已知正向文件的題目取平均並記錄分母，另外統計不可回答與缺少正向標註的題數。第一個實際評估是 RET-001 的 BM25 validation baseline。

## RET-001 BM25 驗證集基準

備妥 `data/processed/` 下的 `chunks.parquet`、`queries.parquet`、`qrels.parquet` 後，在 WSL 的 repo 根目錄執行：

```bash
PYTHONPATH=src uv run --locked python scripts/run_baseline.py --retriever bm25 --split val
```

預設寫入 [BM25 報告](reports/baselines/bm25_val.json)。用 `--output` 指定其他路徑可保留既有報告。索引在記憶體中建立，並共用於全部評分題目。報告包含每題前十份不同文件、平均分數、資料與程式雜湊，以及評分分母。136 道驗證題中有 89 道具已知正向文件的可回答題納入評分。另有 45 道標為不可回答及 2 道缺少正向標註。報告僅衡量已知相關文件的檢索表現。

## INDEX-001 本地檢索套件

[`reports/index_001/bundle.json`](reports/index_001/bundle.json) 記錄 RET-002 的固定 MiniLM revision、向量索引、切塊語料和切分來源。備妥同目錄下的 `embeddings.parquet` 與 `embeddings.manifest.json`、repo 內的 `data/processed/chunks.parquet`，以及 WSL Hugging Face 快取中的固定版 MiniLM 模型。在 WSL 的 repo 根目錄執行下列指令，把 `index_path` 設成實際向量檔路徑。

```bash
index_path="$HOME/techqa-runs/minilm-base.WP7SOB/embeddings.parquet"
PYTHONPATH=src HF_HUB_OFFLINE=1 uv run --locked --offline --group dense \
  python -m scripts.verify_index_bundle --manifest reports/index_001/bundle.json \
  --embeddings "$index_path" --query "How do I configure a storage pool?"
uv run --locked --offline --group dense pytest -q tests/test_index_bundle.py
```

Smoke test 在 CPU 上執行，並核對首筆結果能對應到語料中的唯一 chunk 和文件。要從同一組產物重建 manifest，可用 `--build` 取代 `--query`，並以 `--manifest` 指定新的輸出檔。程式會拒絕覆寫既有 manifest。目前驗證範圍為固定 revision 的預訓練模型及完整本地 Parquet 索引。服務可呼叫 `techqa_rag.release.bundle.load_bundle`，以可信來源提供的 manifest 和明確的本地路徑載入。

## OPS-002 Staging release

在 WSL 的 repo 根目錄，用已驗收的 INDEX-001 索引建置 staging manifest。
下列路徑以任務追蹤表記錄的 WSL 索引副本為例。

```bash
stage_dir=$(mktemp -d /tmp/techqa-ops002.XXXXXX)
PYTHONPATH=src uv run --locked --no-sync python -m scripts.build_release_bundle \
  --release-id ops-002-minilm \
  --index-bundle reports/index_001/bundle.json \
  --embeddings "$HOME/techqa-runs/minilm-base.WP7SOB/embeddings.parquet" \
  --chunks data/processed/chunks.parquet \
  --documents data/processed/documents.parquet \
  --raw-snapshot data/manifests/raw_snapshot.json \
  --split-manifest data/manifests/split_manifest.json \
  --output "$stage_dir/release.json"
```

指令使用已安裝的專案環境，重算索引與資料指紋並驗證完整 manifest。
目前支援固定 revision 的預訓練模型與本地 Parquet 索引。輸出是 staging manifest，
包含資料與索引版本、artifact 路徑及 checksum。請保留原始 artifacts 供後續 smoke test 使用。

在 promotion 前，可用建包時記錄的 SHA-256 核對 staging manifest：

```bash
read -r -p "Staging manifest SHA-256: " expected_sha256
PYTHONPATH=src uv run --locked --no-sync python -m scripts.promote_release \
  --check-only --manifest "$stage_dir/release.json" \
  --expected-sha256 "$expected_sha256"
```

要一併預檢品質與人工批准，加入 `--quality-report path/to/quality.json` 和
`--approval path/to/approval.json`。品質報告沿用 OPS-001 release manifest 的欄位，
須為 validation、模型與索引檢查及品質 gate 都為 `PASS`，並與 staging 的
release、模型、索引、語料和 chunker 相符。批准 JSON 由審查者提供，包含
`schema_version: 1`、`decision: "approved"`、`approved_by`、
`release_manifest_sha256` 及 `quality_report_sha256`。兩個 hash 將批准綁定到審查時的檔案。
預檢驗證紀錄內容和 hash。請將批准紀錄保存在由審查者控制的位置。
經人工批准後，可將同一條指令的 `--check-only` 換成
`--activate-pointer /path/to/active.json`，並提供品質與批准檔。指定已存在的父目錄，
並將 staging manifest 保存在持久位置。切換會原子更新指標並保留上一版；
重新執行同一版本會保留原本的上一版紀錄。若出現 `active.json.lock` 衝突，
請先確認是否有另一個切換程序在執行。重新啟動搜尋服務以載入新版。
本地切換、回滾和故障演練見 [API 操作手冊](docs/API.md#ops-002-本地發布與回滾)。

## RET-002 Dense 驗證集基準

在 WSL 的 repo 根目錄執行。原版索引預設保存在 `~/techqa-runs/ret-002-base/`，請將 `embeddings.parquet` 和 `embeddings.manifest.json` 一起保留。首次建置需要下載 CPU 套件和 `configs/dense.yaml` 指定的固定版 MiniLM 模型。

```bash
out_dir="$HOME/techqa-runs/ret-002-base"
mkdir -p "$out_dir"
if [[ ! -e "$out_dir/embeddings.parquet" && ! -e "$out_dir/embeddings.manifest.json" ]]; then
  uv run --locked --group dense python scripts/embed_corpus.py \
    --output "$out_dir/embeddings.parquet"
fi
```

如果已經用 `base_dir="$(mktemp -d "$HOME/techqa-runs/minilm-base.XXXXXX")"` 開始重建，等建置完成後，在同一個 shell 執行 `out_dir="$base_dir"`，即可直接使用該份索引。日後重跑可將 `out_dir` 設為該目錄的完整路徑。如果目錄只剩其中一個索引檔，或需要用新的模型 revision 或語料重建，請選新目錄保留各版本。

用同一個 `out_dir` 跑 validation。這個指令會驗證完整語料覆蓋、chunks 雜湊與 Parquet 雜湊。報告會記錄實際使用的索引版本，可與同一索引量到的延遲一起引用。

```bash
PYTHONPATH=src uv run --locked --group dense python scripts/run_baseline.py \
  --retriever dense --split val --embeddings "$out_dir/embeddings.parquet" \
  --output "$out_dir/dense_val.json"
```

`dense` 依賴群組提供 Sentence Transformers、CPU PyTorch 和 NumPy。向量與 ID 存於 Parquet，旁邊的 manifest 記錄模型 revision、chunker 版本及輸入和輸出雜湊。查詢和 chunks 使用同一模型編碼，依 cosine similarity 取前十份不同文件。評估沿用 BM25 的 validation 題目及 qrels；已知相關標註的覆蓋限制仍適用。

## EVAL-002 Dense 候選評估

從 WSL 的 repo 根目錄執行。將原版路徑指向已完成的重建目錄，再傳入兩個微調索引的路徑：

```bash
PYTHONPATH=src uv run --locked --group dense python scripts/evaluate_candidate.py \
  --base "$HOME/techqa-runs/minilm-base.WP7SOB/embeddings.parquet" \
  --candidate-80 "$HOME/techqa-runs/minilm-smoke-02/embeddings.parquet" \
  --candidate-284 "$HOME/techqa-runs/minilm-284/embeddings.parquet"
```

程式先核對凍結的 validation 題目及索引檔雜湊。每組索引在 CPU 預熱三次後，依題目 ID 順序計時到取回五份不同文件，輸出題數、p50、p95 和索引版本。品質採用已知正向 qrels 計算文件級 Recall@1/5/10、MRR@10、nDCG@10，並顯示相對原版的差值。Top-1 相似度按 `is_impossible` 分組，輸出兩組的題數與 p10、p50、p90。完整結果和限制見[候選評估報告](reports/eval_002_candidate.md)。

## TRAIN-001 CPU smoke test

Run from the repository root in WSL. The pair builder selects 80 of the 284 eligible train pairs using seed 42. The trainer reads the train-only Parquet and
expects its sampling metadata in the same directory as `metadata.json`.
Choose a new output directory for each run.

```bash
uv run --locked python scripts/build_train_smoke_pairs.py --output "$HOME/techqa-runs/train001-pairs"
uv run --locked --group dense python scripts/train_embedding_smoke.py \
  --pairs "$HOME/techqa-runs/train001-pairs/train_pairs.parquet" \
  --output "$HOME/techqa-runs/minilm-smoke-02"
```

The script loads the baseline revision from `configs/dense.yaml`, runs one
epoch on CPU, and saves a reload-checked checkpoint and `smoke_run.json`.
This smoke test checks training and model serialization. Retrieval evaluation
requires encoding the corpus with the saved checkpoint.

### Validate the smoke checkpoint

From WSL, build a separate index using the saved checkpoint and run dense
validation against that index. Use a new output filename for each run.

```bash
run_dir="$HOME/techqa-runs/minilm-smoke-02"
uv run --locked --group dense python scripts/embed_corpus.py \
  --checkpoint "$run_dir/checkpoint" --output "$run_dir/embeddings.parquet"
PYTHONPATH=src uv run --locked --group dense python scripts/run_baseline.py \
  --retriever dense --split val --embeddings "$run_dir/embeddings.parquet" \
  --output "$run_dir/dense_val.json"
```

For an encoding sanity check, add `--limit 8` and use a separate output.
Validation requires a full corpus index. The manifest records the checkpoint
path and weights SHA-256 so query encoding uses the indexed model.

### Run with all eligible training pairs

Add `--all-pairs` to the pair builder to select all 284 eligible pairs.
Train from the same baseline revision with the same hyperparameters and
use a separate output directory for the resulting checkpoint.

```bash
uv run --locked python scripts/build_train_smoke_pairs.py --all-pairs \
  --output "$HOME/techqa-runs/train001-pairs-284"
uv run --locked --group dense python scripts/train_embedding_smoke.py \
  --pairs "$HOME/techqa-runs/train001-pairs-284/train_pairs.parquet" \
  --output "$HOME/techqa-runs/minilm-284"
```

### Import completed runs into local MLflow

Use a separate uv project with a locked MLflow dependency at
`~/techqa-mlflow`. From this repository in WSL, run:

```bash
uv run --locked --project "$HOME/techqa-mlflow" python scripts/log_training_run.py \
  --store "$HOME/techqa-mlflow/tracking" \
  "$HOME/techqa-runs/minilm-smoke-02" "$HOME/techqa-runs/minilm-284"
uv run --locked --project "$HOME/techqa-mlflow" mlflow server \
  --host 127.0.0.1 --port 5000 --no-serve-artifacts \
  --backend-store-uri "sqlite:///$HOME/techqa-mlflow/tracking/mlflow.db"
```

Open http://127.0.0.1:5000 and select **TechQA TRAIN-001**. The import
copies checkpoints and JSON reports to the local artifact store.

### OPS-001 quality gate

Run from the WSL repository root with the registered model's `model.safetensors`,
the evaluated index manifest, and the validation reports:

```bash
PYTHONPATH=src uv run --locked python scripts/check_quality_gate.py \
  --baseline reports/baselines/dense_val.json \
  --candidate "$candidate_report" \
  --candidate-index-manifest "$candidate_index_manifest" \
  --candidate-weights "$registered_weights"
```

Set the three shell variables to the corresponding local file paths. The gate
checks the model and index pairing, evaluation inputs, and the metric thresholds
in `configs/release.yaml`. Exit `0` means pass, exit `1` means quality regression,
and exit `2` means the CLI rejected the inputs.
