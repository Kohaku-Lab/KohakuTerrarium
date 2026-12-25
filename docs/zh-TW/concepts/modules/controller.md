---
title: 控制器
summary: 讀 LLM 串流、解析並派發工具呼叫、把結果送回去的推理迴圈。
tags:
  - concepts
  - module
  - controller
---

# 控制器

## 它是什麼

**控制器 (controller)** 是生物的推理迴圈。它從佇列拿事件、請 LLM 回應、
派發回答裡的工具和 sub-agent 呼叫、收結果，然後決定要不要再跑一圈。

它*不是*「大腦」，大腦是 LLM。控制器是很薄的一層程式碼，讓
LLM 能一直工作下去。

## 為什麼需要它

LLM 沒有狀態：你給它訊息，它回更多訊息。agent 有狀態：有正在跑的工具、
開出去的 sub-agent、不斷進來的事件、越積越多的輪次。總得有東西把兩者接起來。

沒有控制器，生物不是退化成一問一答的一次 LLM 呼叫（聊天機器人），就是每種
agent 設計都得自己寫一套接線。控制器讓「LLM + 迴圈 + 工具」成為可以重複
使用的底層，而不是每次重拼的接線。

## 它做什麼

簡化來看，控制器做的事是這樣：

```
loop:
    events = 從佇列收集（可堆疊事件做 batch，遇到不可堆疊事件就中斷）
    context = 從 events 建立這一輪的輸入
    stream = LLM.chat(messages + context)
    for chunk in stream:
        輸出文字 chunk
        派發解析出的 tool / sub-agent / framework-command 區塊
    等待 direct-mode 工具與 sub-agent 完成
    把它們的結果作為新事件餵回去
    繼續迴圈或結束
```

有幾個設計上的選擇值得一提：

- **單一事件鎖。** 每隻生物同一時間只會跑一個 LLM 輪次。觸發器可
  以自由觸發，但它們只會排進佇列，不會中斷目前這一輪。
- **可堆疊的事件併在一起。** 一下子來了好幾個類似的事件（例如同時有兩個
  工具做完），會併成同一輪。
- **工作中收到的訊息。** 一輪進行中送達的一切（使用者訊息、直接訊息或頻道訊息、
  觸發器、完成的背景工作），都會在執行中的工具返回後，依到達順序併入那一輪。
  已完成的背景工作的結果排在最前，自成一則訊息，與使用者和其他人寫的內容分開。
  對於使用者訊息，模型還會讀到一句簡短的附註，說明手上的任務依然有效。模型一次讀到
  使用者的多則訊息時（不論在一輪中還是輪次開始時），它們會編號，並註明是分別傳送的、
  每則都要處理。「立即傳送」之後，模型會讀到哪項請求被打斷。聊天、歷史與匯出只顯示
  使用者輸入的內容。以 `agent.run(...)` 等待的輸入有自己的輪次，只有
  同一個發送者後來的事件會排在它後面。
- **無論模型寫了什麼，歷史始終有效。** 沒有 id 或重複使用舊 id 的呼叫會得到新的
  id，不能用的名稱會被清理；參數不是 JSON 物件的呼叫不會執行，而是回傳錯誤。空的
  回答不會再送給模型。輪次被停止時，已經說出的內容會留在對話裡。
  舊版本存下的對話裡若有這樣的呼叫，送出時也同樣修正，檔案保持原樣。
- **工具在串流中途派發。** 控制器不會等 LLM 整段說完才觸發工具。
  見 [串流剖析器](../impl-notes/stream-parser.md)。
- **可以插手的地方。** 工具呼叫可以在 executor 看到之前改寫，回答可以在 LLM
  說完之後改寫，控制器指令也可以增加。

## 怎麼實作的

主要類別是 `Controller`（`core/controller/controller.py`）。它持有事件用的
`asyncio.Queue`、LLM 輸出串流的 parser 狀態機，以及對生物
`Registry`（工具）、`SubAgentManager`、`Executor` 與
`OutputRouter` 的參照。

控制器也有自己的指令表。內建的 `info`、`jobs`、`read_job`、`wait` 一直都在；套件與外掛
可以再加，有 process 性 skill 的生物會自動得到 `skill` 指令。

幾件永遠成立的事：

- `_processing_lock` 會在整個「collect → stream → dispatch → await
  → loop」流程中持有。
- 不可堆疊事件（錯誤、優先訊號）會中斷當前 batch，自己拿到獨立輪次。
- 控制器絕不直接呼叫工具；它會把工作交給 `Executor`，由後者產生
  `asyncio.Task`。
- Provider-native 工具會向 LLM 宣告，但不交給 executor 執行。
- `post_llm_call` 外掛改寫最後的回答時，畫面上的文字會跟著更新，並發出一筆可供稽核的
  活動事件。

## 所以你可以做什麼

- **在對話中途切換 LLM。** `/model` 使用者指令或 `switch_model`
  API 會原地切換 LLM provider。控制器不在乎自己正在和哪個供應商
  對話。
- **動態系統提示詞。** `update_system_prompt(...)` 追加或替換提示詞，從下一次
  請求起生效。對話進行中時，模型在最新一則訊息旁邊讀到追加的文字，提示詞本身在下一次壓縮後
  才包含它，供應商的提示詞快取因此保持有效。替換則立刻重建提示詞：舊的文字不再存在，
  快取也隨之失效（見
  [提示詞組合](../impl-notes/prompt-aggregation.md)）。
- **重生某一輪。** `regenerate_last_response()` 會告訴控制器用當前
  狀態重新執行上一個 LLM 呼叫。那一輪中在這個回答之前的內容會保留，對話與紀錄的新分支
  都有：先前的回答及其工具、中途加入的訊息，以及背景工作送達的結果。
- **從任何地方注入事件。** 因為一切都經過事件佇列，外掛、工具，
  或外部 Python 程式都可以呼叫 `agent.inject_event(...)`，控制器會
  按順序處理它。

## 不用被它限制住

沒有控制器的生物說不通：沒有迴圈就沒有 agent。但迴圈的*樣子*
可以改。plugin hook（`pre_llm_call`、`post_llm_call`、
`pre_tool_execute`、…）讓你能從外面改寫迴圈裡的每一步，不用碰
`Controller` 類別本身。見 [外掛](plugin.md)。

## 延伸閱讀

- [組合 agent](../foundations/composing-an-agent.md)：控制器在整體裡的位置。
- [串流剖析器](../impl-notes/stream-parser.md)：為什麼工具會在 LLM 停下前就開始。
- [提示詞聚合](../impl-notes/prompt-aggregation.md)：控制器實際在驅動的是哪一份提示詞。
- [Python API：agent, 控制器](../../reference/python.md)：簽名。
