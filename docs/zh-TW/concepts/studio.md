---
title: Studio
summary: Terrarium 引擎之上的管理層：目錄、身份、對話、持久化、attach 政策與編輯器。
tags:
  - concepts
  - studio
  - architecture
---

# Studio

## 它是什麼

**Studio** 是 `Terrarium` 執行引擎上面的管理層。
它不是介面，也不是另一個 agent。它是一套共用的 Python 介面，
把每個介面和自動化腳本本來都要各做一次的事集中起來：

- 套件和內建模組的**目錄**查詢；
- LLM profile、API 金鑰、MCP、介面偏好這些**身分**資料；
- 進行中**對話的生命週期**；
- 存下對話的**保存**：列出、恢復、fork、歷史、匯出；
- 即時的 **attach 方式**：聊天、旁觀頻道、trace、log、工作區檔案、pty；
- **編輯器**：工作區裡生物和模組的新增修改，以及產生範本。

Python 的入口是 `kohakuterrarium.Studio`。HTTP API、網頁介面、
`kt` 指令和你自己的程式都應該呼叫同一套 Studio 操作，
不要各自重寫目錄、對話、設定的邏輯。

## 三層

從程式的角度，有三個入口：

| 入口 | 哪一層 | 管什麼 |
|---|---|---|
| `Agent` / 生物內部 | 生物 (creature) | 一個 LLM 控制器，帶工具、觸發器、sub-agent、外掛、記憶、I/O。 |
| `Terrarium` | 執行期引擎 | 活著的生物、圖拓樸、頻道、輸出接線、熱插拔、引擎事件。 |
| `Studio` | 管理層 | 目錄、身份、活動對話、存下的對話、attach 政策、編輯器流程。 |

下面的層不匯入上面的層：

- 生物的程式碼不知道 `Terrarium` 或 `Studio` 存在。
- `Terrarium` 托管生物，但不知道 `Studio`、HTTP 或 CLI。
- `Studio` 包著一個 `Terrarium` 引擎（傳 `engine=`，或讓 `Studio()` 自己建一個），
  在上面加管理功能。狀態屬於每個實例：兩個 Studio 包兩個引擎，對話清單不會共用。
- `api/`、`cli/` 和前端都是 Studio 之上的 adapter。Studio
  本身拋出型別化的 `kohakuterrarium.errors` 例外；只有
  `api/` adapter 會把它們轉成 HTTP 狀態碼。

整體就是：一個執行引擎、一個管理層，上面接很薄的介面轉接層。

## 為什麼需要 Studio

在 Studio 之前，同樣的責任散落在好幾個地方：

- 套件列表同時在 `kt list` 和網頁 route 裡各寫一份；
- profile / 金鑰 / MCP 的邏輯分散在 `kt config`、`kt model`、
  `kt login` 和 `/api/settings`；
- 活動 agent 與生態瓶 route 各自重複一套生命週期邏輯；
- 已儲存對話的檢視 / 匯出 / diff / 恢復程式碼跟執行期的
  對話建立分家；
- WebSocket 的聊天 / log / 檔案 / 終端 endpoint 各自有自己的 attach 政策。

有了 Studio，每件事只有一份實作。命令列印出終端機的格式，HTTP API 回 JSON，
前端畫面板，但實際的工作都交給 Studio。

## Studio 的對話 vs Terrarium 的圖

`Terrarium` 管的是**圖**：連在一起、正在跑的生物。
獨立生物是一張圖。多生物團隊也是一張圖。
連接兩張圖會合併；斷開可能造成分割。

使用者或介面在管理一張圖時，Studio 把它叫做**對話 (session)**。這個對話物件帶著：

- `session_id`：圖的 id；
- `name`：列表裡顯示的名字；`has_root`：是否有一隻生物是團隊的 root；
- 生物摘要，給 UI 分頁和生物層級操作用；
- Studio 在意的 metadata，例如 config path、工作資料夾、建立時間。

這也是公開的活動對話 API 用
`/api/sessions/{sid}/creatures/{cid}/...` 這種 URL 的原因：
生物操作永遠以擁有它的圖 / 對話為範圍。

存下的對話是另一回事：它們是磁碟上的 `.kohakutr` 檔。
Studio 的 persistence 可以列出它們、恢復進執行中的引擎、
fork 它們，並產生事後檢視用的 payload。

