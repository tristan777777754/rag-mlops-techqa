# CT-001 Phase A 操作手冊

## 先看資料，再跑小規模驗證

WSL 在專案根目錄執行。需要已核准的 [MON-002 匯出](FEEDBACK.md) 和原 SQLite、固定快照與 Parquet、INDEX-001、TRAIN-001 的 284 筆資料、已快取的固定 MiniLM 及本機 MLflow。訓練用 uv.lock 同步到 ~/.cache/techqa/ct001-venv。沿用 ~/techqa-mlflow 的獨立 uv.lock 及 .venv，其 lock 指紋固定於 configs/ct.yaml。缺少此環境時需先還原原有 MLflow 專案。請勿以浮動版本替代。

```bash
cd /mnt/c/Users/trist/OneDrive/桌面/rag-mlops-techqa
bash scripts/ct_local.sh
```

每次建立獨立的 ~/techqa-runs/ct-001/run-* 目錄。記下畫面第一行 Run 的完整路徑。預設讀取 ~/techqa-runs/train001-pairs-284/train_pairs.parquet，支援 --base 指定相同指紋的副本。若有多個回饋版本，請用 --feedback 指定最新已審核 JSON，並以 --db 指定對應資料庫（預設 ~/.local/share/techqa/feedback/feedback.sqlite3）。為防止過期或偽造，內容必須等於目前已核准紀錄重新產生的快照。

以下用已驗證的本機執行為例，重跑請替換 RUN。

```bash
RUN="$HOME/techqa-runs/ct-001/run-6eh1vjas"
cat "$RUN/feedback_dataset_v2/metadata.json"
cat "$RUN/feedback_dataset_v2.dvc"
(cd "$RUN" && "$HOME/.cache/techqa/ct001-venv/bin/dvc" status)
cat "$RUN/model/smoke_run.json"
cat "$RUN/gate.json" "$RUN/tracking.json"
```

- 先核對 overlay 的 query_id、舊片段和人工選取片段。同一題、同一文件只取一個正例，人工審核優先。相同片段合併來源，新題可增加一筆。不同文件衝突、同題多選、群組內不同文件、缺少核准或指紋不符都會停止。未選片段不自動當負例。只使用 train 監督，共享搜尋語料仍可能包含跨切分文件。
- DVC 在每次執行目錄中以 --no-scm 管理 feedback_dataset_v2。在本機保存 .dvc、快取和 Parquet，不推送私人資料。保留整個執行目錄，單靠 Git 或 MLflow 無法還原資料。pipeline.json 保存父提交、工作區程式摘要、設定、來源版本和評估基準。
- 預設取人工標註優先且文件、群組各異的四組正例。CPU、seed 42、1 epoch、batch 4、LR 2e-5、長度 256。沿用 TRAIN-001 訓練器並遮掉同文件假負例。重載 checkpoint，以前 32 個片段建索引並執行合成查詢。BLOCKED 代表部分索引不得登錄，候選版本應為 null。訓練損失不能作為品質改善證據。
- 在既有 MLflow 介面選 TechQA CT-001，依 run 名稱查參數、train_loss、quality_gate 和 artifacts。若未啟動 UI，可另開 WSL 終端機執行下列指令，再開啟 http://127.0.0.1:5001 。

```bash
cd ~/techqa-mlflow
uv run --locked --no-sync mlflow ui --backend-store-uri "sqlite:///$HOME/techqa-mlflow/tracking/mlflow.db" --host 127.0.0.1 --port 5001
```

## 完整候選路徑（Phase B 尚未實跑）

只有決定投入長時間 CPU 運算時才使用 `bash scripts/ct_local.sh --full`。訓練、編碼、驗證的逾時分別為 1、6、0.5 小時。沿用 train_embedding_smoke.py 的一輪訓練設定，輸入完整 V2。重新編碼全部語料，核對 checkpoint、索引指紋與覆蓋率，執行 val 的 scripts.run_baseline，對照 reports/baselines/dense_val.json。比較相同查詢、已知正向文件、分母與評估政策。依 configs/release.yaml 檢查 Recall@5、MRR@10、nDCG@10 均不得下降。平手可能過門檻，不能宣稱提升。

FAIL 會留下報告及實驗，只有完整 PASS 才登錄本地 MLflow techqa-ct-candidates 的候選版本，保存 checkpoint、向量與 manifest。這是本機候選產物，manifest 含原 checkpoint 路徑。既有 INDEX-001 發布載入器只接受預訓練模型，部署本地 checkpoint 仍需相容性工作、獨立評估及人工批准。程式不修改 alias 或 active pointer，不讀取 test 監督、不排程自動重訓。

若命令失敗先看執行目錄的 failure.json 及終端錯誤。追蹤發生在 gate 完成後，之前中止的工作可能只有本地檔案。修正來源或環境再開新 run，勿手動修改核准資料、凍結切分或 gate 來放行。
