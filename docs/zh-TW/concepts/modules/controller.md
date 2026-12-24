---
title: 控制器
summary: 從 LLM 串流、解析工具呼叫並派發回饋的推理迴圈。
tags:
  - concepts
  - module
  - controller
---

# 控制器

## 它是什麼

**控制器 (controller)** 是生物的推理迴圈。它從佇列取出事件，要求
LLM 回應，派發回傳的工具與子代理呼叫，收集結果，然後決定是否繼續
迴圈。

它*不是*「大腦」。大腦是 LLM。控制器是那層很薄的程式碼，負責讓
LLM 真的能在時間中持續工作。

## 為什麼它存在

LLM 是無狀態的：你餵它訊息，它吐回更多訊息。agent 是有狀態的：它
有正在執行的工具、被派生出的子代理、持續進來的事件、逐步累積的回
合。總得有某個東西把兩者橋接起來。

沒有控制器的話，一隻生物不是會坍縮成單次 LLM round-trip（聊天機器
人），就是每種 agent 設計都得自己寫一套膠水。控制器就是那個把
「LLM + 迴圈 + 工具」變成可重用底層，而不是一次性拼裝膠水的關鍵零件。

## 我們怎麼定義它

把控制器的契約簡化後，大致是：

```
loop:
    events = 從佇列收集（可堆疊事件做 batch，遇到不可堆疊事件就中斷）
    context = 從 events 建立這一回合的輸入
    stream = LLM.chat(messages + context)
    for chunk in stream:
        輸出文字 chunk
        派發解析出的 tool / sub-agent / framework-command 區塊
    等待 direct-mode 工具與子代理完成
    把它們的結果作為新事件餵回去
    繼續迴圈或結束
```

有三個設計選擇值得點名：

- **單一事件鎖。** 每隻生物同一時間只會跑一個 LLM 回合。觸發器可
  以自由觸發，但它們只會排進佇列，不會中斷當前回合。
- **可堆疊 batching。** 一陣相似事件突發時（例如同一個 tick 有兩個
  工具完成），會合併成同一回合。
- **工作中收到的訊息。** 回合進行中送達的一切（使用者訊息、直接訊息或頻道訊息、
  觸發器、完成的背景工作），都會在執行中的工具返回後，依到達順序併入該回合。
  已完成的背景工作的結果排在最前，自成一則訊息，與使用者和其他人寫的內容分開。
  對於使用者訊息，模型還會讀到一句簡短的附註，說明手上的任務依然有效。模型一次讀到
  使用者的多則訊息時（不論在回合中還是回合開始時），它們會編號，並註明是分別傳送的、
  每則都要處理。「立即傳送」之後，模型會讀到哪項請求被打斷。聊天、歷史與匯出只顯示
  使用者輸入的內容。以 `agent.run(...)` 等待的輸入有自己的回合，只有
  同一個發送者後來的事件會排在它後面。
- **無論模型寫了什麼，歷史始終有效。** 沒有 id 或重複使用舊 id 的呼叫會得到新的
  id，不能用的名稱會被清理；參數不是 JSON 物件的呼叫不會執行，而是回傳錯誤。空的
  回答不會再送給模型。回合被停止時，已經說出的內容會留在對話裡。
  舊版本儲存的工作階段裡若有這樣的呼叫，送出時也同樣修正，檔案保持原樣。
- **工具在串流中途派發。** 控制器不會等 LLM 整段說完才觸發工具。
  見 [impl-notes/stream-parser](../impl-notes/stream-parser.md)。
- **可以插手的地方。** 工具呼叫可以在 executor 看到之前改寫，回答可以在 LLM
  說完之後改寫，控制器命令也可以增加。

## 我們怎麼實作它

主要類別是 `Controller`（`core/controller/controller.py`）。它持有事件用的
`asyncio.Queue`、LLM 輸出串流的 parser 狀態機，以及對生物
`Registry`（工具）、`SubAgentManager`、`Executor` 與
`OutputRouter` 的參照。

控制器也有自己的命令表。內建的 `info`、`jobs`、`read_job`、`wait` 一直都在；套件與外掛
可以再加，有程序性技能的生物會自動得到 `skill` 命令。

關鍵不變條件：

- `_processing_lock` 會在整個「collect → stream → dispatch → await
  → loop」流程中持有。
- 不可堆疊事件（錯誤、優先訊號）會中斷當前 batch，自己拿到獨立回合。
- 控制器絕不直接呼叫工具；它會把工作交給 `Executor`，由後者產生
  `asyncio.Task`。
- Provider-native 工具會向 LLM 宣告，但不交給 executor 執行。
- `post_llm_call` 外掛改寫最後的回答時，畫面上的文字會跟著更新，並發出一筆可供稽核的
  活動事件。

## 因此你可以做什麼

- **在工作階段中途切換 LLM。** `/model` 使用者指令或 `switch_model`
  API 會原地切換 LLM provider。控制器不在乎自己正在和哪個 provider
  對話。
- **動態 system prompt。** `update_system_prompt(...)` 追加或替換提示詞，從下一次
  請求起生效。對話進行中時，模型在最新一則訊息旁邊讀到追加的文字，提示詞本身在下一次壓縮後
  才包含它，供應商的 prompt 快取因此保持有效。替換則立刻重建提示詞：舊的文字不再存在，
  快取也隨之失效（見
  [prompt 組合](../impl-notes/prompt-aggregation.md)）。
- **重生某一回合。** `regenerate_last_response()` 會告訴控制器用當前
  狀態重新執行上一個 LLM 呼叫。該回合中在這個回答之前的內容會保留，對話與紀錄的新分支
  都有：先前的回答及其工具、中途加入的訊息，以及背景工作送達的結果。
- **從任何地方注入事件。** 因為一切都經過事件佇列，plugin、工具，
  或外部 Python 程式都可以呼叫 `agent.inject_event(...)`，控制器會
  按順序處理它。

## 不要被它框住

沒有控制器的生物是說不通的：沒有迴圈就沒有 agent。但迴圈的*形狀*
是可以談的。plugin hook（`pre_llm_call`、`post_llm_call`、
`pre_tool_execute`、…）讓你能從外部重寫迴圈中的每一步，而不必碰
`Controller` 類別本身。見 [外掛](plugin.md)。

## 另見

- [組成一個 agent](../foundations/composing-an-agent.md)：控制器位在什麼位置。
- [impl-notes/stream-parser](../impl-notes/stream-parser.md)：為什麼工具會在 LLM 停下前就開始。
- [impl-notes/prompt-aggregation](../impl-notes/prompt-aggregation.md)：控制器實際在驅動的是哪一份提示詞。
- [reference/python.md：Agent, Controller](../../reference/python.md)：簽名。
