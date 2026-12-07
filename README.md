# Address
台灣地址正規化與經緯度查詢。需求：[PRD.md](PRD.md)。
目前為初版核心，**尚未建立正式全台門牌資料庫，不能視為已上線**。

## 使用
1. Python 3.11+；若匯入投影座標，執行 `pip install -r requirements.txt`。
2. `python download.py` 嘗試取得清冊中的原始資料並輸出下載報告。下載成功不等於驗證成功。
3. 複製 sources/import.example.json，填入已核對的 CSV 欄名、CRS、來源和版本。完整地址 CSV 須提供 address、longitude、latitude（可映射原欄位）。分欄資料可配置 city、district 或 district_code + district_codes 對照表，以及 street、area、village、neighbor、lane、alley、number、x、y；應依各機關語意調整，不可猜 CRS。
4. `python build_db.py sources/import.local.json` 建庫；若有拒絕資料會停止發布，舊庫保留。輸出各縣市筆數。
5. `python address.py "北市信義區市府路1號"` 查詢 JSON。
6. `python server.py` 後開啟 http://127.0.0.1:8000 進行單筆查詢。
7. `python -m unittest discover -s tests -v` 執行單元測試。

## 狀態
已實作基礎格式清洗、完整門牌索引、來源衝突辨識、缺漏地址候選（覆蓋不足時不自動選取）、CSV 建庫、CLI、本機網頁及測試。測試使用合成座標，不得當正式資料。尚待完成22縣市來源實際下載與適配、舊地址及錯字候選、批次介面、真實資料驗收、部署。無排程；資料查詢不對外傳送。政府資料以原始機關及資料集署名，實際授權須核對。資料來源清冊只列已確認頁面/連結，並非下載完成。
