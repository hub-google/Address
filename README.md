# Address
全台地址正規化及定位，見 [PRD](PRD.md)。正式資料只接受可追溯政府門牌資料。政府座標也可能有誤差；測站資料僅用於實際資料單元測試，不進正式庫。
## 真實資料
`pip install -r requirements.txt`
`python real_data.py` 下載已核對官方入口、轉換與驗收；未驗證來源/CRS 不入庫。全台22縣市來源清冊中未確認項目仍待補。報告 data/real-report.json 列實際筆數、錯誤、各縣市覆蓋、實際查詢結果。成功後 `HF_TOKEN=... python hf_storage.py` 上傳專用 HF dataset hub-google/Address（可用 HF_DATASET_REPO 指定既有 dataset），路徑 Address/Raw、Address/DB、Address/report.json。GitHub Actions 需有具該 dataset 寫入權限的 HF_TOKEN secret；不得把 token 寫進 Git。無定期排程。
## 查詢
`python address.py "北市信義區市府路1號"`，或 `python server.py` 開啟 http://127.0.0.1:8000。批次 `python batch.py input.csv output.jsonl`（address欄）。本機資料庫預設 data/address.sqlite。
## 驗收
`python -m unittest discover -s tests -v` 使用真實中央氣象署公開測站座標及郵政營業據點驗證查詢行為；precision=facility，與門牌點不同。實際門牌資料必須通過 real_data.py 匯入驗收；未完成全台覆蓋不可宣稱完成。仍需各縣市實際來源與格式確認、模糊及舊地址、正式部署。

## HF 還原
設定具讀取權限的 HF_TOKEN，執行 `python hf_restore.py` 從同一個 HF commit 下載正式資料庫及報告，檢查 SQLite 與縣市筆數後原子替換本機資料庫。不會使用合成資料填補缺漏。清冊中官方連結已核對但尚未下載或 CRS 尚未確認的資料不得當作已收錄。

## GitHub Pages
網站預定固定 https://hub-google.github.io/Address/ 。`web/` 為純前端，`build_pages.py` 將 HF 還原的真實門牌庫生成 gzip 索引。只公開授權可再利用的門牌索引，原始資料留 HF。支援一欄「地址」的 Excel/CSV，輸出四欄「地址、正規化後地址、緯度、經度」。不向第三方傳送查詢地址。缺漏座標留空；資料不足或不明確不得誤配。Pages workflow 手動或指定程式更新觸發，部署前執行真實資料瀏覽器驗收，無 CRON。

## 2026-12-07 首輪資料匯入修正
桃園 7 碼主計行政區代碼對照；門牌明確樓層轉為原始門牌點，座標衝突仍不匹配。個別有效記錄可匯入，低於95%明確標記 partial_imported 並揭露排除數，不冒充全縣市完整覆蓋。首輪網站優先建置新北、桃園，完整22縣市仍另需資料適配。HF_TOKEN 缺失時網站建置獨立進行，不能視為HF上傳成功。

缺漏行政區／縣市：唯一門牌直接補全與警告，多候選單筆顯示第一筆並可切換；批次多候選保留空白座標，提示確認筆數。

## 真實髒地址測試
`tests/create-dirty-cases.py` 使用中華郵政官方全國營業據點，22縣市各5筆，產生110筆髒化地址。`tests/dirty-address-audit.mjs` 使用保留的修正前引擎與新版引擎比對，另以瀏覽器實際上傳及匯出Excel/CSV；保存完整案例、結果、座標差距及畫面。門牌庫沒有收錄的縣市會列失敗而非造座標。小地圖使用無金鑰相容嵌入網址，Google正式Embed API須金鑰及帳單設定；跳轉使用官方免金鑰Maps URLs。

## 110筆前測與全台資料補齊
第一輪獨立資料測試仍有95筆因19縣市沒有門牌而失敗，不能稱全台完成。加入各縣市增量建置、原始格式適配及來源清冊。新版網站及全台建置分開，避免未完成資料覆蓋阻擋既有服務。來源CRS未確認不匯入；部分資料會標示缺漏。驗收用中華郵政資料 SHA256 8c08ffd28284c1994c83c23a918ef42e7c57281ac44a728b11dd9de50eb15779 固定來源快照，後續需保留案例與獨立誤差。

全國行政區文字索引由 `build_admin.py` 產生，與門牌座標覆蓋無關，來源為內政部戶政司全國路名及國土測繪中心鄉鎮市區清單。測試 `tests/admin-normalization.mjs` 特別驗證座標庫為空時仍可補全真實行政區，不以測試案例建立索引。

全台增量建庫成功會觸發 Pages 更新，已修正直轄市統計區代碼轉換及樓層附號來源解析。保留來源稽核結果，未確認座標系統的縣市不得直接匯入。

## 官方優先、OpenAddresses 備援
`source_selection.py` 分別解析政府資料來源與 OA 最新 GitHub source definition；`refresh_sources.py` 以縣市為單位，先政府，既有合格政府資料不被備援覆蓋，缺資料或既有 OA 才允許 OA。OA 只接受有政府上游、明確 CC BY 4.0/授權、歸屬及 CRS 的完整縣市 CSV/ZIP。下載、逐列解析、全部行政區覆蓋、95%解析率、座標範圍、筆數退化防護及 SQLite 原子替換全部通過才採用。來源、版本、SHA256及政府上游保留於報告與網站，Excel仍四欄。手動執行「全台門牌資料增量建置」可補缺，refresh_all 可重新檢查既有官方資料。未新增排程。OA無完整縣市設定或授權無法核實時保留缺口。

每15天自動更新：以2026-12-07為基準日，GitHub Actions 每日台灣時間02:23檢查日期，只有相隔15天才觸發全縣市更新；其餘日期不下載或建庫。部分行政區缺資料時明列缺口，不以猜測座標補齊。單筆查無座標可另開 Google Maps 人工確認，未授權的Google搜尋結果不匯入。

查詢先匹配精確門牌；找不到時使用經官方村里索引驗證的等價搜尋鍵（台/臺、號之、村里/鄰），原始門牌及座標不改寫。明確村里衝突不匹配，多座標保留歧義。多門牌必須逐個取得真實座標且距首筆不超過50公尺才輸出首筆座標，否則留空；單筆提示規則，Excel仍四欄。

## 資料備份與來源查詢修正
全台增量建庫在快取遺失時先嘗試從 HF 還原已驗證資料；OA 目錄查詢使用 Actions GitHub token，避免匿名 API 額度耗盡，不將 token 傳給原始資料站。HF 備份須驗證每個原始檔的 SHA256 或既有內容識別路徑；DB 備份成功但原始檔不齊時單獨揭露，不能標記完整備份。宜蘭 OA 現有12個鄉鎮市 ESRI 設定未載明再散布授權，連江目前未見 OA 縣市目錄；均不把可查詢地圖當作合法開放整庫。
