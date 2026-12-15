# MON-001 本機監控

先按 [API 手冊](API.md) 設定 UV_VERSION、TECHQA_INDEX_DIR、TECHQA_HF_HUB_CACHE。以下用 WSL Bash、Linux Docker Compose 與空閒的本機連接埠。若 WSL 只有 Windows docker.exe，請先確認 Docker Desktop 的 WSL 整合與環境變數傳遞。請勿覆蓋正在使用的服務。

```bash
read -rsp 'Grafana admin password: ' GRAFANA_ADMIN_PASSWORD
echo
export GRAFANA_ADMIN_PASSWORD
docker compose -p techqa-mon -f compose.yaml -f compose.monitoring.yaml config --quiet &&
docker compose -p techqa-mon -f compose.yaml -f compose.monitoring.yaml up -d --build
curl -fsS http://127.0.0.1:8001/health/ready
curl -fsS http://127.0.0.1:8001/metrics
```

等 ready 回 200 且 [Prometheus Targets](http://127.0.0.1:9090/targets) 顯示 UP，等兩次抓取（10 秒）。在 [Grafana](http://127.0.0.1:3000/d/techqa/techqa-search) 用 admin 和剛輸入的密碼登入，觀察 5 秒更新的圖表。

```bash
uv run --locked --no-sync python scripts/monitor_load.py --count 30 --invalid-every 5
```

這是循序測試，每次間隔 0.5 秒，逾時 20 秒。預設不注入錯誤。上例每第五筆 top_k=0，預期 24 次成功、6 次 422。若全批落在同一分鐘且無其他流量，錯誤率約 20%。在 [Prometheus](http://127.0.0.1:9090/query) 查詢以下兩式核對。

```promql
sum by (status_class) (techqa_requests_total)
histogram_quantile(0.95, sum by (le) (rate(techqa_retrieval_seconds_bucket[1m])))
```

- Counter 自程序啟動累計 POST /v1/search。錯誤率分子是 4xx 加 5xx，分母是所有搜尋。空結果率只以 2xx 為分母。無流量時比例和分位數無定義。空結果率無法衡量 Recall。
- Histogram 分桶記錄秒數。response 涵蓋驗證至回應標頭就緒，retrieval 只涵蓋索引搜尋和取出命中，不含後續 Parquet 查表。圖表以最近一分鐘估算分位數。程式另計用戶端完整回應的最近排名分位數。
- Gauge 顯示已載入的 release_id。載入失敗時無版本，需另查 readiness。up 只表示能抓取指標。單一 worker 使用記憶體計數，無持久化保證。
- 預設 /metrics 回 404。監控覆寫檔開啟無驗證端點，僅供可信本機與容器網路使用。不得透過代理公開。部署時需另外限制來源及驗證存取權限。

## 異常處置演練

先查 up、readiness 和狀態碼流量。422 集中在刻意送錯的請求時，修正輸入，等一分鐘後用正常流量複查。若 5xx 或 P95 持續升高，核對版本、資源和去識別化日誌。確認與發布相關後，由人員批准並依 [OPS-002](API.md#ops-002-本地發布與回滾) 在使用 active pointer 的環境回滾，再驗證版本、ready 和相同負載。預設 Compose 載入固定 INDEX-001，切換外部 pointer 不會改變它。沒有自動回滾或外送告警。

結束此演練可執行 `docker compose -p techqa-mon -f compose.yaml -f compose.monitoring.yaml stop`，再執行 `unset GRAFANA_ADMIN_PASSWORD`。
