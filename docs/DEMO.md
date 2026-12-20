# 五分鐘展示｜新模型為什麼沒有上線？

![四幕實驗摘要，展示一次查詢、以五筆回饋重訓、驗證排序和保留原版的決策](assets/techqa-demo.gif)

這段動畫用既有實測值重現流程。現場展示前，依 [RUNBOOK](RUNBOOK.md) 準備環境、執行驗證並啟動測試服務。沒有本機資料時可搭配[基準表](../reports/baseline_results.md)、[監控截圖](assets/grafana-monitoring.png)和[驗證報告](../reports/ct_001_phase_b.md)講解。不要展示回饋庫、密碼、原始問題或私人路徑。

## 00:00–00:45　從一次搜尋開始

打開 [Swagger](http://127.0.0.1:8001/docs)，執行 POST /v1/search。

```json
{"question":"How do I configure a storage pool?","top_k":2}
```

指出 release_id、chunk_id 和 source_filename。這次命中的第一份文件為 nas8N1015738.txt。用這三個欄位可以追查是哪一版模型和索引，從哪份文件取出這段證據。

## 00:45–01:45　從 HTTP 錯誤找原因

用[監控演練](MONITORING.md)看 Grafana 的搜尋量、狀態碼、延遲及抓取健康度。第二批每五次送一個 top_k=0，共 6/30 次 422。查詢格式修正後下一批 0/30 次出錯。沒有 5xx，這個例子不需要回滾。時間窗比率不一定等於整批比率。

## 01:45–02:30　把使用者選擇轉成可追蹤資料

打開[審核摘要](../reports/ai50.md)。50 題 AI 初審中人工核准四題，加上原有一題，共替換五組正例。V3 維持 284 組。跨文件選擇先重新計算文件關聯群組，不能把驗證、測試題目帶回訓練。未選片段不直接當負例。

## 02:30–04:00　用同一組題目比較模型

在 [MLflow 本機 run](http://127.0.0.1:5001/#/experiments/2/runs/1d4e198f9e694ef6863ac47a18e0b0d5) 查看 train_loss 的 71 個步驟，再開 Artifacts 的 gate.json。若沒有追蹤服務可用本地檔案。

```bash
RUN="$HOME/techqa-runs/ct-001/run-rmd6lccr"
cat "$RUN/gate.json" "$RUN/tracking.json"
```

模型更新後，重新編碼所有文件片段以確保查詢向量與文件向量相容。驗證時兩版前五名都命中 52/89 題，但第一名命中從 36 降至 33。MRR@10 和 nDCG@10 都下降，流程在候選登錄前停止。MLflow 的 Finished 只代表實驗已完成。

## 04:00–05:00　證明可以恢復服務

在已安裝依賴的環境執行合成測試。

```bash
uv run --locked --no-sync pytest -q tests/test_release_lifecycle.py
```

用[逐項驗收證據](../reports/ops_002_local_release.md)說明如何偵測錯誤維度、拒絕受損的備份，再恢復上一版查詢結果。此演練僅修改測試暫存目錄。本次 V3 沒有上線，所以無須回滾。

## 面試追問

- **如何確定微調有效？** 用同一份稽核過的驗證標註、文件去重規則及分母比較。這次的訓練目標改善，但沒有證據支持部署新模型。
- **為什麼沒部署 Hybrid？** 離線 RRF 結果最好，仍需處理雙索引打包、線上延遲和回滾驗證。
- **為什麼不用 Kubernetes？** 單機固定語料已能展示版本一致性、錯誤處置與回滾。跨主機擴展與高可用性尚未驗證。

## 履歷摘要

Built a reproducible retrieval pipeline over 195,348 chunks with FastAPI, DVC, MLflow, Prometheus and Grafana. Implemented human-reviewed retraining and validation gates that blocked a ranking regression before model registration.
