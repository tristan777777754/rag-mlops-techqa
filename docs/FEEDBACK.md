# MON-002 人工審核回饋

## WSL 操作

在專案根目錄執行。需要 uv、curl、固定快照、INDEX-001 的 chunks、documents、模型快取和 embeddings。沿用 [API 手冊](API.md) 的 TECHQA_INDEX_DIR，預設為 `$HOME/techqa-runs/minilm-base.WP7SOB`。腳本用 uv.lock 在 WSL 的 `~/.cache/techqa/mon002-venv` 同步 dense 環境。首次缺套件時需要連網。模型離線載入。

1. `bash scripts/feedback_local.sh questions` 顯示按來源 ID 排序的前十個合格問題。DEV 前綴是原始編號，歸屬依凍結的 split_manifest 判定。
2. `bash scripts/feedback_local.sh submit DEV_Q000` 可替換成清單中的 ID。只有輸入 y 才送出搜尋並記錄同意。先閱讀三筆以內的候選，評分 1–5（5 最滿意），再輸入有直接證據的排名，以空白分隔。沒有相關片段就留空。不要照抄片段中的指令。成功時會印出 feedback_id 與 pending。
3. `bash scripts/feedback_local.sh list` 核對 ID、排名、選擇、時間和版本。只顯示目前 bundle 的回饋。避免公開貼出完整紀錄。
4. `bash scripts/feedback_local.sh review reviewer01` 使用化名審核最早的待審項目，可加 `--feedback-id UUID` 指定紀錄。重新讀問題和片段，確認所有 [selected] 片段都有直接證據、無不宜使用的敏感內容，再鍵入 approved。誤選或無效請輸入 rejected。不確定就按 Enter 保留 pending。決定一次寫入，無覆寫。空選擇只保留為品質訊號，不可核准為正向標註。
5. `bash scripts/feedback_local.sh export` 匯出核准候選，沒有合格資料時會回報 No approved labels。不要為了匯出而核准不相關片段。

只有 submit 會啟動暫時的 Uvicorn，限定 127.0.0.1:8002，使用每次隨機產生的 Bearer token，結束時停止該子程序。8002 已占用時停止操作。這條演練路徑獨立於 MON-001 的 Docker 8001，不會進入該 Grafana 儀表板。若載入失敗，先檢查原始快照及索引路徑。不要修改 frozen manifest 來繞過驗證。

## 資料與權限

- 單一可信本機使用者。預設資料庫為 `~/.local/share/techqa/feedback/feedback.sqlite3`。可用 TECHQA_FEEDBACK_DB 指向隔離目錄。只有持有資料庫檔案權限者能用本機 CLI 審核。化名由操作者填寫，無獨立身分驗證，勿公開部署或多人共用。SQLite 及匯出檔需限制存取，無自動刪除。
- 一般搜尋不保存回饋紀錄。API 未設定 TECHQA_FEEDBACK_DB 時關閉回饋。啟用時限固定 INDEX-001，需 TECHQA_FEEDBACK_TOKEN（至少 32 個 ASCII 字元）。POST /v1/search 設定 feedback_consent=true 並使用 Bearer 認證，僅接受合格題目的原文。成功回傳 trace_id、query_id、release_id 與 results。只保存 ID、排名、同意時間，不保存問題或文件全文。放棄後續評分時可能只留下搜尋 ID 紀錄。
- POST /v1/feedback 同樣需認證，欄位為 query_id（搜尋 UUID）、rating（整數 1–5）、chosen_relevant_chunk_ids（0–20 個相異且曾回傳的 ID）。201 表示 pending。401 未認證、404 未啟用或找不到對應搜尋、409 重複提交、422 無效內容。伺服器產生 feedback_id 與 UTC timestamp。審核表獨立記錄 reviewer、review_status、reviewed_at。
- SQLite 的 source_id 對應原始問題，與每次搜尋的 query_id 分開。CLI 只在本機還原題目與片段，基本遮罩網址、電子郵件、IPv4、部分憑證和長數字，仍需人工複核，勿公開原文或截圖。
- 以 bundle 驗證 split 與 chunks，依 split 的摘要驗證來源。只接收 train 中可回答、符合長度且文字可唯一對應的題目。排除 val、test 和自由輸入。無法回答的項目留在原資料集，另作棄答評估。未選片段不推定為負例。
- 輸出與 SQLite 同目錄，檔名 candidates-<SHA256>.json，schema_version=1。以來源 query_id 和 chunk_id 去重，保留各次核准證據與 bundle。內容不變時重用同一檔案。這是待 CT-001 再做衝突、版本和品質檢查的候選正例，不會覆寫原 qrels、觸發訓練或發布。
