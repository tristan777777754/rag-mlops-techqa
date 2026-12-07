# RET-003 Retrieval baseline 比較

三組文件級評估共用同一份 validation 切分、chunk corpus 和 DATA-003 的已知正向文件 qrels，報告的四項資料雜湊及 89 題逐題標註一致。Validation 共 136 題，其中 89 題納入計分、45 題標為不可回答、2 題缺少正向 qrels。已知正向標註可能未涵蓋所有相關文件。

| 指標 | BM25 | Dense | Hybrid |
|---|---:|---:|---:|
| Recall@1 | 0.3933 | 0.4045 | 0.4045 |
| Recall@5 | 0.5393 | 0.5843 | 0.6292 |
| Recall@10 | 0.6180 | 0.6292 | 0.6854 |
| MRR@10 | 0.4582 | 0.4761 | 0.5061 |
| nDCG@10 | 0.4961 | 0.5129 | 0.5498 |

Hybrid 使用 RRF（`k=60`），BM25 和 Dense 各提供最多 10 份不同文件。同分依 doc_id 升冪排序。相較 Dense，Hybrid 的 Recall@10 從 0.6292 提升到 0.6854，nDCG@10 從 0.5129 提升到 0.5498，Recall@1 持平。10 個案例包含 6 題 Recall@10 提升、1 題退步及 3 題持平但相關文件名次改變。[案例明細](baselines/hybrid_val_cases.md)

[BM25 報告](baselines/bm25_val.json) · [Dense 報告及索引 manifest](baselines/dense_val.json) · [Hybrid 報告及索引 manifest](baselines/hybrid_val.json)

在 WSL 專案根目錄使用 [README 的向量建置步驟](../README.md#ret-002-dense-驗證集基準)，沿用同一份 embeddings Parquet 及其 manifest，將 Dense 評估指令的 `--retriever dense` 改為 `--retriever hybrid`，並指定新的 `--output` 路徑。Hybrid JSON 記錄固定資料集和模型 revision、split seed、輸入雜湊、索引 manifest 及執行當時的 Git 狀態。Gate B 審查結果見 [進度表](../TASK_TRACKER.md#gate-journal在推進下一階段前填寫)。
