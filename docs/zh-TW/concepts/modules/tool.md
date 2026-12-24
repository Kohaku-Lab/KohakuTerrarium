---
title: 工具
summary: LLM 可呼叫的具名能力：shell 命令、檔案編輯、網頁搜尋等等。
tags:
  - concepts
  - module
  - tool
---

# 工具

## 它是什麼

**工具 (tool)** 是 agent *做事* 的方式。它是一種向控制器註冊的可執行能力，LLM 可以用名稱加上參數來呼叫它。

在多數人的心智模型裡，工具就是「LLM 可以呼叫的函式」：`bash`、`read`、`write`、`grep`、`web_search`。這樣說沒錯，但還不完整。工具也可以是通往另一個 agent 的訊息匯流排、狀態機控制柄、巢狀生物、權限閘門，或同時兼具這些身分。

## 為什麼它存在

聊天機器人只有嘴。工具讓 agent 長出手。沒有工具時，LLM 只能說話；有了工具，它就能在世界裡做各種工作。

這個框架的工作，是讓工具執行變成**容易使用，也容易撰寫**：感知串流的派發、平行執行、上下文傳播、背景作業，以及型別化中繼資料。每個既有 agent 產品幾乎都會重做其中某個子集；把它一次做好放進底層，就不用一直重複造輪子。

## 我們怎麼定義它

一個工具會實作：

- 一個**名稱**與簡短描述（自動插入 system prompt）
- 一份 **args schema**（`parameters`），相容於 JSON Schema
- 一個非同步 **`execute(args, context)` → `ToolResult`**
- 一種**執行模式**：`direct`（預設）、`background` 或 `stateful`
- 可選的**完整文件**（`get_full_documentation()`），透過 `info` 框架命令按需載入
- 可選的 **prompt 貢獻**：一小段提示，在組合好的 system prompt 裡出現一次
- 可選的**並行資訊**：這個工具能不能和其他會改動東西的工具同時執行

工具分成兩大類：

- **由 executor 執行的工具**：一般情況，executor 呼叫工具的 Python 實作。
- **Provider-native 工具**：由 provider 自己執行。它仍出現在 registry 與 prompt 裡，但 executor 不會執行它；LLM provider 把它轉成自己的工具宣告，並把結構化的內容帶回來。典型例子是 Codex 代管的工具與 Codex 上的 `web_search`。

執行模式：

- **Direct**：在同一輪中等待工具完成；結果會作為 `tool_complete` 事件回饋。
- **Background**：提交後立即返回；結果會在之後的事件中送達。
- **Stateful**：跨多輪互動；像 generator 一樣的工具，可產出中間結果供 agent 回應。

### 取消與結清

對 executor 擁有的工具，`await executor.cancel(job_id)` 回傳是否發出了取消請求。它不會等工具結束，也不會等結果到達控制器。未知或已完成的任務回傳 `False`。

有三個不同的界線：

1. **已請求取消。** 任務已被要求停止。在它執行或做非同步清理期間，job 仍是 `RUNNING`；它仍出現在執行中 job 的查詢裡，並擋住切換分支、修改與重新產生。
2. **執行已結清。** 工具已回傳，或取消已展開完畢。executor 記錄它的終結狀態與結果。取消生效時得到 `CANCELLED` 與 `JobResult.cancelled=True`，包括任務第一次執行之前的取消。壓下取消的工具則保留它實際的成功或錯誤結果。
3. **完成交接已結清。** 要送達的結果已經過它的完成擁有者，而且 agent 等待中或進行中的輸入處理已經結束。交接期間仍不能切換歷史分支、修改或重新產生。目前分支上的一般輸入，依平常的規則仍可接受。

宣告為背景的工具，與執行中轉為背景的直接工具，有相同的取消結果。前者由 executor 擁有完成的送達，後者由轉背景的 handle 擁有；兩者只會有其一，不會為同一個結果各通知一次。關閉控制器通知的工具不需要回饋回合。

`executor.wait_for(job_id)` 等待的是執行，不是控制器取用結果。取消是合作式的，不會還原外部的副作用。因此，不回傳或不結束取消的工具會一直擋住那些歷史操作。直接工具呼叫被中斷之後，下一回合也會等到它的結果能與該呼叫配對，最多五秒：到時還沒結束的工具，會先替它回答（「可能還在執行」），生物繼續工作，只有這個 job 還列為執行中。單獨停止一個呼叫也一樣：回合不等它，繼續下去。這種 job 之後才回傳的內容留在 job 上，不會再告訴生物一次。再一次中斷可以撤回那個等待中的回合。這份契約不保證當機安全的執行，也不保證外部副作用恰好發生一次。

