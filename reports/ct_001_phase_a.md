# CT-001 Phase A 本機驗證

## 2026-12-18 使用者重跑驗收

使用者在同一 WSL 環境執行 `bash scripts/ct_local.sh`，產生 `run-1p0n7xxa`，MLflow 實驗 2 的 run ID 為 `4e374425bc024ee3a66e5bea9bc15d17`。與前一天的 `run-6eh1vjas` 比對，四項檔案的 SHA256 逐項相符，單步 loss 均為 0.3266158998012543。重現檢查可在 WSL Bash 執行

```bash
cd ~/techqa-runs/ct-001
for d in run-6eh1vjas run-1p0n7xxa; do
  sha256sum "$d"/{feedback_dataset_v2/train_pairs.parquet,smoke/train_pairs.parquet,model/checkpoint/model.safetensors,embeddings.parquet}
done
cat run-1p0n7xxa/{gate,tracking}.json
```

MLflow 顯示 Finished。兩份 JSON 均記錄 BLOCKED，candidate_version 為 null。部分索引跳過 val 比較，未套用 release.yaml 的三項非退步門檻。此結論只涵蓋本機小規模流程的可重現性。

## 2026-12-17 工程驗證

基於 fa495dc 加工作區修改。WSL 以 [操作手冊](../docs/CONTINUOUS_TRAINING.md) 的 `bash scripts/ct_local.sh` 執行兩次 CPU smoke。原 train 284 筆中已含 DEV_Q011，人工選中的是同一文件的另一個片段。V2 保留 284 題，替換一個訓練正例，保留舊版及變更對照。未將其餘候選視為負例。

| 產物 | 實測值 |
|---|---|
| MON-002 快照 SHA256 | 98ade9e302c3284ce0ff1910e84452f473e1d8360fe9fb0dbda1817c993d08eb |
| 訓練對 V2 SHA256 | 97e2644b9f291024dea5be063f8d278d55ec6edc3a7017912ce92e45147ef2ba |
| 兩次 DVC 目錄版本 | f8d7dcaabb2aa2da4639db14dbbfd147.dir |
| WSL 執行目錄 | ~/techqa-runs/ct-001/run-6eh1vjas |
| MLflow 實驗 2 | 51390da4130f44989283aeadb400ae88 |
| 索引 SHA256 | f80903a938633ad9f22d9c98633fd5dce08bb93cb28eeff0206a827a7ef5e579 |

固定 MiniLM，seed 42，四組 train 配對、一次更新、loss 0.326616。重載 checkpoint 並以 32 / 195348 片段執行合成搜尋。DVC status 乾淨。從 MLflow 讀回 FINISHED 及 BLOCKED，候選版本為 null。未產生實際驗證集品質分數。舊訓練器的 tokenize 呼叫出現棄用警告，當次訓練成功。

WSL 執行 `uv lock --check`、`ruff check .`、`ruff format --check .`、`bash -n scripts/ct_local.sh`、`HF_HUB_OFFLINE=1 python -m pytest -q -rs`。79 項通過，69 個檔案格式通過。初次測試兩個 gate 子程序缺少 src 匯入路徑，修正測試環境後通過。合成驗證報告實跑品質門檻的 PASS、FAIL 及分母不符拒絕。另在隔離的臨時 MLflow SQLite 以合成產物驗證登錄，FAIL 產生零版本、PASS 建立一個候選，沒有 alias。該測試不代表真實模型通過。

尚未執行完整候選訓練、全量索引、真實 val 比較、最終 frozen test 或正式發布。未更動原始標註與 active pointer。單一人工回饋不足以判斷泛化改善。
