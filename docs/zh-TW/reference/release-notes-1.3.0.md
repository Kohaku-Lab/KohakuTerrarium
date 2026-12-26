---
title: v1.3.0 發布說明
summary: KohakuTerrarium v1.3.0 的最終發布說明。
tags:
  - reference
  - release
  - changelog
---

# KohakuTerrarium v1.3.0 發布說明

發布日期：2026-04-30

v1.3.0 是 KohakuTerrarium 到目前為止最大的一次發布。它把新的執行期層級放進公開 API、加入 Studio 作為 Terrarium 上面的管理層、讓供應商和對話的行為更穩固，並照最後定案的 v1.3 設定格式更新了文件。

完整比較：[`v1.2.0...v1.3.0`](https://github.com/Kohaku-Lab/KohakuTerrarium/compare/v1.2.0...v1.3.0)

## 重點

### 新的公開層級：Studio → Terrarium → Creature

框架現在照三個清楚的層級來寫文件和提供介面：

- **Creature**：單獨的 agent 執行期，有自己的控制器、工具、sub-agent、觸發器、記憶、外掛和 I/O。
- **Terrarium**：不呼叫 LLM 的引擎，用圖的形狀容納生物。單獨的生物是只有一隻生物的圖；團隊是用頻道接起來的連通圖。
- **Studio**：引擎上面的管理層，管目錄、身分、進行中的對話、存下對話的保存、attach 串流和編輯器。

主要的匯入現在包含：

```python
from kohakuterrarium import Studio, Terrarium, Creature, EngineEvent, EventFilter
```

嵌入程式的文件現在以 `Studio`、`Terrarium` 和 `Creature.chat()` 為主；需要自訂輸出處理或直接控制事件時，底層的 `Agent` 仍然可以用。

### 統一的 Terrarium 引擎

Terrarium 執行期現在用同一個圖引擎處理單一生物和多生物的工作。

新增和擴充的功能：

- `Terrarium.with_creature(...)`：只有一隻生物的圖。
- `Terrarium.from_recipe(...)`：多生物的配方。
- `Terrarium.resume(...)`、`adopt_session(...)`：接手存下的對話。
- 執行中改圖：熱插拔、connect、disconnect、圖的合併和分開。
- 引擎層級的頻道和輸出接線。
- 訂閱引擎事件：生命週期、文字、活動、頻道、圖的變化、處理的邊界、對話分叉和錯誤。

### Studio 管理層

`kohakuterrarium.studio` 現在是 API、網頁介面和嵌入程式共用的管理中心。

Studio 的命名空間包含：

- `studio.catalog`：套件、內建項目、工作區的生物和模組、範本、內省。
- `studio.identity`：API 金鑰、Codex OAuth、LLM profile／backend／預設值、原生工具設定、MCP、介面偏好。
- `studio.sessions`：進行中對話的生命週期、單一生物的聊天／控制／狀態、圖、接線、外掛、換模型、記憶搜尋。
- `studio.persistence`：存下對話的列表／解析／恢復／分叉／歷史／檢視器、artifact、匯出。
- `studio.attach`：即時聊天、頻道旁觀、log、trace、檔案和 PTY 的 attach 方式。
- `studio.editors`：工作區生物和模組的增刪改、產生範本、檢查、範本、YAML 輔助函式。

### 對話檢視器、即時 trace 和保存的改進

對話這一層的檢視器豐富很多，保存也更可靠：

- 對話總覽：輪次、token、花費、工具呼叫、錯誤、壓縮、分叉和附加的 agent。
- 對話重播和事件／trace 檢視。
- 每輪彙總，舊對話則推算出彙總。
- 匯出 Markdown、HTML、JSONL。
- 比較和來源脈絡檢視。
- 供應商產生檔案的 artifact route。
- 網頁介面上的即時 trace／事件串流。
- 修正 sub-agent 的 token 和花費計算、取消的 sub-agent 用量、各次 sub-agent 執行的 token 分開計算、重播去重，以及壓縮快照的重播。
- 事件快取的寫出關卡和每輪結束時的寫出，讓別的 process 讀得到目前的紀錄。
- 長對話和 studio 的保存路徑，KVault 掃描不再受預設一萬個 key 的上限限制。

### 原生 Anthropic 供應商

v1.3.0 加入用官方 `anthropic` SDK 的原生 Anthropic Messages API 供應商。

值得注意的行為：

- `backend_type: anthropic` 現在是正式的後端類型。
- 內建的 Anthropic profile 用原生 Messages API，而不是 Anthropic 的 OpenAI 相容 endpoint。
- 內部的 OpenAI 格式訊息在供應商那一層轉換。
- 原生的 Anthropic content block 和 tool-use block 可以在 KT 的訊息／工具呼叫紀錄裡完整來回。
- 支援串流文字、thinking 增量、tool-use JSON 增量、用量計算和提示詞快取標記。
- `thinking`、`service_tier`、`top_k`、`top_p`、`stop_sequences`、`tool_choice`、`extra_headers` 等 Anthropic 欄位可以直接傳過去。

### 供應商重試和復原加強

LLM 這一層現在讓各供應商共用重試和復原的機制。

改進包括：

- 共用的 `RetryPolicy`，可設定重試的類別、延遲、抖動和次數上限。
- 把錯誤分成：使用者錯誤、超過長度、頻率限制、伺服器錯誤、暫時的傳輸失敗和未知失敗。
- OpenAI 相容供應商、原生 Anthropic 和 Codex OAuth 串流都支援重試。
- 沒有狀態碼的 httpx 傳輸失敗、429、整個 5xx 範圍，以及 `RemoteProtocolError` 之類的 Codex 串流中斷都會重試。
- 工具輸出太大的那一輪，緊急丟掉部分 context 來復原。
- 清理供應商輸出串流裡的 surrogate 字元。
- 清理送給 OpenAI 的請求，KT 內部的圖片 metadata 不會送出去。

### Notebook 工具

新增兩個支援 Jupyter notebook 的內建工具：

- `notebook_read`
- `notebook_edit`

它們提供有保護的 notebook 檢視和依序的 cell 修改，支援 cell 位移、指定 ID、輸出顯示模式、取代／插入／刪除、嚴格／部分／盡量完成的策略、有上限的 diff，以及改過的程式 cell 預設清除輸出。

### 執行期 budget 外掛的最後定案

執行期預算現在由一個需要自己開啟的內建外掛 `budget` 管理。文件和範例都改成 v1.3 的最後格式：

```yaml
default_plugins: ["auto-compact"]
plugins:
  - name: budget
    options:
      turn_budget: [40, 60]
      tool_call_budget: [75, 100]
      walltime_budget: [300, 600]
```

舊的分開名稱（`budget.ticker`、`budget.alarm`、`budget.gate`）、`default-runtime` 這個外掛包名稱，以及 sub-agent 最上層的預算欄位，都不是 v1.3 的公開 API。`compact.auto` 仍是外掛名稱，`auto-compact` 仍是內建的外掛包。

### 工具執行和 MCP 的更新

- `bash` 和 `python` 支援每次呼叫的 `timeout`；`timeout: 0` 讓那次呼叫不套用設定的逾時。
- 工具輸出在 executor 這一層統一整理。
- 文字輸出以 UTF-8 位元組計算上限。
- 多模態工具輸出安全地寫進 log 和 context。
- 原始的圖片 data URL 盡量存成對話的 artifact。
- 原生工具選項的保存和檢查更穩固，特別是私有選項和 `image_gen`。
- MCP 支援 stdio、SSE、streamable HTTP 傳輸的統一處理，加上連線逾時和原生 MCP 工具 schema。

### 前端和網頁介面的更新

Vue 網頁介面的對話和 studio 有大幅改進：

- 對話檢視器工作區。
- 總覽、對話、費用、比較、搜尋和 trace 分頁。
- 即時事件串流的 store／composable。
- Trace 時間軸、篩選、事件列和事件細節。
- 以引擎為基礎的對話 API。
- 多模態的編輯重跑和限定範圍的 canvas 行為。
- 重跑後聊天分支重新同步。
- 原生工具選項的檢查。
- 介面文字的語言擴充到英文、簡體中文、繁體中文、日文、韓文和德文。

## 相容性和遷移注意事項

### Python API

- 新的嵌入程式請優先用 `Studio`、`Terrarium` 和 `Creature`。
- `Agent.from_path(...)` 仍可用於更底層的控制。
- 對引擎裡正在跑的生物，建議用 `Creature.chat(...)` 做串流文字介面。
- 相容用的 serving 包裝還在，但新的 API 和網頁介面程式應該用 Studio／Terrarium 的服務。

### Anthropic profile

- `backend_type: anthropic` 選用原生 Anthropic 供應商。
- OpenAI 相容的供應商應該繼續用 `backend_type: openai`。
- 舊的行內 Anthropic／OpenAI 相容設定仍照相容方式處理，除非設定成原生 Anthropic 行為。

### 預算設定

- 執行期預算的行為由外掛負責。
- 輪次、時間和工具呼叫次數，用 `budget` 外掛的 `plugins[].options` 明確指定。
- `max_iterations` 仍是另一個舊的次數上限，和執行期的 `budget` 外掛無關。

### API 和網頁內部

- 現有前端 client 需要的公開和舊版 HTTP 網址保留下來。
- route 的內部實作移向目錄／身分／對話／保存／attach 服務。
- 匯入私有 API route 模組的外部整合，應該改用文件記載的 HTTP endpoint，或 Python 的 `Studio`／`Terrarium` API。

### 對話

現有的 `.kohakutr` 對話在重播、token 和花費計算、檢視器推算、artifact 處理和長對話掃描上應該都會更好。

## 值得一提的修正

- 修正對話事件的寫出和長對話的 KVault 掃描。
- 修正 sub-agent 外掛 hook 在父 agent 和 sub-agent 共用的工具實例之間外洩。
- 修正 sub-agent 預設模型的佔位值處理：`subagent-default`、`default`、`inherit`、`parent` 現在會沿用父 agent 的 LLM，而不是被當成模型 ID 送給供應商。
- 加上供應商重試處理，修正 Codex OAuth 串流的暫時性失敗。
- 修正沒有狀態碼的 httpx 供應商錯誤的重試分類。
- 修正 Unicode surrogate 造成串流當掉。
- 修正 Codex 串流的 surrogate 清理。
- 修正 KT 內部圖片 metadata 洩漏到 OpenAI 請求內容。
- 修正檢視器的 sub-agent 用量總計。
- 修正重播重複和壓縮快照的保留。
- 修正各次和已取消的 sub-agent token 計算。
- 修正輸出接線自己觸發自己的迴圈。
- 修正有 root 的生態瓶透過引擎執行。
- 修正 `kt serve` 常駐程式回報綁定的連接埠。
- 修正套件資料，讓內建 sub-agent 的提示詞和 Studio 編輯器範本包進 wheel。
- 修正前端的分支和重跑同步，以及多模態 canvas 行為。

## 打包和發布流程

- Python 套件版本是 `1.3.0`。
- 前端套件版本是 `1.3.0`。
- 發布流程由 tag 驅動：推送 `v1.3.0` 會讓 GitHub Actions 建置前端資源、wheel、sdist、桌面版產物、發布到 PyPI，並建立 GitHub release。
- 本機的 `dist/` 輸出不是發布的依據。

## 發布準備時做的驗證

- `ruff check src/ tests/`：通過。
- `black --check src/ tests/`：通過；Black 出現已知的 Python 3.13 對 3.14 安全檢查警告。
- `pytest`：`4012 passed, 13 skipped, 1 warning`。
- `git diff --check`：乾淨。
- `npm run format:check --prefix src/kohakuterrarium-frontend`：通過。
- `npm run build --prefix src/kohakuterrarium-frontend`：通過，有原本就存在的 Vite chunk 大小和元件名稱警告。
- `python -m build --wheel`：成功，有原本就存在的 setuptools 授權欄位棄用警告。
