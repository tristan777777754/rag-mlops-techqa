# TechQA RAG MLOps — Task Tracker

> 更新日期：2026-12-20
> **目前階段：CT-001 本機展示驗收通過。INDEX-001 保持原版。**
> **下一步：維持 test 封存，另議最終 A/B 方案**。
> 指令與驗收見 [`EXECUTION_GUIDE.md`](EXECUTION_GUIDE.md)。**每次開工先讀本檔。**

## Dashboard（每次結束工作務必更新）

| 欄位 | 目前內容 |
|---|---|
| Active task | 無 |
| Status | CT-001 本機展示完成，未正式發布 |
| Completed | `20 / 20`（原清單 19 / 19，另依 EXECUTION_GUIDE Week 10 納入 DOC-001） |
| Current blocker | 本機展示無阻塞。V3 仍維持 FAIL |
| Last verified Git commit | `3878833` |
| Last passing tests | WSL 完整 pytest 87 passed，Ruff lint、格式和 uv lock --check 通過 |
| Next task after active | 確認最終評估方案，維持 test 封存 |
| Last session summary | INDEX-001 搜尋、Dense 重現、Grafana 8 面板查詢及合成回滾測試通過。 |

## 任務清單

> 將 `[ ]` 改為 `[x]` **必須附證據**。`GATE` 是決策點，不當作完成功能。請勿多個任務同時 `IN_PROGRESS`。

### Week 1：環境與資料稽核

- [x] **ENV-001** — 檢查 WSL2、GPU、Python、Docker；證據：`reports/environment.md`；驗收：列出實際版本與 GPU 可用/限制。Git clone 已驗證；PyTorch/CUDA 待後續補充。
- [x] **REPO-001** — 建立 Git、Python 鎖檔、README、.gitignore、pytest/ruff；證據：commits `f7cac19`、`464e3e4`、`153794e`，5 個 smoke tests 與 Ruff 檢查通過。
- [x] **DATA-001** — 下載 pinned TechQA，產生 audit markdown/json、抽樣 relevance 審核；證據：`reports/dataset_audit.md`、`reports/dataset_audit.json`、`data/manifests/raw_snapshot.json`、`reports/relevance_review.csv`、`reports/relevance_review_summary.md`、12 個測試通過、commits `24ebee2` 與 `49620ee`。34 筆為 AI 初審；來源標籤是否可作 gold 由 Gate A 另行判定。
- [x] **DATA-003**（`DONE`）— 對齊原始 TechQA 人工標註，建立可追溯的正向文件 qrels；證據：`data/manifests/original_techqa_snapshot.json`、`data/manifests/curated_upstream_qrels.csv`、`data/manifests/data003_exclusions.csv`、`data/manifests/original_candidate_pools.json`、`reports/data003_labels.md`、`docs/ADR-001-original-techqa-labels.md`。原始資料沒有逐列審核者身分；本地 34 筆 AI 初審只作保守排除。詳見 `docs/DATA003_LABEL_PLAN.md`。

### Week 2：資料合約與版本

- [x] **DATA-002**（`DONE`）— documents/queries/qrels/chunks 重建一致，題目切分已凍結；證據見 [切分 manifest](data/manifests/split_manifest.json)、[分組測試](tests/test_freeze_data002_split.py)及下方驗收紀錄。
- [x] **DATA-004**（`DONE`）— DVC 版本化 raw/processed；證據：`data/raw.dvc`、`data/processed.dvc` 與下方本機驗收紀錄。

### Week 3–4：三種 Baseline

- [x] **EVAL-001**（`DONE`）— 文件級 Recall、reciprocal rank、二元 nDCG；證據：專項 16 passed、全套 34 passed。
- [x] **RET-001**（`DONE`）— BM25 validation baseline；證據：[報告](reports/baselines/bm25_val.json)，重跑的分母、指標及逐題排名一致。
- [x] **RET-002**（`DONE`）— 預訓練 MiniLM dense baseline；證據：[報告與 index manifest](reports/baselines/dense_val.json)及下方驗收紀錄。
- [x] **RET-003**（`DONE`）— BM25 + Dense RRF Hybrid baseline。證據：[Hybrid validation 報告](reports/baselines/hybrid_val.json)、[三組 baseline 比較](reports/baseline_results.md)、[10 個案例](reports/baselines/hybrid_val_cases.md)。

### Week 5–6：訓練與實驗管理

- [x] **TRAIN-001**（`DONE`）— CPU embedding fine-tuning、checkpoint 重載、全量 validation、兩筆 MLflow runs；證據見下方驗收紀錄。
- [x] **EVAL-002**（`DONE`）— [候選評估報告](reports/eval_002_candidate.md) 與 [CLI](scripts/evaluate_candidate.py)。WSL 同一指令重跑三組品質、延遲及不可回答題診斷。
- [x] **OPS-001**（`DONE`）— 三組 baseline 與微調 run 可在 MLflow 比較，已登錄 `models:/techqa-embed/1`。品質 gate 的 PASS、FAIL、權重不符拒絕，以及[候選 release manifest](reports/ops_001/release_manifest.json)均已驗證。

### Week 7–8：部署與控制