## 由 Studio 代管的設定

有些執行功能由管理的人設定，而不是寫在配方或生物裡。
[Drive](multi-agent/drive.md) 是現在的例子，可以看出誰負責什麼。

引擎的設定是**從外面傳進去的**：`Terrarium` 接受顯式的 `drive_config` /
`drive_registrations` / `drive_store` 參數，從不讀 `~/.kohakuterrarium`
或向 Studio 要什麼。**設定由 Studio 代管**：它讀取並檢查設定檔
（[`drive-settings.yaml`](../reference/configuration.md)），和已安裝的註冊項目錄合在一起，
整理成一份明確的內容，在它建立引擎時傳進去。

```text
web / CLI / TUI 轉接器
  -> Studio 設定 + 目錄
  -> 解析顯式 Drive 參數
  -> Terrarium(drive_config=..., drive_registrations=...)
  -> creature 注入
```

這樣安排的結果：

- 寫程式的人可以完全不經過 Studio，直接傳物件（見
  [從 Python 使用 Drive](../guides/programmatic-drive.md)）。把現有的引擎傳給
  `Studio(engine=...)`，絕不會用設定檔蓋掉那個引擎已經指定的設定。
- 儲存設定和套用到正在跑的引擎是**兩個分開**的操作，所以介面會老實回報
  `applied_live`、`restart_required` 或 `rejected`，不會假裝存好的檔案已經在用。
- HTTP route 和網頁的設定面板都呼叫同一個 Studio，它們不是另一個管設定的地方。

## Attach 方式

不是每隻生物都是聊天機器人。監控生物可能沒有使用者輸入；
排程生物可能只寫 log；多 agent 團隊可能需要的是旁觀頻道，
而不是聊天框。所以 Studio 把**跑**一隻生物和把介面**接上去**分開。

Attach 方式回答的是：「對這隻正在跑的生物或對話，哪些即時畫面和操作才合理？」

| 方式 | 讀寫 | 用途 |
|---|---|---|
| IO 聊天 | 讀寫串流 | 對話型生物。 |
| 頻道觀察者 | 唯讀串流 | 檢視圖的頻道流量，不打擾監聽者。 |
| Trace | 唯讀串流 | 引擎事件、輪次、圖的變化、工具活動。 |
| log | 唯讀串流 | process / 執行期 log。 |
| Workspace 檔案 | 瀏覽 / 監看 | 檔案面板與編輯器刷新。 |
| PTY | 讀寫終端 | 接到生物工作資料夾的 shell。 |

網頁介面透過 HTTP / WebSocket 轉接層提供這些。
目前 `Studio.attach` 只負責說明有哪些方式可用；
之後在那裡加給程式用的串流方法，不用改執行引擎。

## Studio 不是網頁介面

網頁介面是一個 UI。Studio 是網頁介面呼叫的 Python
管理層。不開網頁伺服器也能用 Studio：

```python
from kohakuterrarium import Studio

async with Studio() as studio:
    session = await studio.sessions.start_creature("@kt-biome/creatures/general")
    print(session.session_id)
```

你也可以跑網頁介面，它把 FastAPI route 與 WebSocket endpoint
掛在同一套 Studio / Terrarium 概念上：

```bash
kt web
```

兩條路的道理一樣：Studio 管對話，Terrarium 跑生物。

## 什麼時候用哪一層

- 要完全控制一隻生物的模組、事件佇列、輸出處理或寫測試時，直接用 **`Agent`**。
- 要在執行中改圖時用 **`Terrarium`**：加生物、接頻道、熱插拔、看引擎事件。
- 做介面、服務、自動化或腳本，需要給使用者用的管理功能（套件、設定、進行中和存下的對話、
  attach、編輯器）時，用 **`Studio`**。

## 延伸閱讀

- [生態瓶](multi-agent/terrarium.md)：Studio 包著的執行引擎。
- [從 Python 使用](../guides/programmatic-usage.md)：怎麼嵌入 `Studio` 與 `Terrarium`。
- [Studio 使用指南](../guides/studio.md)：任務導向的範例。
- [Python API](../reference/python.md)：簽名與命名空間地圖。
