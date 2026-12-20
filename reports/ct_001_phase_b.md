# CT-001 Phase B 驗證報告

2026-12-18 在 WSL 完成 run-rmd6lccr。品質門檻 FAIL，未登錄候選、未發佈、未使用 frozen test。MLflow 實驗 2 的 [run](http://127.0.0.1:5001/#/experiments/2/runs/1d4e198f9e694ef6863ac47a18e0b0d5) 狀態 FINISHED，查核 registry 無本次版本。

## 驗證結果

同一份 val 共 136 題，45 題無答案、2 題缺少正例，剩下 89 題各一份 DATA-003 已知正向文件。依首次出現順序對文件去重。以下指標未衡量拒答能力。已核對三份報告的題號、已知相關文件、資料指紋、分母與政策。

| 模型 | Recall@1 | Recall@5 | Recall@10 | MRR@10 | nDCG@10 |
|---|---:|---:|---:|---:|---:|
| INDEX-001 預訓練基準 | 0.404494 | 0.584270 | 0.629213 | 0.476092 | 0.512861 |
| TRAIN-001 原始 284 筆微調 | 0.382022 | 0.573034 | 0.595506 | 0.455805 | 0.490259 |
| CT-001 V3 微調 | 0.370787 | 0.584270 | 0.606742 | 0.451124 | 0.489212 |

以 reports/baselines/dense_val.json 為門檻基準，Recall@5 持平，MRR@10 降 0.024969，nDCG@10 降 0.023649。三者均須不退步。前五名同為 52/89，TRAIN_Q567 從前十外升至第 2，DEV_Q063 從第 4 掉出前十。第一名命中從 36 降至 33。

與先前 ~/techqa-runs/minilm-284/dense_val.json 對照，前五名多命中 DEV_Q299 一題，但兩項排序指標略降。兩次訓練超參數相同，編碼環境可能影響數值，另有兩筆題目首尾空白差異。單一 seed 的歷史對照無法證明五筆回饋的因果效果或判定過擬合。

## 重現與核對

執行環境使用 CT-001 venv，實跑命令為 `python -m scripts.train_candidate --full --v3 --cuda`。環境與等效重跑步驟見[操作手冊](../docs/CONTINUOUS_TRAINING.md)。V3 DVC b73bc90299d52f9bdb4faa29f582a006.dir，284 筆含 5 筆人工核准。MiniLM-L6-v2 revision 1110a243fdf4706b3f48f1d95db1a4f5529b4d41，CPU、seed 42、AdamW、LR 2e-5、batch 4、長度 256、1 epoch、71 steps，平均 batch loss 0.068460，最後一步 0.649167。最後一步為 MLflow 顯示的最新值。

RTX 3060 Ti，獨立 Python 3.11.18、Torch 2.15.0+cu132、FP32、batch 32，195348/195348 段、384 維。PyTorch 峰值 allocated 約 193.6 MiB、reserved 242 MiB，不含其他 GPU 程序或驅動。CPU 驗證。執行時 HEAD 902074f 加工作區變更，pipeline.json 包含程式指紋、資料版本、切分、配置及基準雜湊。

| 產物 | SHA256 |
|---|---|
| model/checkpoint/model.safetensors | 4fa510ef2a53528f9bc44fb2f271e9f2dccb75ca1328f26979ad3a249d717bed |
| embeddings.parquet | 8a4df70230c356c46ead4c98b11fc73a365fcf25d36c1ee8ddde681b9e767ac8 |
| validation.json | f4e481802394d14bfada77fea58b843822949902e0c87ad44255a1c51091fb8a |

```bash
export RUN="$HOME/techqa-runs/ct-001/run-rmd6lccr"
cat "$RUN"/{gate,tracking}.json
(cd "$RUN" && sha256sum model/checkpoint/model.safetensors embeddings.parquet validation.json)
(cd "$RUN" && "$HOME/.cache/techqa/ct001-venv/bin/dvc" status)
```
