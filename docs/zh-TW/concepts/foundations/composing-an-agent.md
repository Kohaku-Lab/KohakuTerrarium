---
title: 組合一個 agent
summary: 生物的六個模組，在執行時怎麼透過同一種 TriggerEvent 信封互動。
tags:
  - concepts
  - foundations
  - runtime
---

# 組合 agent

[什麼是 agent](what-is-an-agent.md) 介紹了六個模組。這一頁講它們實際上怎麼拼成一隻會動的生物。

## 只有一種信封：`TriggerEvent`

從控制器外面進來的每一樣東西，都包成一個 `TriggerEvent`：

- 使用者打字 → `TriggerEvent(type="user_input", content=...)`
- 計時器時間到 → `TriggerEvent(type="timer", ...)`
- 工具跑完 → `TriggerEvent(type="tool_complete", job_id=..., content=...)`
- sub-agent 回傳結果 → `TriggerEvent(type="tool_complete", ...)`
- 頻道訊息 → `TriggerEvent(type="channel_message", ...)`
- 注入 context → `TriggerEvent(type="context_update", ...)`
- 錯誤 → `TriggerEvent(type="error", stackable=False, ...)`

所有事情都用同一種信封。控制器不用為每一種來源各寫一條程式路徑，只要問一句：「這一輪我拿到哪些事件？」整個架構就因此簡單很多。

## 事件佇列

```
        +-----------+  +---------+  +-----------+  +----------+
        | input.get |  | trigger |  | tool done |  | sub done |
        +-----+-----+  +----+----+  +-----+-----+  +-----+----+
              \             \             /             /
               \             \           /             /
                +------------ event queue ------------+
                              |
                              v
                        +------------+
                        | Controller |
                        +------------+
```

每一個能叫醒生物的來源，都把事件放進同一個佇列。好幾個「同時」到達的事件，如果是 **stackable**（可以疊在一起）的，控制器會把它們併成同一輪的使用者訊息，所以一波事件不會直接變成一波 LLM 呼叫。

不能疊的事件（錯誤、優先訊號）會把這一批切開，各自在自己的一輪裡處理。

事件一產生就進佇列，一輪正在進行時也一樣。正在跑的這一輪，會在每次工具回合的交界處（工具回傳之後、下一次呼叫 LLM 之前）把等待中的事件取走。在那之前，client 把它列為「等待中」；它在對話裡出現的位置，就是被取走的位置，不會插進還在寫的回答中間。

## 一輪的流程，一步一步看

```
  +---- collect events from queue (batch stackable)
  |
  |   +- build turn context (job status + event content, multimodal-aware)
  |
  |   +- call LLM in streaming mode
  |
  |       during stream:
  |         - text chunks -> output
  |         - text formats: tool or sub-agent block closed -> asyncio.create_task
  |         - framework commands (info, jobs, wait) -> inline
  |
  |       at its end:
  |         - native calls (default) -> asyncio.create_task, all together
  |
  |   +- await direct-mode tools + sub-agents
  |
  |   +- feed their results back as new events
  |
  |   +- decide: loop or break
  +---- back to event queue
```

有幾件事永遠成立，值得記住：

1. **呼叫一讀得到，工具就開始。** 預設的 native 呼叫在回答寫完時一起啟動。用文字格式時，每個呼叫的區塊一結束就啟動，LLM 同時繼續寫。同一次回答裡的工具會同時跑。見[串流剖析器](../impl-notes/stream-parser.md)。
2. **同一時間只有一輪 LLM。** 每隻生物有自己的一把 lock，保證控制器不會被重複進入。觸發器隨時可以觸發，但只是把事件放進佇列。
3. **direct、background、stateful** 是三種派發方式，不是三套分開的系統。見[工具](../modules/tool.md)。

## 其他模組放在哪裡

- **輸入 (Input)** 把事件放進佇列，除此之外沒有別的。
- **觸發器 (Trigger)** 各有自己的背景 task，條件成立時把事件放進佇列。
- **工具和 sub-agent** 由 executor、sub-agent manager 執行。跑完後變成新的事件，迴圈就這樣接回來。
- **輸出 (Output)** 接收控制器產生的文字和工具活動串流，送到一個或多個目的地（stdout、TTS、Discord，或任何你設定的地方）。

## 這一頁講了什麼、沒講什麼

這一頁是整體架構的概覽。每個模組的細節在各自的頁面：

- [控制器](../modules/controller.md)：迴圈本身
- [輸入](../modules/input.md)：第一個觸發器
- [觸發器](../modules/trigger.md)：外面的世界怎麼叫醒 agent
- [輸出](../modules/output.md)：agent 怎麼對外面說話
- [工具](../modules/tool.md)：agent 的手
- [sub-agent](../modules/sub-agent.md)：context 有限、接受委派的幫手

另外有兩個跨好幾個模組的部分，適合單獨講，而不是塞在某一個模組裡：

- [頻道](../modules/channel.md)：工具、觸發器和生態瓶共用的通訊方式。
- [對話與環境](../modules/session-and-environment.md)：哪些狀態是私有的、哪些是共享的。

## 延伸閱讀

- [agent 作為 Python 物件](../python-native/agent-as-python-object.md)：把生物嵌進程式時，這張圖怎麼對應到一般的 Python。
- [串流剖析器](../impl-notes/stream-parser.md)：一次回答裡的工具什麼時候啟動。
- [提示詞聚合](../impl-notes/prompt-aggregation.md)：驅動這個迴圈的系統提示詞是怎麼組出來的。
