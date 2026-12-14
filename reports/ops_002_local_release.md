# OPS-002 本地發布驗收

驗收日期為 2026-12-14。範圍包含 GitHub CPU CI、本地 staging、promotion 檢查、Active pointer、FastAPI 啟動載入及 rollback。操作指令見 [API 操作手冊](../docs/API.md#ops-002-本地發布與回滾)。

| 驗收項目 | 觀察結果 |
| --- | --- |
| GitHub CPU CI | [Run 49234128597](https://github.com/tristan777777754/rag-mlops-techqa/actions/runs/49234128597) 在 commit `3d9867d` 通過，46 passed、1 skipped。此 run 驗證 CPU workflow 的首次綠燈。[最終實作 commit `35df409`](https://github.com/tristan777777754/rag-mlops-techqa/actions/runs/49241252654) 亦通過 Ruff lint、格式檢查及 pytest，60 passed、1 skipped。 |
| 本機完整測試 | WSL、已安裝 dense 依賴的外部虛擬環境、`HF_HUB_OFFLINE=1`。Ruff lint 和 55 個檔案格式檢查通過，`pytest -q -rs` 為 61 passed。 |
| 拒絕品質退步 | 合成 fixture 的品質報告設為 `FAIL`。Promotion 回傳錯誤，Active pointer 位元組保持原樣。 |
| 成功切換 | 合成第一版與第二版使用不同的 Parquet 索引及文件。兩版依序切換後，以各自的 FastAPI lifespan 啟動並查詢，release ID、索引版本和命中文件均隨指標改變。批准與品質紀錄是測試 fixture。 |
| 故障 readiness | 將合成索引 manifest 的向量維度從 2 改為 3，磁碟向量維持 2 維。服務記錄維度錯誤，liveness 為 200，readiness 與搜尋為 503。 |
| 拒絕受損回滾目標 | 改動合成舊版的文件 Parquet 後，回滾因 checksum 失敗，Active pointer 保持原樣。恢復檔案後回滾成功，API 回傳原 release、索引和查詢結果，僅每次請求新產生的 query ID 不同。 |
| 真實索引 smoke | CPU 透過隔離指標載入 INDEX-001 的固定版模型與 195,348 筆、384 維的向量。Readiness 200，搜尋首筆與 INDEX-001 的驗收紀錄一致。 |
| 真實索引回滾讀回 | 以兩個指向同一組 INDEX-001 產物的 release ID 建立隔離演練指標，rollback 恢復 `index-001-local-smoke`。CLI 實測驗證與指標切換耗時 **1.138 秒**，服務隨後重新載入並查得舊版文件。耗時僅包含 CLI 操作，模型載入與 API 重啟另計。跨索引和結果切換由合成整合測試驗證。 |

實際索引 smoke 使用資料集 revision `0b5bbc84b7f07d6d09d063130e90b716d8d4a32a`、seed `42`、chunker `techqa-minilm-200-32-v1`、模型 revision `1110a243fdf4706b3f48f1d95db1a4f5529b4d41`，索引為 `08b206e3bd7f93de6397b1ecee7b077a97e7ca161df8e2cac00c55d7b8041d79`。包含 artifact 路徑與文件 checksum 的本機 staging manifest SHA-256 是 `0fac690a27f2db410a6fbcae96f52090d077a253f027a7a292093cac7042849b`。

固定 smoke 題目是 `How do I configure a storage pool?`，首筆 `chunk_id` 為 `88e51d60eec4f6e29daefcb046fd314a01f5c6ad937c4efa76e2ca128d642c8a`，`doc_id` 為 `dedbe450690edff6e7bd7b1fc2c996ecb7386a5ba06d9e9b6e1694e612e788bc`，分數為 `0.6019010544`。這是功能驗證，沒有產生新的品質指標或使用 frozen test。

所有切換在隔離指標上執行。正式發布仍須針對該候選取得品質報告和人工批准。這次驗收使用本地 WSL 與 FastAPI TestClient，Docker Compose 保留 INDEX-001 固定套件啟動方式。