- [x] **INDEX-001**（`DONE`）— RET-002 本地 Parquet [套件 manifest](reports/index_001/bundle.json)、[共用載入器](src/techqa_rag/release/bundle.py)、[相容性測試](tests/test_index_bundle.py)及下方 CPU 驗收紀錄。
- [x] **SERVE-001**（`DONE`）— 本版搜尋 API 範圍已驗收，包含 FastAPI `/v1/search`、health、空結果與 Docker Compose。證據見 [API 文件](docs/API.md)及下方紀錄。
- [x] **OPS-002**（`DONE`，本地發布演練）— [CPU CI 通過](https://github.com/tristan777777754/rag-mlops-techqa/actions/runs/49234128597)，staging、promotion、故障阻擋、API Active 載入與 rollback 證據見 [本地發布驗收](reports/ops_002_local_release.md)。正式發布需另外取得品質報告與人工批准。

  - Staging manifest 建置已在 WSL 使用 INDEX-001 實際產物驗證，輸出 SHA-256 為 `5897c66f4427bc8f8daa5100989d5292806898300330394fb5179105739282e5`。將輸入 manifest 的 `model_revision` 改為不相符的值時，CLI 拒絕且未建立輸出。重跑指令見 [README](README.md#ops-002-staging-release)。
  - WSL CPU smoke test 使用 INDEX-001 bundle（SHA-256 `1cd4293e3df6cea45e41e0ece645afc542841134f8fc2b7bca73483fc409e456`）載入 195,348 筆 384 維向量。固定問題 `How do I configure a storage pool?` 的首筆 chunk 為 `88e51d60eec4f6e29daefcb046fd314a01f5c6ad937c4efa76e2ca128d642c8a`，對應文件 `dedbe450690edff6e7bd7b1fc2c996ecb7386a5ba06d9e9b6e1694e612e788bc`，分數 `0.6019010544`。CLI 確認唯一對應。此驗收直接使用 INDEX-001 bundle，服務讀 staging release manifest 和 Active pointer 仍待實作。

  - Promotion checksum preflight 已在 WSL 驗證。實際 staging manifest 的 SHA-256 通過，CLI 測試確認正確與錯誤 checksum 都保留原 Active 內容。Ruff lint、52 檔格式通過；pytest 排除選用 dense 載入測試後為 48 passed、1 deselected。
  - 品質與批准預檢的合成測試涵蓋品質 gate FAIL、缺少批准、索引不符、批准 hash 不符及審查通過。所有案例驗證 Active 內容保持原樣。WSL Ruff lint、52 檔格式通過；pytest 排除選用 dense 載入測試後為 53 passed、1 deselected。
  - Active pointer 使用同目錄暫存檔原子替換。合成測試驗證有效升版保留上一版、重試保留回滾目標、審查失敗與替換錯誤均保留原指標。WSL Ruff 與格式通過；pytest 為 59 passed、1 deselected（選用 dense 載入）。未執行實際 release 升版。

### Week 9–10：監控、回饋與展示

- [x] **MON-001** — 2026-12-15 [Grafana/Prometheus 與受控負載實測](reports/mon_001.md) · [操作手冊](docs/MONITORING.md)
- [x] **MON-002** — 2026-12-16 [回饋與人工審核流程](docs/FEEDBACK.md) · [真人驗收與匯出證據](reports/mon_002.md)
- [x] **CT-001** — [Phase A 已驗收](reports/ct_001_phase_a.md) · [操作手冊](docs/CONTINUOUS_TRAINING.md) · [50 題審核結果](reports/ai50.md) · [Phase B 實驗完成](reports/ct_001_phase_b.md)，[本機展示通過](#ct001-demo)。
- [x] **DOC-001** — 2026-12-19 [README](README.md) · [操作手冊](docs/RUNBOOK.md) · [五分鐘展示](docs/DEMO.md) · [本機驗收紀錄](reports/doc_001.md)。

## Gate Journal（在推進下一階段前填寫）

| Gate | 必須回答的問題 | Decision | Evidence |
|---|---|---|---|
| A — data labels | contexts 能作為 relevant evidence 嗎？weak/gold 分得清楚嗎？ | `NO_GO_SOURCE_AS_GOLD` | `reports/relevance_review.csv`、`reports/relevance_review_summary.md`：1 筆明顯不切題、3 筆不確定、2 筆空答案及 34 筆 AI 初審；不能把 NVIDIA contexts 直接當 gold。`DATA-003` 另從原始 TechQA 人工標註核對並匯出 595 筆已知正向文件 qrels，來源與限制見 `reports/data003_labels.md`。 |
| B — evaluation | 無 leakage，baseline 在 fixed corpus + val qrels 上可重跑嗎？ | `PASS` | [實驗規約](docs/EXPERIMENT_PROTOCOL.md)、[三組 validation baseline 比較](reports/baseline_results.md)、WSL pytest 34 passed；沿用 DATA-003 已知正向文件的覆蓋限制。 |
| C — release | model/index 相容、品質/安全 gate pass、人工批准嗎？ | `PENDING` | — |

## 每次 Session Log（新一筆加在最上面）

<a id="ct001-demo"></a>

### 2026-12-20 CT-001 本機展示驗收

- 版本 3878833c98a8ee7aeb230909e1575d074bdcd099。依 [Runbook](docs/RUNBOOK.md) §1–2 使用 WSL 新環境、既備資料及快取，執行 uv sync --locked --group dense --offline、python -m pytest -q（87 passed）、ruff check .、ruff format --check .（81 檔）、uv lock --check --offline，均通過。
- verify_index_bundle 核對 INDEX-001（195348 × 384，CPU）。run_baseline --retriever dense --split val 產出 WSL 暫存 /tmp/tmp.XpSkzf1qBH/dense_val.json。與 [基準](reports/baselines/dense_val.json) 逐題文件排名、計分政策及指標一致。136 題中 45 不可回答、2 無正例，弱標籤計分 89 題。Recall@5 0.5843、MRR@10 0.4761、nDCG@10 0.5129。
- docker start techqa-mon-api-1 techqa-mon-prometheus-1 techqa-mon-grafana-1 恢復既有本機容器，未重建映像。live、ready 正常。Runbook §3 固定查詢回傳 2 筆，首段 88e51d60eec4 與 CLI 相同，API、Grafana 與 bundle SHA-256 均為 1cd4293e3df6cea45e41e0ece645afc542841134f8fc2b7bca73483fc409e456。
- 固定查詢前執行 python3 scripts/monitor_load.py --port 8001 --count 30 --invalid-every 5。24 次 200、6 次預期 422、0 次 5xx，成功空結果 0/24。用戶端 p50/p95 336.43/399.28 ms。Prometheus /api/v1/targets 為 up。讀 Grafana /api/dashboards/uid/techqa，經 techqa-prom 資料來源代理執行 8 個面板全部 10 條即時查詢，均成功。觀測 30 次、錯誤率 20%、抓取狀態 1，刷新設定 5s。未目視驗證版面。
- python -m pytest -q tests/test_release_lifecycle.py tests/test_continuous.py 另跑 17 passed（包含在完整套件內）。依 §4 使用合成回滾，未更動實際指標。V3 保留 FAIL。20/20 僅計本機任務清單，Week 10 frozen test A/B 未執行，待確認方案。未升版。
- 本輪僅更新 TASK_TRACKER.md。

### 2026-12-19 DOC-001 文件與展示

新增架構圖、實驗摘要動畫、監控截圖、展示講稿、履歷摘要、重現與故障處理手冊。[驗收紀錄](reports/doc_001.md)涵蓋新 WSL 環境的 87 項測試、INDEX-001 載入、真實 API、受控 422、合成回滾及 Git checkout 上的 dense val 重跑。89 題排名及指標一致。Compose config 通過，Desktop 引擎不可用，保留即時監控複驗。未改動現役版本或使用 frozen test。

### 2026-12-18 CT-001 Phase B 實驗收尾

核對 run-rmd6lccr 的模型權重與 MLflow 71 筆 Loss。使用相同的 71 組訓練批次在 eval 模式重測，原始 MiniLM 與 V3 的平均 Loss 分別為 0.079143 和 0.005951。驗證集 Recall@5 持平，MRR@10 與 nDCG@10 下降，維持 FAIL，保留 INDEX-001。依使用者決定略過逐題錯誤分析，未執行 Hard Negative Mining。提交前重跑 `python -m pytest -q` 共 87 passed，`ruff check .`、`ruff format --check .` 和 `uv lock --check` 均通過。

### 2026-12-18 CT-001 Phase B 完整驗證

執行 `python -m scripts.train_candidate --full --v3 --cuda`，run-rmd6lccr 使用 CPU 微調、GPU 編碼 195348 段。MLflow 1d4e198f9e694ef6863ac47a18e0b0d5 FINISHED，gate FAIL，未登錄或部署，未開啟 test。[完整結果與重現](reports/ct_001_phase_b.md)。DVC status 同步，核對模型、索引、驗證及程式指紋。python -m pytest -q 87 passed，ruff check .、ruff format --check .、uv lock --check 通過。

### 2026-12-18 CT-001 建立 feedback_dataset_v3

[重建與驗收](docs/CONTINUOUS_TRAINING.md)。WSL 產物 ~/techqa-runs/ct-001/dataset-v3/feedback_dataset_v3，DVC b73bc90299d52f9bdb4faa29f582a006.dir，Parquet SHA256 1bdbf4d4a2a8176fe2d54d74bb13a9f5b6bb539b924c33159bdedac0e6aaccbb。tristan 核准五筆，對比原版換段五筆（含三筆換文件），其餘 279 筆完全一致。DEV_Q093、TRAIN_Q545 題目首尾空白經既有流程移除。相較 v2 多換四段。所有配對屬 train，新增文件未改變凍結群組。DVC status 同步，python -m pytest -q 83 passed，ruff check . 與 ruff format --check . 通過。未訓練、未發布。

### 2026-12-18 CT-001 選擇性人工審核完成

`python3 -m scripts.review_ai50 list` 顯示 approved 4、pending 46。核對 proposals SHA256、題號和選取的 chunk ID，確認 tristan 核准第 29、33、47、48 題。第 2、16 題口頭暫緩。詳見[成果](reports/ai50.md)。未匯入或重訓。

### 2026-12-18 CT-001 訓練集 AI 初審

從 262 題、219 群組抽取 50 個不同群組，排除 DEV_Q011。原片段 13、同文件不同段 3、不同文件 8、保留 26。未核准或匯入訓練。WSL 執行 `python -m pytest -q` 80 passed，`ruff check .` 和 `ruff format --check .` 通過。已驗證 list、show 2 和 50 個唯一題號各有五個分數。詳見[清單](reports/ai50.md)。

### 2026-12-18 — CT-001 Phase A 使用者重跑驗收

- 使用者以 `bash scripts/ct_local.sh` 產生 `run-1p0n7xxa`。與 `run-6eh1vjas` 比對，V2 訓練資料、四筆抽樣、模型權重及 32 筆向量索引的 SHA256 均一致。
- MLflow 顯示 Finished，gate.json 與 tracking.json 均為 BLOCKED，candidate_version 為 null。未執行完整驗證或發布。[驗收證據](reports/ct_001_phase_a.md)

### 2026-12-17 — CT-001 Phase A 持續訓練

- 兩次 CPU smoke 產生相同的 V2 DVC 版本。4 筆 train 配對、1 步更新、32 個向量，MLflow 讀回 FINISHED，品質門檻 BLOCKED。完整候選登錄僅以隔離合成產物驗證，不更動線上版本。
- WSL pytest 79 passed，Ruff lint 與 69 個檔案格式、uv.lock、Bash 語法通過。[執行紀錄與限制](reports/ct_001_phase_a.md)

### 2026-12-16 — MON-002 真人審核與匯出

- DEV_Q011 評分 4/5，使用者選取第二名片段。pending 時匯出被阻擋，人工核准後匯出一筆 train 候選正例。以 WSL Python 核對檔名 SHA256、INDEX-001、凍結切分和唯讀 SQLite 紀錄，全部相符。[驗收報告](reports/mon_002.md)

### 2026-12-15 — MON-002 回饋收集與審核流程

- 新增需同意及認證的搜尋紀錄、回饋 API、SQLite、人工審核 CLI 和已核准候選匯出。只開放凍結 train 中符合條件的 388 筆題目。
- WSL 完整 pytest 67 passed，Ruff lint、63 個檔案格式及鎖檔通過。實際 INDEX-001 搜尋與回饋成功，隔離樣本維持 pending，匯出遭阻擋。核准及匯出只使用合成測試，尚待真人提交與審核。[驗證紀錄](reports/mon_002.md)

### 2026-12-15 — MON-001 服務監控、異常注入與恢復驗證

- 在 `bbfb7cb` 基礎上加入 FastAPI 搜尋指標、Prometheus 每 5 秒抓取、Grafana 八個面板及受控負載腳本。沿用 INDEX-001，未變更模型、索引或發布版本。
- WSL 執行 `HF_HUB_OFFLINE=1 "$UV_PROJECT_ENVIRONMENT/bin/python" -m pytest -q -rs`，63 passed。Ruff lint、58 個檔案格式、`uv lock --check` 和 Prometheus 設定檢查均通過。
- Docker Compose 演練先搜尋 1 次，再依序執行正常、異常、恢復三批各 30 筆。Prometheus 與 API 日誌核對共 91 筆，85 筆 HTTP 200、6 筆 422、零 5xx。異常批每第五筆刻意送出無效參數，錯誤率 6/30（20%）。恢復批 30/30 成功，無需回滾。
- 演練後將 Grafana 比例座標軸固定為 0～100%，版本顯示前 12 碼。修改後的 PromQL 已驗證，重新載入後的版面尚未目視確認。下一項為 MON-002。[操作手冊](docs/MONITORING.md) · [實測報告](reports/mon_001.md)

### 2026-12-14 — OPS-002 CPU CI 與本地發布演練

- GitHub Actions CPU CI 首次通過，commit `3d9867d` 的 Ruff lint、格式檢查及 pytest 均成功，測試結果為 46 passed、1 skipped。跳過的案例需要選用的 dense 依賴。[CI 執行紀錄](https://github.com/tristan777777754/rag-mlops-techqa/actions/runs/49234128597)
- 用實際 INDEX-001 產物建置 staging manifest，核對模型 revision、索引、語料、資料版本和 checksum。不相符的模型 revision 被拒絕。真實索引經 Active pointer 在 CPU 載入，readiness 回 200，固定 smoke 題命中原始 INDEX-001 的文件。
- Promotion 在 checksum、品質 gate 和人工批准均通過後原子切換 Active pointer，保留上一版。合成整合測試驗證品質 `FAIL` 被擋、向量維度錯誤時 readiness 和搜尋回 503、舊版文件受損時拒絕回滾，以及回滾後恢復原本的 API 版本和查詢結果。
- 用隔離指標和真實 INDEX-001 產物演練回滾。CLI 驗證及指標切換耗時 1.138 秒，服務隨後重新載入並查到原版文件。此耗時未包含服務重啟或模型載入。
- WSL 執行 `uv run --locked --no-sync ruff check .`、`uv run --locked --no-sync ruff format --check .` 與 `HF_HUB_OFFLINE=1 uv run --locked --no-sync pytest -q -rs`，lint 通過、55 個檔案格式通過、61 passed。OPS-002 實作已推送至 `codex/ops-002-cpu-ci`，[CPU CI](https://github.com/tristan777777754/rag-mlops-techqa/actions/runs/49241252654) 為 60 passed、1 skipped。正式發布仍須針對候選取得品質報告和人工批准。下一個任務為 MON-001。[API 操作手冊](docs/API.md#ops-002-本地發布與回滾) · [本地驗收報告](reports/ops_002_local_release.md)

### 2026-12-11 — SERVE-001 本地搜尋 API 驗收

- 使用者在 WSL 執行 `uv run --locked --group dense pytest -q`，46 項通過。修正匯入與格式後，Ruff lint 和 API 變更檔格式檢查通過，`uv run --locked --group dense pytest -q tests/test_serving_api.py` 為 5 項通過。鎖檔檢查通過。
- 使用者以 Docker Compose 在 `127.0.0.1:8001` 驗證 `GET /health/ready` 和 `POST /v1/search`，兩者皆回 HTTP 200。搜尋回傳兩筆含片段文字和來源檔名的結果，首筆 chunk ID 與 INDEX-001 smoke test 一致，分數為 `0.6019010544`。
- 使用者從 `/openapi.json` 確認 `GET /health/live`、`GET /health/ready`、`POST /v1/search` 均已登錄。容器啟動與重跑指令見 [API 文件](docs/API.md)。
- 使用者回報[空結果測試](tests/test_serving_api.py#L99)通過。測試以替代索引回傳零筆命中，確認 `POST /v1/search` 回 HTTP 200 和 `results: []`。
- 本版交付搜尋 API。不可回答問題的拒答行為留待 `/v1/answer` 實作時驗收。
- 使用者執行最終回歸 `uv run --locked --group dense pytest -q`，47 項通過。Ruff lint、兩個 API 變更檔的格式檢查及 `uv lock --check` 均通過。搜尋 API 範圍標記為完成。

### 2026-12-11 — INDEX-001 本地檢索套件

- **產物與來源**：[bundle.json](reports/index_001/bundle.json) 的 SHA-256 為 `1cd4293e3df6cea45e41e0ece645afc542841134f8fc2b7bca73483fc409e456`。WSL 索引副本 `~/techqa-runs/minilm-base.WP7SOB/embeddings.parquet` 及其 manifest 的 SHA-256 均與 [RET-002 validation 報告](reports/baselines/dense_val.json)一致。套件記錄固定模型與資料集 revision、語料與切分雜湊、seed 42。
- **CPU 測試**：WSL `uv run --locked --offline --group dense pytest -q` 為 41 passed，其中 7 個案例驗證套件載入、檢索及拒絕不相容產物。`uv run --locked --offline ruff check .`、變更檔的 Ruff 格式檢查及 `uv lock --check --offline` 通過。全 repo 格式檢查另外指出三個既有檔案有格式差異：`scripts/check_quality_gate.py`、`scripts/run_baseline.py`、`src/techqa_rag/evaluation/gates.py`。
- **本地 smoke test**：先用 [CLI](scripts/verify_index_bundle.py) 的 `--build` 產生 manifest，再執行 `PYTHONPATH=src HF_HUB_OFFLINE=1 uv run --locked --offline --group dense python -m scripts.verify_index_bundle --manifest reports/index_001/bundle.json --embeddings ~/techqa-runs/minilm-base.WP7SOB/embeddings.parquet --query "How do I configure a storage pool?"`。CPU 載入 195,348 筆 384 維向量，首筆 `chunk_id` 為 `88e51d60eec4f6e29daefcb046fd314a01f5c6ad937c4efa76e2ca128d642c8a`，分數 `0.6019010544`，程式確認 chunk 與文件能唯一對應。
- **範圍**：單筆自訂問題做功能驗證，未執行 frozen test 或計算新的評估指標。Gate C 仍為 `PENDING`。下一步為 SERVE-001，將共用載入驗證接到服務啟動與 readiness。

### 2026-12-09 — OPS-001 Registry 與品質 gate

- 使用者在本機 MLflow 登錄 `models:/techqa-embed/1`，來源為 `minilm-284` 的 run `3bb525e6ff5f413db93a5b2d20061d0d`，模型封裝位於該 run 的 `registry_model/`。本機封裝已重載並產出 `(1, 384)` 向量。Registry 版本尚未設定 alias。
- 使用者在 WSL 執行 [品質 gate CLI](scripts/check_quality_gate.py)，依 [門檻設定](configs/release.yaml) 比較 RET-002 基準和該 run 的 `dense_val.json`。兩份報告均為 validation，136 題中有 89 題依已知正向文件 qrels 計分。
- 實際候選 `FAIL`（exit `1`）。Recall@5、MRR@10、nDCG@10 的差值分別為 `-0.0112`、`-0.0203`、`-0.0226`。基準報告對自身 `PASS`（exit `0`），驗證零差值門檻。
- Registry 權重 SHA-256 與 `embeddings.manifest.json` 的 `model_revision` 一致。加入配對檢查後，在 WSL 用原版對候選重跑得到 `FAIL`（exit `1`），以同一候選報告互比得到 `PASS`（exit `0`），提供錯誤權重檔則被拒絕（exit `2`）。`uv run --locked ruff check scripts/check_quality_gate.py` 通過。
- 在 WSL 經本機 MLflow 查詢並確認三筆 baseline 皆為 `FINISHED`，五項 `val_*` 指標與上傳報告和 repo 原始 JSON 一致。BM25：`968f56a409d74e1bbb00337b21ff3cce`，Dense：`c5adcb1b08b54b718de096e7473c4f63`，Hybrid：`c764d26ffe9c47cb8ffae90e503a898e`。
- [候選 release manifest](reports/ops_001/release_manifest.json)已與 MLflow Registry 的來源 run、候選 validation 報告、索引 manifest 及 Registry 權重 SHA-256 核對。配對通過，品質 gate 為 `FAIL`，核准狀態為 `not_approved`，Registry 無 alias。

### 2026-12-08 — EVAL-002 完整 CLI 驗收

- 依 [README 指令](README.md#eval-002-dense-候選評估) 用三份原索引執行。各組 136 題計時、89 題品質計分、45／91 題分組。三組品質及 Top-1 分位數均重現至小數第四位，索引版本與原量測一致。
- 完整 CLI 的 p50／p95 依原版、80 組、284 組順序為 124.54／144.70、126.11／139.62、125.75／152.15 ms。

### 2026-12-08 — EVAL-002 候選報告

- 依 README 指令在 WSL 實跑 `scripts/evaluate_candidate.py`。三組各跑 136 題，索引版本皆與報告一致。原版、80 組及 284 組的 p50／p95 分別為 124.50／143.73、125.91／148.82、125.32／148.05 ms。
- 使用者在 WSL 重建原版索引並核對原始雜湊，完成三組各 136 題的延遲量測及 45／91 題的 Top-1 相似度診斷。原版 p50／p95 為 127.29／145.53 ms，兩個候選品質都低於原版。
- 已整理[候選報告](reports/eval_002_candidate.md)。本次依使用者貼出的 WSL 輸出記錄，文件整理未重跑 Python 測試。

### 2026-12-07 — TRAIN-001 MLflow 驗收完成

- **Evidence:** 本機 SQLite 的 `TechQA TRAIN-001` 實驗中，80 筆 run `4ef56701d3b54dc7abca0eb6d35cfa83` 與 284 筆 run `3bb525e6ff5f413db93a5b2d20061d0d` 均為 `FINISHED`。
- **Validation:** 核對 20／71 步、89 題計分分母、五項 validation 指標與本機 artifact。兩筆都包含 checkpoint 權重、`dense_val.json`、`smoke_run.json` 和索引 manifest。
- **Next:** EVAL-002 比較原版和候選的品質及延遲。保留兩輪負結果供追溯。

### 2026-12-07 — TRAIN-001 284 筆候選 validation

- **Evidence:** 使用者在 WSL 使用全部 284 組 train 配對，以 CPU、seed 42、batch 4、learning rate 2e-5 完成 1 epoch、71 次 optimizer 更新；checkpoint 重載成功。產物在 `/home/tristan/techqa-runs/minilm-284/`，含 `smoke_run.json`、`dense_val.json` 及 195,348 筆向量的索引與 manifest。
- **Validation:** 三份報告共有四項相同的輸入資料雜湊與相同評分政策，136 題中 89 題納入計分。284 筆候選的 Recall@1/5/10 為 0.3820／0.5730／0.5955，MRR@10 為 0.4558，nDCG@10 為 0.4903。相較 80 筆版本，Recall@1、MRR@10 與 nDCG@10 回升，Recall@5/10 持平；五項仍低於 RET-002。
- **Provenance:** 評估 commit `ca0d5b876d9167a8b0b905209f6193f7d743906c`；checkpoint 權重 SHA-256 `588913e2f4ffc1c7f61a19ffc71f9ade34ba52456f4cc803e2689fb75f2f1267`；index manifest SHA-256 `9e9a6d1d43dbafd9f2189597611f6c797c4cd5152b9be5d27203d3c09fc484e8`。
- **Scope:** 單一 seed；資料筆數與更新步數同時增加。兩個候選保留為負結果，MLflow run 待補。

### 2026-12-07 — TRAIN-001 微調候選 validation 退步

- **Evidence:** 使用者在 WSL 建立 195,348 筆候選向量並執行 dense validation，報告為 `/home/tristan/techqa-runs/minilm-smoke-02/dense_val.json`。基準是 [RET-002](reports/baselines/dense_val.json)。
- **Validation:** 兩份報告的 chunks、queries、qrels、split manifest 雜湊一致，評分分母 89／136。Recall@1/5/10 為 0.3483／0.5730／0.5955，MRR@10 為 0.4442，nDCG@10 為 0.4819。相對 RET-002，五項差值依序為 -0.0562／-0.0113／-0.0337／-0.0319／-0.0310。
- **Scope:** 單一 seed 42、80 筆 train 配對、1 epoch、20 步。保留負結果；尚無 MLflow run 或正式訓練驗收。兩份報告的檢索入口程式雜湊不同。

### 2026-12-07 — TRAIN-001 CPU smoke test 通過

- **Validation:** 使用者在 WSL 執行 `build_train_smoke_pairs.py` 與 `train_embedding_smoke.py`。284 組候選抽樣 80 組，完成 20 次 optimizer 更新，checkpoint 重新載入成功。
- **Evidence:** `/home/tristan/techqa-runs/minilm-smoke-02/checkpoint`、同目錄 `smoke_run.json`。
- **Next:** 為該 checkpoint 建立相容的文件索引，評估同一 validation split。

### 2026-12-05 — Gate B 通過，TRAIN-001 開始

- **Evidence:** [實驗規約](docs/EXPERIMENT_PROTOCOL.md)、[baseline 比較](reports/baseline_results.md)。三組 baseline 的四項輸入雜湊及 89 題計分標註一致。
- **Validation:** 使用者在 WSL 執行 `uv run --locked pytest -q`，結果為 34 passed in 12.29s。切分稽核確認同一 group 沒有跨 split。417 組 train 文件正向配對中，284 組有單一 chunk 完整涵蓋答案，以 seed 42 抽樣 80 組。
- **Next:** 使用 CPU 跑 MiniLM smoke test，記錄設定、loss 和 checkpoint。

### 2026-12-04 — RET-003 Hybrid baseline 驗收完成

- **Evidence:** [Hybrid validation 報告](reports/baselines/hybrid_val.json)、[三組 baseline 比較](reports/baseline_results.md)、[10 個案例](reports/baselines/hybrid_val_cases.md)。
- **Validation:** 使用者在 WSL 以 `uv run --locked --group dense` 執行 `scripts/run_baseline.py --retriever hybrid`，使用 RET-002 的全量向量。Validation 共 136 題，89 題納入評分。Recall@1/5/10 為 0.4045／0.6292／0.6854，MRR@10 為 0.5061，nDCG@10 為 0.5498，與排名融合試算一致。
- **Next:** 完成 Gate B 評估審查後，接續 `TRAIN-001`。


### 2026-12-04 — RET-002 Dense baseline 驗收完成

- **Evidence:** `reports/baselines/dense_val.json` SHA-256 `159b1d710338ca789dc8b69402b2f250184686d0c70f50cbc76109a174bfa405`。內含模型 revision、195,348 筆索引 manifest、CPU 套件版本與 lockfile 雜湊。
- **Metrics:** Validation 136 題中 89 題納入評分，45 題標為不可回答，2 題缺少正向標註。Recall@1/5/10 為 0.4045／0.5843／0.6292，MRR@10 為 0.4761，nDCG@10 為 0.5129。與 BM25 的 chunks、queries、qrels、切分 manifest 雜湊一致。
- **Validation:** WSL 用 README 的 `uv run --locked --group dense` 指令重跑評估，沿用既有全量向量，逐題排名、分數及指標與試跑一致。鎖定環境重建 8 筆向量並驗證 ID、384 維和 SHA-256。BM25 以 `uv run --locked` 重跑，逐題排名與分數一致。34 個 pytest 測試及 Ruff lint／format、`uv lock --check` 通過。
- **Scope:** 全量向量沿用先前臨時環境產物。這次鎖定環境的重建驗證為 8 筆。凍結 test split 未執行。

### 2026-11-30 — RET-001 BM25 baseline 驗收完成

- **Evidence:** `reports/baselines/bm25_val.json` SHA-256 `cefaa9781b1de5ffea804a323387067690889ec719ba3b93960e3519bf8a6056`，含固定資料版本、seed 42、切分與語料雜湊、chunker 版本、BM25 設定及逐題排名。
- **Metrics:** Validation 136 題中，89 題具已知正向文件並納入評分，45 題標為不可回答，2 題缺少正向標註。文件級 Recall@1/5/10 為 0.3933／0.5393／0.6180，MRR@10 為 0.4582，nDCG@10 為 0.4961。
- **Validation:** WSL 以 `PYTHONPATH=src uv run --locked python scripts/run_baseline.py --retriever bm25 --split val` 重跑並比對報告，分母、五項指標及 89 題排名一致。`uv run --locked pytest -q` 為 34 passed，Ruff lint／format 及 `uv lock --check` 通過。
- **Changed files:** `scripts/run_baseline.py`、`src/techqa_rag/retrieval/`、報告、`README.md`、`TASK_TRACKER.md`。
- **Next:** `RET-002`。此輪只評估已知標註文件的檢索表現，凍結 test split 未執行。

### 2026-11-30 — EVAL-001 指標驗收完成

- **Changed files:** `src/techqa_rag/`、`tests/test_retrieval_metrics.py`、`pyproject.toml`、`README.md`、`TASK_TRACKER.md`。
- **Validation:** WSL 執行 `uv run --locked pytest -q tests/test_retrieval_metrics.py` 為 16 passed，`uv run --locked pytest -q` 為 34 passed；`uv run --locked ruff check .`、`uv run --locked ruff format --check .` 和 `uv lock --check` 通過。
- **Scope:** 合成 fixture 驗證文件排序、重複、空排名、截斷及缺正向標註。使用固定輸入，無隨機抽樣、真實 split 或模型／索引產物。
- **Next:** `RET-001`，以凍結 validation split 跑 BM25，依 DATA-003 已知正向文件標註記錄評估分母。

### 2026-11-26 — DATA-004 DVC 本機驗收完成

- **Version:** WSL 執行 `uv run --locked dvc --version`，回傳 `3.67.1`。
- **Raw snapshot:** `data/raw.dvc` 記錄 9 個檔案，共 343,604,522 bytes。已核對 cache 目錄清單，涵蓋 NVIDIA TechQA-RAG-Eval revision `0b5bbc84b7f07d6d09d063130e90b716d8d4a32a` 與原始 TechQA revision `60437bc79ab217679682217598a3693cab78365b`。目錄雜湊為 `c1158f57e9cb2e4f22c7ea91b9984b1d.dir`。
- **Processed snapshot:** `data/processed.dvc` 記錄 `documents.parquet`、`queries.parquet`、`qrels.parquet`、`chunks.parquet`，共 128,950,979 bytes。目錄雜湊為 `4abe105326eb1ddc092dd6444ef9a160.dir`。已核對 cache 清單只有這 4 個檔案，`.dvcignore` 排除 `data/processed/rebuild_tables/` 與 `data/processed/near_duplicate_review.csv`。
- **Validation:** `uv run --locked dvc status` 回傳 `Data and pipelines are up to date.`。`uv run --locked dvc data status` 顯示兩個新增的 DVC 快照待 Git 提交，無缺失的 cache 項目。 `uv lock --check` 通過，`uv run --locked pytest -q` 為 18 passed，`uv run --locked ruff check .` 通過，`uv run --locked ruff format --check .` 確認 22 個檔案格式符合規範。
- **Status change:** DATA-004 `TODO → DONE`，本機驗收通過。`.dvcignore` 與兩份 DVC 指標待 Git 提交。本次未驗證從另一台機器拉取資料。下一項為 EVAL-001。

### 2026-11-26 — DATA-002 重建驗收完成

- **Rebuild:** 使用者在 WSL 執行 `uv run python scripts/build_data002_tables.py --output-dir data/processed/rebuild_tables`，再以重建的 `documents.parquet` 作為 `scripts/build_data002_chunks.py` 的輸入，將切塊寫入同一重建目錄。
- **Validation:** 使用者提供的比對輸出顯示，28,481 份文件、910 道題目與 595 筆正向 qrels 的內容和欄位型別一致。195,348 個 chunks 通過 Arrow `equals(check_metadata=True)`，內容、順序與 metadata 一致。
- **Provenance:** 資料來源為 `nvidia/TechQA-RAG-Eval` revision `0b5bbc84b7f07d6d09d063130e90b716d8d4a32a`。凍結切分使用 seed 42，train／val／test 為 638／136／136 題。切分 manifest SHA-256 為 `74b87dc927c77cc7af1c454a16a5211fe37e850058e35a3a51a293b42c9a4ed5`。
- **Status change:** DATA-002 `IN_PROGRESS → DONE`。下一項為 DATA-004，DVC 追蹤正式產物時排除重建驗收副本 `data/processed/rebuild_tables/`。

### 2026-11-26 — DATA-002 文件切塊

- **Evidence:** 在 WSL 以 `uv run python scripts/build_data002_chunks.py` 處理 28,481 份文件，輸出 `data/processed/chunks.parquet`，共 195,348 塊。最大正文與 embedding 輸入分別為 200 與 256 tokens。MiniLM tokenizer 的固定 revision 與 SHA-256 存於 Parquet metadata。
- **Validation:** 讀回並驗證全部 chunk ID 唯一、正文與母文件 offset 一致，且涵蓋全部文件。18 個測試、Ruff 與鎖檔檢查通過。
- **Next:** DATA-002 維持進行中，待將前段正規化流程收進正式入口並完成整體驗收。

### 2026-11-26 — DATA-002 題目切分凍結

- **Evidence:** `scripts/freeze_data002_split.py` 更新本地 `queries.parquet` 並產生 `data/manifests/split_manifest.json`，SHA-256 為 `74b87dc927c77cc7af1c454a16a5211fe37e850058e35a3a51a293b42c9a4ed5`。以 seed 42 分配 761 組。Train／val／test 具正向 qrel 的題數為 417／89／89，不可回答題數為 210／45／45。
- **Validation:** WSL 重跑切分雜湊相同，反轉輸入順序結果相同，同組未跨 split。 `uv run pytest -q` 為 18 passed，Ruff lint／format 和 `uv lock --check` 通過。
- **Next:** DATA-002 維持進行中，待建 `chunks.parquet` 與整體驗收。

### 2026-11-25 — DATA-003 原始人工標註對齊完成

- **Goal:** 取得可追溯、可重建的原始 TechQA 文件級正向標註，並核對 NVIDIA 版本，保守排除異常列。
- **Changed files:** 新增 `.gitattributes`、`scripts/extract_original_techqa.py`、`scripts/build_data003_labels.py`、`tests/test_data003_labels.py`、`docs/ADR-001-original-techqa-labels.md`、`data/manifests/original_techqa_snapshot.json`、`data/manifests/curated_upstream_qrels.csv`、`data/manifests/data003_exclusions.csv`、`data/manifests/original_candidate_pools.json`、`reports/data003_labels.md`、`reports/data003_labels.json`；更新 `docs/DATA003_LABEL_PLAN.md`、`reports/relevance_review.csv`、`reports/relevance_review_summary.md`、`README.md`、`TASK_TRACKER.md`。
- **Commands executed and actual results:** 原始壓縮檔與 NVIDIA 固定版本均通過 SHA-256 核對；910 題的來源欄位一致，610 題可回答題的正確文件文字一致。11 題答案位置異常、4 題本地初審有疑慮，共排除 15 題，匯出 595 筆正向 qrels。重跑標註產物 SHA-256 完全一致，並以 `.gitattributes` 固定 Git 文字產物的 LF 換行。`uv run pytest -q` 為 17 passed；`uv run ruff check .`、`uv run ruff format --check .`、`uv lock --check`、`git diff --check` 均通過。
- **Evidence:** `reports/data003_labels.md` 和 `.json` 記錄來源版本、雜湊、逐類計數及限制；`data/manifests/data003_exclusions.csv` 記錄 15 題排除原因。原始檔在 Git 排除的 `data/raw/`。
- **Blocker / risks:** 原始資料未釋出逐列審核者資訊。595 筆僅為已知正向文件，沒有完整負標籤或本專案固定 split；300 題不可回答只適用原始候選文件範圍。不可用這些標籤直接宣稱完整 corpus 的 gold-based 評估。
- **Status change:** DATA-003 `IN_PROGRESS → DONE`；完成數 `3 / 19 → 4 / 19`。Gate A 對 NVIDIA contexts 直接作 gold 的 `NO_GO_SOURCE_AS_GOLD` 決策不變。
- **Next single task:** `DATA-002` 建立正式資料合約與文件、問題、qrels、chunks 的固定分組切分及洩漏測試。

### 2026-11-25 — Gate A 保守決策與 DATA-003 啟動

- **Goal:** 保留來源標籤的弱標籤屬性，開始建立可追溯的人工確認 qrels。
- **Changed files:** 更新 `TASK_TRACKER.md`、`README.md`；新增 `docs/DATA003_LABEL_PLAN.md`。
- **Commands executed and actual results:** 核對 DATA-001 審核摘要與執行指南。25 筆有參考答案題中 1 筆 context 明顯不切題、3 筆不確定；另有 2 筆可回答但答案空白。34 筆為 AI 初審，無法當成獨立人類驗證集。本次只更新工作文件，未執行新的資料處理程式或測試。
- **Evidence:** `reports/relevance_review.csv`、`reports/relevance_review_summary.md`；使用者於本次對話指定開始 `DATA-003`。
- **Blocker / risks:** 尚無足夠人類確認的 qrels，不能對 TechQA 聲稱有效的 gold-based retrieval 指標；不確定的題目需排除或複核。
- **Status change:** Gate A 記 `NO_GO_SOURCE_AS_GOLD`；`DATA-003` 設為 `IN_PROGRESS`，完成數仍為 `3 / 19`。
- **Next single task:** 建立每筆候選標註的來源、審核者、判斷與狀態欄位，再由人逐筆確認可採用的 qrels。

### 2026-11-25 — DATA-001 完成狀態校正

- **Goal:** 依使用者完成確認，將已交付的 DATA-001 稽核狀態記為完成。
- **Changed files:** 更新 `TASK_TRACKER.md`、`README.md`。
- **Commands executed and actual results:** 核對稽核報告、原始檔雜湊、37 筆逐筆審核表與摘要，先前 `uv run pytest -q` 為 12 passed；DATA-002 的正規化檔與 split manifest 尚未建立。
- **Evidence:** 稽核與審核交付見 DATA-001 任務列；使用者於本次對話明確確認「DATA 001 做好了」。
- **Blocker / risks:** 34 筆由 AI 初審，不能宣稱已有獨立人類 gold labels。Gate A 仍為 `PENDING`，不得直接將來源 contexts 當 gold qrels。
- **Status change:** DATA-001 `IN_PROGRESS → DONE`；完成數 `2 / 19 → 3 / 19`。Gate A 狀態不變。
- **Next single task:** 做 Gate A 書面決策，決定先進 `DATA-003` 或直接進 `DATA-002`。

### 2026-11-25 — DATA-001 抽樣 AI 初審

- **Goal:** 依問題、參考答案、來源 context 與 corpus 候選文件逐筆審核 37 筆固定抽樣。
- **Changed files:** 更新 `reports/relevance_review.csv`、`README.md`、`TASK_TRACKER.md`；新增 `reports/relevance_review_summary.md`。本地檢索輔助程式保存在 Git 排除的 `data/review/`。
- **Commands executed and actual results:** 對照 25 筆可回答題的提供文件，並對 10 筆不可回答題在 28,481 個 corpus 文件中做詞彙候選搜尋。25 筆有參考答案題的 context 切題性為 21 `yes`、1 `no`、3 `unsure`；10 筆不可回答題的標記有效性為 1 `no`、9 `unsure`；另 2 筆空答案題 context 相關但無答案可核對。重跑 `uv run python scripts/audit_dataset.py` 成功，審核 CSV 的 Git blob hash 前後同為 `2b83b70ad7f42625493f367cf92875da609241cf`，37 列及必填審核欄位均通過檢查。
- **Evidence:** `reports/relevance_review.csv` 保留每筆判斷、理由與審核者；`reports/relevance_review_summary.md` 記錄重大案例。前三筆由 Tristan 在 Codex 協助下確認，其餘 34 筆明記為 AI 初審。
- **Blocker / risks:** `DEV_Q176` 文件與問題不切題；`DEV_Q127` 雖標為不可回答，corpus 卻提供指定公告的查找連結。`TRAIN_Q196` 有修補候選但連結擷取不完整，維持不確定。AI 初審不能取代人類複核，也不能因此把來源標記當 gold label。
- **Status change:** `IN_PROGRESS` 維持，Gate A `PENDING`。
- **Next single task:** 人類複核爭議案例及樣本判斷，決定 Gate A；若錯標獲確認，進入 `DATA-003`。

### 2026-11-25 — DATA-001 固定來源與完整稽核

- **Goal:** 完成可重跑的資料、corpus 稽核與人工 relevance 抽樣準備。
- **Changed files:** 新增 `scripts/audit_dataset.py`、`tests/test_audit_dataset.py`、`data/manifests/raw_snapshot.json`、`data/manifests/relevance_review_sample.json`、`reports/dataset_audit.json`、`reports/relevance_review.csv`；更新 `reports/dataset_audit.md`、`README.md`、`.gitignore`、`pyproject.toml`、`scripts/inspect_dataset.py`（格式化）、`TASK_TRACKER.md`。
- **Commands executed and actual results:** `uv run python scripts/audit_dataset.py` 取得固定 revision `0b5bbc84b7f07d6d09d063130e90b716d8d4a32a`，驗證 `train.json` 910 列、`corpus.zip` 28,481 個檔案、496 個來源 context 版本與 corpus 同名同內容；重跑後結果一致。
- **Evidence:** 原始檔 SHA-256 與檔案大小見 `data/manifests/raw_snapshot.json`；資料品質統計見 `reports/dataset_audit.md` 和 `.json`；固定 seed 的 25 筆可回答、10 筆不可回答及 2 筆空答案異常見 `data/manifests/relevance_review_sample.json`；`reports/relevance_review.csv` 尚未填寫。
- **Blocker / risks:** 資料卡寫 908 組問答，實際 raw JSON 與 loader 都是 910 列。29 組重複問題與 2 筆可回答但空答案需審慎處理。未有人工作答，不能宣稱 context 是 gold evidence 或通過 Gate A。
- **Status change:** `IN_PROGRESS` 維持；待人工審核與 Gate A 決策。
- **Next single task:** 由人依本地 `data/review/review_packets.json` 填寫 37 筆 `reports/relevance_review.csv`，彙整支持比例與錯誤案例，再決定 Gate A。

### 2026-11-25 — DATA-001 重複群組欄位比對

- **Goal:** 檢查 29 組相同問題文字的 contexts、答案字串與不可回答標記是否一致。
- **Changed files:** 使用者更新 `scripts/inspect_dataset.py`；本次更新 `reports/dataset_audit.md`、`TASK_TRACKER.md`。
- **Commands executed and actual results:** 使用者回報 29 組逐組比較結果。20 組的 contexts 清單與 `is_impossible` 相同，其中 6 組答案字串相同、14 組不同；另 9 組 contexts、答案字串與 `is_impossible` 都不同。答案經首尾空白處理後比較，尚未審核語義是否相同。
- **Evidence:** 使用者提供的 29 行比較輸出；`reports/dataset_audit.md` 保存每組 ID 與三欄比較結果。
- **Blocker / risks:** 同一問題文字可能配上不同 context 與可回答性標記。資料切分與評估政策需考慮這些群組，答案差異原因仍待審核。
- **Status change:** `IN_PROGRESS` 維持；DATA-001 尚未驗收。
- **Next single task:** 檢查 9 組標記不同的來源記錄及 context 數量。

### 2026-11-25 — DATA-001 空答案配對 context 比對

- **Goal:** 比對兩組空答案配對的 context 來源與內容指紋。
- **Changed files:** 使用者更新 `scripts/inspect_dataset.py`；本次更新 `reports/dataset_audit.md`、`TASK_TRACKER.md`。
- **Commands executed and actual results:** 使用者回報 `TRAIN_Q285` 與 `DEV_Q094` 均指向 `swg21638268.txt`，context 文字 SHA-256 均為 `3050b46301647fd661df65fb9719c524b6e0214f65e4d656ee410936bd03440e`；`TRAIN_Q299` 與 `DEV_Q014` 均指向 `swg21138332.txt`，SHA-256 均為 `ecad2a4b2bf1565824719657565af1a68e53931d6b2f7115453ce73116f0b965`。每組問題文字亦相同，但 DEV 前綴記錄的答案為空。
- **Evidence:** 使用者提供的 `context source` 輸出與 `reports/dataset_audit.md` 中的配對表。
- **Blocker / risks:** 其餘重複群組的 context 與答案關係、空答案成因及標註政策仍待核對。資料切分時需考慮這兩組相同問題與 context 的關係。
- **Status change:** `IN_PROGRESS` 維持；DATA-001 尚未驗收。
- **Next single task:** 彙總所有重複問題群組的 context 與答案差異。

### 2026-11-25 — DATA-001 空答案配對欄位檢查

- **Goal:** 補齊空問題數與兩組空答案配對的基本欄位統計。
- **Changed files:** 使用者更新 `scripts/inspect_dataset.py`；本次更新 `reports/dataset_audit.md`、`TASK_TRACKER.md`。
- **Commands executed and actual results:** 使用者執行 `uv run python scripts/inspect_dataset.py`，回報 `empty questions: 0`、`duplicate question groups: 29`。`TRAIN_Q285`、`TRAIN_Q299` 的答案分別有 172、433 個字元，配對的 `DEV_Q094`、`DEV_Q014` 答案均為 0 字元。四筆的 `is_impossible` 都是 `False`，每筆有 1 個 context。
- **Evidence:** 使用者提供的完整終端機輸出與 `reports/dataset_audit.md` 的更新表格。
- **Blocker / risks:** 尚未比較四筆的 context 檔名與內容，來源答案缺失原因仍待核對。其他欄位 null、context 分布、版本化 raw snapshot 與人工 relevance 審核仍待完成。
- **Status change:** `IN_PROGRESS` 維持；DATA-001 尚未驗收。
- **Next single task:** 比對兩組空答案配對的 context 來源與內容雜湊。

### 2026-11-25 — DATA-001 重複問題群組

- **Goal:** 保存正規化問題文字相同的來源 ID 群組，供後續資料切分檢查。
- **Changed files:** 使用者更新 `scripts/inspect_dataset.py`；本次新增 `reports/dataset_audit.md` 並更新 `TASK_TRACKER.md`。
- **Commands executed and actual results:** 使用者依正規化問題文字分組，提供 29 行群組輸出，每組有兩個不同 ID。依字面前綴整理，TRAIN / DEV 22 組、TRAIN / TRAIN 6 組、DEV / DEV 1 組。兩筆空答案 `DEV_Q014`、`DEV_Q094` 分別與 `TRAIN_Q299`、`TRAIN_Q285` 位於同一問題群組。
- **Evidence:** 使用者提供的 29 組 ID、`scripts/inspect_dataset.py` 中的分組程式、`reports/dataset_audit.md` 的完整清單。
- **Blocker / risks:** 尚未收到 `empty questions` 與 `duplicate question groups` 兩行總數輸出；目前清單有 29 組。ID 前綴的原始切分語義、群組答案與 contexts 的關係、近似重複問題及共享文件仍待核對。
- **Status change:** `IN_PROGRESS` 維持；DATA-001 尚未驗收。
- **Next single task:** 檢查重複群組中答案與 contexts 的對應關係，繼續 DATA-001 稽核。

### 2026-11-25 — DATA-001 問題文字重複計數

- **Goal:** 檢查不同來源 ID 是否對應重複的問題文字。
- **Changed files:** 使用者更新 `scripts/inspect_dataset.py`；本次更新 `TASK_TRACKER.md`。
- **Commands executed and actual results:** 使用者以 `casefold()`、`split()` 和空白重新連接來正規化 910 筆 `question`，再計算 `len(questions) - len(set(questions))`，回報 `duplicate question entries: 29`。此數字表示正規化後超出不同文字數量的筆數，尚未列出重複群組。
- **Evidence:** 使用者提供的終端機輸出、`scripts/inspect_dataset.py` 中的正規化與計數、固定資料集 revision `0b5bbc84b7f07d6d09d063130e90b716d8d4a32a`。
- **Blocker / risks:** 尚未確認 29 筆是否包含空問題、涉及幾組重複文字、對應哪些來源 ID 或 context。資料切分前需釐清這些重複關係。
- **Status change:** `IN_PROGRESS` 維持；DATA-001 尚未驗收。
- **Next single task:** 列出重複問題群組的來源 ID，繼續 DATA-001 稽核。

### 2026-11-25 — DATA-001 空答案與 ID 檢查

- **Goal:** 找出 2 筆空答案的來源 ID 與可回答性標記，並檢查來源 ID 唯一性。
- **Changed files:** 使用者更新 `scripts/inspect_dataset.py`；本次更新 `TASK_TRACKER.md`。
- **Commands executed and actual results:** 使用者重新執行檢查腳本，回報 `DEV_Q014`、`DEV_Q094` 的 `answer` 為空值或空白字串，兩筆的 `is_impossible` 都是 `False`。接著用 `len(ids) - len(set(ids))` 檢查 910 筆來源 ID，回報 `duplicate ID entries: 0`。
- **Evidence:** 使用者提供的終端機輸出、`scripts/inspect_dataset.py` 中的空答案 ID 檢查、固定資料集 revision `0b5bbc84b7f07d6d09d063130e90b716d8d4a32a`。
- **Blocker / risks:** 兩筆資料的標記與空答案並存，原因與後續處理方式待人工核對。問題文字重複、其他資料品質統計、版本化 raw snapshot 與人工 relevance 審核仍待完成。
- **Status change:** `IN_PROGRESS` 維持；DATA-001 尚未驗收。
- **Next single task:** 繼續 DATA-001 的資料品質稽核。

### 2026-11-25 — DATA-001 不可回答題交叉比對

- **Goal:** 確認 `is_impossible=true` 與空 contexts 的 300 筆是否為同一批資料。
- **Changed files:** 使用者更新 `scripts/inspect_dataset.py`；本次更新 `TASK_TRACKER.md`。
- **Commands executed and actual results:** 使用者重新執行檢查腳本，回報 `impossible and empty contexts: 300`、`answerable but empty contexts: 0`。結合先前實測的 `impossible: 300` 與 `empty contexts: 300`，確認在此固定 snapshot 中，空 contexts 恰好對應所有標為不可回答的題目。
- **Evidence:** 使用者提供的終端機輸出、`scripts/inspect_dataset.py` 中的兩項交叉計數、`configs/data.yaml` 中的固定 revision。
- **Blocker / risks:** `is_impossible` 是來源標記，尚未審核其語義與答案支持情形；其他 null、重複、context 統計及版本化 raw snapshot 仍待完成。
- **Status change:** `IN_PROGRESS` 維持；DATA-001 尚未驗收。
- **Next single task:** 繼續 DATA-001 的資料品質稽核。

### 2026-11-24 — DATA-001 初次資料載入

- **Goal:** 用固定 revision 載入資料集並確認實際列數與來源 schema。
- **Changed files:** 使用者新增 `scripts/inspect_dataset.py`；本次更新 `README.md`、`TASK_TRACKER.md`。
- **Commands executed and actual results:** 使用者在 WSL Ubuntu 執行 `uv run python scripts/inspect_dataset.py`。Hugging Face 下載 `README.md` 與 `train.json` 至本機快取，產生 `train` split，共 910 筆。欄位為 `id`、`question`、`answer`、`is_impossible`、`contexts`。`contexts` 的 feature 為含 `filename`、`text` 兩個字串欄位的 List。使用者加上三項計數後重新執行，得到 `is_impossible=true` 300 筆、答案為空值或去除空白後為空字串 2 筆、`contexts` 為空值或空清單 300 筆。
- **Evidence:** 使用者提供的終端機輸出、`configs/data.yaml` 中固定的 revision `0b5bbc84b7f07d6d09d063130e90b716d8d4a32a`、`scripts/inspect_dataset.py`。
- **Blocker / risks:** 三個計數尚未做逐筆交叉比對，不能僅憑總數相同就認定不可回答題都沒有 contexts。其他 null、重複與 context 統計、版本化 raw snapshot、人工 relevance 審核仍待完成。Hub 提示未認證請求可能受較低速率限制，本次下載已成功。
- **Status change:** `IN_PROGRESS` 維持；DATA-001 尚未驗收。
- **Next single task:** 繼續 DATA-001 的資料品質統計與稽核報告。

### 2026-11-24 — DATA-001（進行中）

- **Goal:** 先固定 TechQA 資料集來源版本。
- **Changed files:** `configs/data.yaml`、`EXECUTION_GUIDE.md`、`TASK_TRACKER.md`。
- **Commands executed and actual results:** 在已安裝的 `huggingface-hub 2.4.0` 檢查 `HfApi.dataset_info` 簽名，確認不接受 `repo_type`；呼叫 `HfApi().dataset_info("nvidia/TechQA-RAG-Eval").sha`，回傳 `0b5bbc84b7f07d6d09d063130e90b716d8d4a32a`。
- **Evidence:** Hub API 查詢結果與 `configs/data.yaml`；修正執行指南的 API 範例。
- **Blocker / risks:** 尚未下載 pinned snapshot、核對實際列數或執行人工 relevance 審核。
- **Status change:** `TODO → IN_PROGRESS`；DATA-001 尚未驗收。
- **Next single task:** 繼續 DATA-001 的資料下載與稽核。

### 2026-11-24 — REPO-001

- **Goal:** 建立可重跑的 Python 依賴環境、專案入口與離線 smoke test。
- **Changed files:** `pyproject.toml`、`uv.lock`、`README.md`、`.gitignore`、`tests/test_smoke.py`、`TASK_TRACKER.md`。
- **Commands executed and actual results:** `uv lock --check` 解析 32 個套件；`uv sync --locked` 檢查 29 個已安裝套件；`uv run pytest -q` 為 5 passed；`uv run ruff check .` 為 All checks passed；`uv run ruff format --check .` 為 7 files already formatted；`git diff --cached --check` 通過。
- **Evidence:** commits `f7cac19`（依賴與鎖檔）、`464e3e4`（README）、`153794e`（.gitignore、README 測試命令、smoke test）；本次工具輸出。
- **Blocker / risks:** PyTorch/CUDA 尚未驗證；專案位於 Windows OneDrive 掛載路徑。DVC 任務需調整目前對 `data/raw/` 和 `data/processed/` 的排除規則。
- **Status change:** `TODO → DONE`；active task 移至 `DATA-001`（`TODO`）。
- **Next single task:** `DATA-001`。

### 2026-11-24 — ENV-001

- **Goal:** 驗證 Windows/WSL2、GPU、Python、Git、Docker 與 Compose。
- **Changed files:** `reports/environment.md`、`TASK_TRACKER.md`。
- **Commands executed and actual results:** 使用者於 Ubuntu 執行 `uname -a`、`python3 --version`、`git --version`、`nvidia-smi`、`docker version`、`docker compose version`。WSL2 可見 RTX 3060 Ti；Docker Client/Server 連通。`import torch` 回傳 `ModuleNotFoundError`。在新 clone 執行 `git remote -v`、`git status --short --branch`、`git rev-parse --show-toplevel`，確認 `origin`、`main` 與 repo 路徑。
- **Evidence:** `reports/environment.md`；本次對話提供的終端機輸出。
- **Blocker / risks:** PyTorch/CUDA 未驗證；repo 目前位於 Windows OneDrive 桌面。
- **Status change:** `TODO → DONE`；active task 移至 `REPO-001`（`TODO`）。
- **Next single task:** `REPO-001`。

### YYYY-MM-DD — <Task ID>

- **Goal:**
- **Changed files:**
- **Commands executed and actual results:**
- **Evidence:**
- **Blocker / risks:**
- **Status change:** `TODO → IN_PROGRESS / DONE / BLOCKED`
- **Next single task:**

## 新想法停車場（不插隊）

- `[P1]` Reranker fine-tuning（必要時）
- `[P1]` Generator + grounded RAG answer
- `[P2]` Kubernetes/Helm/雲端部署
- `[P2]` LangGraph multi-agent review/control layer

## Codex 使用方式

請閱讀根目錄的 `PROJECT.md`、`EXECUTION_GUIDE.md`、`AGENTS.md`、`TASK_TRACKER.md`，**只做 Dashboard 的 Active task**。結尾更新本文件，列出真實測試結果、改動檔案及下一個 task；不能假設腳本已存在或宣稱沒有執行的測試通過。