## 我們怎麼實作它

工具會註冊到 `Registry`（`core/registry.py`）。控制器的 stream parser 會在工具區塊結束時偵測到它，並立刻呼叫 `Executor.submit_from_event(...)`。executor 會建立 `asyncio.Task`；多個工具可平行執行。

在原生工具呼叫模式下，provider 還會收到每個已註冊工具的結構化 schema。Provider-native 工具不經 executor 執行，而是作為原生能力交給 provider。

每次工具執行都會收到一個 `ToolContext`，其中帶有：

- 生物的工作目錄；
- 工作階段（記憶、私有頻道）；
- 環境（共用頻道，如果有的話）；
- 檔案防護（先讀後寫、路徑安全）；
- 檔案讀取狀態（用於去重）；
- agent 名稱；
- job store（讓 `wait` / `read_job` 框架命令能找到這個工具的作業）。

內建工具包含 shell（`bash`）、Python（`python`）、檔案操作（`read`、`write`、`edit`、`multi_edit`）、搜尋（`glob`、`grep`、`tree`）、Web（`web_fetch`、`web_search`）、通訊（`send_message`）、記憶（`memory`、`search_history`）、內省（`info`、`stop_task`）、provider-native 媒體（使用 Codex 登入時的 `image_gen`），以及圖管理（`group_add_node`、`group_channel`、`group_wire`、…；註冊在生態瓶的每隻生物上）。

## 因此你可以做什麼

- **把工具當成訊息匯流排。** `send_channel` 會寫入某個頻道；每個監聽者身上的 `ChannelTrigger` 都會收到。一個工具加上一個 trigger，就是[群組聊天](../patterns.md)，不需要新增任何原語。
- **把工具當成狀態控制柄。** `context.session.scratchpad` 就是典型的 KV API；任何協作中的工具都可以透過它會合。
- **會安裝 trigger 的工具。** 任何通用 trigger 類別（預設為 `TimerTrigger`、`ChannelTrigger`、`SchedulerTrigger`）都能以工具形式暴露：在 `tools:` 下列出 `type: trigger`，就會讓 `add_timer` / `watch_channel` / `add_schedule` 出現在工具清單中，而呼叫它就會把該 trigger 安裝到活躍的 `TriggerManager` 上。`group_add_node` 則會把一隻新的生物生成到呼叫者的圖裡。
- **自帶指引的工具。** 工具可以貢獻一小段 prompt，說明怎麼安全、有效地使用它。這些提示會以固定的順序放在工具清單與框架提示之間。
- **其實是 provider 能力的工具。** 對模型來說是工具，對執行期來說不是：provider-native 工具照常註冊，由 provider 執行，框架再把它回傳的產物存進工作階段。`image_gen` 則是普通工具，它呼叫 Codex 的 Images 端點，所以用其他模型時也能用。
- **包裝子代理的工具。** 任何子代理呼叫本身就是工具形狀，因為 LLM 仍然是用名稱加參數去呼叫它。
- **會執行 agent 的工具。** 因為工具就是普通 Python，某個工具可以內含一隻 agent，例如先用一個小型判斷 agent 檢查參數，再派發真正動作的 guard 工具。參見 [patterns](../patterns.md)。

## 不要被它框住

工具不必是「純函式」。它們可以改變狀態、啟動長時間工作、和其他生物協調，或編排整個生態瓶。它們也不必很直觀：一個唯一效果只是把工作階段標記成「準備好壓縮了」的工具，也完全合理。抽象的重點只是「LLM 可以呼叫的某個東西」；至於呼叫背後發生什麼，框架不會替你設限。

## 另見

- [impl-notes/stream-parser](../impl-notes/stream-parser.md)：為什麼工具會在 LLM 停止前就開始執行。
- [子代理](sub-agent.md)：那個「它也是一種工具」的兄弟概念。
- [頻道](channel.md)：把工具當訊息匯流排的另一半。
- [模式](../patterns.md)：工具的各種非常規用法。
- [reference/builtins.md：Tools](../../reference/builtins.md)：完整目錄。
