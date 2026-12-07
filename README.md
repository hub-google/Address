# Address｜台灣地址正規化與經緯度查詢

正式網站： https://hub-google.github.io/Address/ 。輸入單筆台灣地址，或批次上傳 Excel／CSV，回傳「地址、正規化後地址、緯度、經度」固定四欄（WGS84）。缺少授權來源或無法確定座標時保留空白，不猜測位置。小地圖僅在有驗證的點位時顯示。有效資料收錄縣市、筆數及來源版本會在網站公布。

## 正式更新流程
操作入口：GitHub Actions「01 全台門牌更新｜抓取・建庫・備份・發布」，可手動啟動、預設檢查全台；每月7日、22日台灣時間02:23執行一次（GitHub cron不能精確表達跨月固定15日間距，故採每半月兩次而不每天啟動空轉Run）。

**唯一正式儲存為私人Hugging Face Dataset**： `hub-google/Address`。已在HF設定只信任 `hub-google/Address` 的 `main` 分支GitHub Actions OIDC身分，不需要GitHub HF_TOKEN Secret，也不把既有DarkChess秘密搬進程式庫。每次Run使用短效權杖從HF讀取上一版完整DB與報告 → 官方來源優先、可授權的OpenAddresses備援 → 逐縣市驗證、座標轉WGS84、原子替換 → 回存HF DB、來源報告與本次能取得的原始檔 → 以本次HF revision發布GitHub Pages並驗證真實門牌的單筆/Excel/CSV及手機版經緯度。

發布僅依HF已驗證版本，不依賴GitHub Cache。HF下載、解析、回存或正式站驗證失敗時應呈現紅色失敗，不將新版當成功發布；網站既有版本不受建庫失敗影響。過去在建立HF儲存前已下載但缺少的歷史原始檔會揭露缺口，不能宣稱所有歷史raw皆完整備份。來源、授權、SHA256及各縣市數量見 `data/real-report.json`。

## 覆蓋與限制
已查證的各縣市資料不代表全縣市門牌100%完整。宜蘭、連江仍缺可驗證合法完整批次來源，不會虛構座標或悄悄將其他地圖資料當官方開放資料。已存門牌點也不能代表樓層精確位置。網站批次匯出緯度、經度維持數值而非文字，遇多候選不自動任選座標。

## 專案工具
安裝 `pip install -r requirements.txt`。單筆 `python address.py "臺北市信義區市府路1號"`；本機啟動 `python server.py`；批次 `python batch.py input.csv output.jsonl`。本機HF還原需經授權的 `HF_TOKEN`，執行 `python hf_restore.py`。在GitHub Actions自動使用OIDC身份不需人工管理長效Token。

`python -m unittest discover -s tests -v` 做單元測試；上線流程 `tests/pages-smoke.mjs`、`tests/live-real-samples.mjs` 與 `tests/dirty-address-audit.mjs` 在真實站驗證並保存截圖。抽樣取自網站實際門牌，另有110筆中華郵政獨立髒地址案例，兩者應分開理解，不能把已收錄抽樣通過率當全台成功率。完整需求見 `PRD.md`。

公開 GitHub 儲存庫若60日完全沒有活動，排程可能自動停用。正式更新Run在HF備份成功後，會於同一Run提交一個僅含HF版本與UTC時間的小文字檔到main，維持排程活躍；不另建每日Cron，也不將SQLite或原始資料存GitHub。使用GITHUB_TOKEN建立的提交不會再觸發其他一般push Actions。

## 完整度與座標品質（2026-12-07）
正式更新增加獨立官方資料品質稽核（內政部114年度各縣市門牌位置資料總筆數，國土測繪中心鄉鎮市區界線）。每縣市、行政區紀錄唯一門牌、來源原始筆數、同址不同座標及落在行政區界線約250公尺緩衝之外的待複核點。官方原始點位與本庫去除樓層後門牌數口徑不同，不直接冒稱覆蓋率。稽核結果同批保存至 HF Address/quality-report.json；座標不以界線或郵局測試參考點直接改寫。既有行政區門牌數降低超過10%（原本至少100筆）或整區遺失時拒絕替換該縣市。缺行政區的查詢比對所有合法候選前綴及等價門牌；不同地址即使共享座標也保留歧義，不冒充唯一匹配。
