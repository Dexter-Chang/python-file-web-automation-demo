繁體中文 | [English](README.en.md)

# Python 檔案自動化 Demo

把雜亂的 CSV／Excel 自動清理、去重、合併成可用的報表，同一批資料重跑也不會重複寫入。

這是一個精簡的作品集 demo，展示我怎麼用 Python 建立商業資料的清理、標準化、合併與匯出流程，並搭配簡單的操作介面。

**線上 Demo：** [Demo 網址](https://python-file-web-automation-demo.whotiger.com/)

> 這個 repo 公開是為了作品展示與客戶評估。
> 它是 demo，不是完整的正式版套件。
> 正式環境部署、安全強化與依客戶需求客製的實作，以付費案件提供。

![Demo 預覽](samples/file-automation-cover.png)

## 這個 Demo 展示什麼

- CSV／Excel 清理流程
- 欄位標準化與正規化
- 移除重複資料
- 產生摘要並匯出
- 公開網頁上的資料也能接進同一個流程
- 給非技術人員使用的簡單介面

## SQL 層：安全重跑與驗證查詢

清洗流程原本只在單次執行內去重。SQL 層處理的是**同一批資料再次送進來**的情況：清洗後的資料以 email 為主鍵寫進 SQLite，所以重跑不會改變任何東西。

```bash
python -m src.db_demo --reset      # 把範例檔載入兩次，再執行 SQL 檢查
python src/main.py --db output/customers.db   # 正式執行：同時更新或寫入 SQLite 檔
```

Demo 的輸出範例：

```text
Load #1: read 6, kept 3, duplicates removed 1, invalid 2 (balanced: True) -> inserted 3, updated 0, unchanged 0; rows in table: 3
Load #2: read 6, kept 3, duplicates removed 1, invalid 2 (balanced: True) -> inserted 0, updated 0, unchanged 3; rows in table: 3
```

**怎麼讓重跑變得安全**（`src/database.py`）

- email 是資料表的主鍵。每一列先查一次：沒有就新增、內容相同就略過、有變動就更新。沒變動的列完全不會被碰到。
- 整批載入是一筆交易：只要有一列有問題，就什麼都不寫入。
- 每次載入都記錄在 `load_runs` 資料表（讀入、新增、更新、未變動的列數），所以重跑會清楚顯示「新增 0、未變動 3」。

**怎麼驗證清理結果**（`sql/validation_checks.sql`）

| 檢查 | 找什麼 | 用到的 SQL |
|---|---|---|
| 筆數對帳 | 讀入列數 = 保留 + 移除的重複 + 無效 | Python，在執行摘要上檢查 |
| `duplicate_email_ignoring_case` | 只差大小寫的相同 email | `GROUP BY` + `HAVING` |
| `missing_required_fields` | 必填欄位是空的 | `WHERE` + `trim` |
| `phone_not_digits_only` | 電話號碼還留著標點符號 | `GLOB` |
| `invalid_date` | 格式錯誤或不存在的日期，例如 2026-02-30 | `GLOB`、`date()` 來回轉換 |
| `load_ledger_mismatch` | 某次執行記錄的「新增」數和實際建立的列數不符 | `LEFT JOIN` + `GROUP BY` |
| `review_amount_outliers` | 金額超過其他列平均的 3 倍（需人工確認，不算失敗） | 相關子查詢 |

每個檢查都會回傳違規的列，所以回傳 0 列就代表通過。測試（`tests/test_database.py`）會刻意放入已知的錯誤資料，確認每個檢查都抓得到，所以一個什麼都不回傳的壞檢查會讓測試失敗。

寫測試時發現兩件事：SQLite 的 `date()` 不會拒絕 2026-02-30，而是悄悄把它變成 2026-03-02（所以檢查改成比對來回轉換的結果）；而「超過平均 3 倍」這條規則，如果平均值把該列自己也算進去，在小資料表上永遠不會觸發（所以改成和其他列比較）。

這一層目前只在命令列與測試中使用，線上網頁版 demo 沒有接資料庫。

## 常見的客戶使用情境

- 清理雜亂的試算表匯出檔
- 合併來自不同團隊或系統的檔案
- 統一客戶或商業資料的格式
- 把重複的資料清理工作變成可重複使用的流程
- 為營運團隊建立小型的內部自動化工具

## 商業合作

如果你需要可上線的正式自動化工具、客製規則、部署協助，或要整合進你的內部流程，我另外以付費案件提供。
