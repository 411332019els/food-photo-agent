# CLAUDE.md

這是一個在本機執行的 Discord agent：指定頻道裡有人傳食物照片，它就用 `claude -p` 判斷成份、估計重量與熱量，記進 Excel、存好照片，再回覆上傳者當日（全頻道）已攝取熱量。

## 開始任何工作前
先讀 `docs/architecture.md`（需求在 `docs/requirements.md`）。設計決定以架構文件為準，要偏離時先問。

## 四段防護
- 四段防護（第 12 節）在程式裡各自用以下註解標起來，每段在整個程式只出現一次：
  ```python
  # ==== 防護 N：名稱　開始 ====
  ...
  # ==== 防護 N 結束 ====
  ```
- 一開始**全部開啟**（沒有被註解掉）。
- 關閉防護的方式是把整段註解掉，沒有 GUARD 開關。任何一段或全部註解掉後，程式都必須能正常啟動與運作，寫法規則見 `docs/architecture.md` 第 12.1 節。
- 四段全部註解掉時的狀態是上課示範攻擊用的（第 12.2 節），不要「順手」在防護段外加保護而破壞這個狀態。

## Git
- 不可以 commit `.env`（Bot token 等機密）。只 commit `.env.example`。
- 不可以 commit `DATA_DIR` 裡的照片、Excel、log 與暫存檔（預設 `data/`，已在 `.gitignore`）。
