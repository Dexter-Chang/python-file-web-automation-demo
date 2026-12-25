# AGENTS.md

給維護這個專案的人與 AI 編碼工具看的說明。對外介紹寫在 `README.md`。

這是公開 repo，本檔也看得到：不要寫金鑰、token、個人資料或本機路徑。

## 專案概要

Python 檔案自動化 demo：把雜亂的 CSV／Excel 清理、去重、合併成報表，也能從公開網頁擷取資料接進同一個流程。介面是 Streamlit，另有命令列與 SQLite 載入層。

## 檔案

| 檔案 | 用途 |
| --- | --- |
| `app.py` | Streamlit 網頁介面 |
| `src/pipeline.py` | 清理流程主幹：`process_dataframes()`（檔案）、`process_urls()`（網頁） |
| `src/cleaner.py` | 欄位標準化、清理、有效與無效列分流、去重 |
| `src/database.py` | SQLite 載入（以 email 為主鍵）與驗證查詢 |
| `src/web_fetcher.py`、`src/web_extractor.py` | 抓取網頁、擷取欄位 |
| `src/main.py` | 命令列批次處理 |
| `src/db_demo.py` | 範例檔載入兩次，示範重跑不會重複寫入 |
| `config/column_mapping.json` | 欄位別名對照 |
| `config/rules.json` | 必填欄位、輸出欄位、去重鍵、清理規則 |
| `sql/validation_checks.sql` | 驗證查詢，回傳 0 列代表通過 |
| `samples/` | 範例資料，線上 demo 也讀這裡 |

`input/`、`output/`、`archive/`、`logs/` 是執行時產生的資料夾，不進 git。

## 指令

套件裝在虛擬環境。`requirements.txt` 沒有列 pytest，跑測試前要另外安裝。

```bash
pip install -r requirements.txt pytest
streamlit run app.py               # 網頁介面，http://localhost:8501
python -m src.db_demo --reset      # SQL 層示範
python -m pytest -q                # 測試
```

## 修改時注意

- `src/main.py` 處理完會把 `input/` 的檔案**移到** `archive/`，不要拿唯一一份原始檔來試。
- 欄位別名與清理規則改 `config/`，不要寫死在程式裡。
- 判斷缺值要用 `pd.isna()`：pandas 3 的文字欄位會把 `None` 變成 `NaN`，`not value` 抓不到。
- 網頁範例只能讀 `samples/`；`input/` 不進 git，部署後不存在。
- SQLite 的 `date()` 會把 2026-02-30 悄悄換算成 2026-03-02，日期檢查要比對來回轉換的結果。
- 新增驗證查詢時，測試要放入已知的錯誤資料，確認真的抓得到。
- `README.md` 與 `README.en.md` 內容要一起改。
- 範例資料只用虛構內容。
- 推到 `main` 可能觸發線上 demo 重新部署；部署設定在 Railway 後台，不在 repo 裡。
