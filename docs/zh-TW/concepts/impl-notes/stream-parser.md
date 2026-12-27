---
title: 串流剖析器
summary: 以狀態機將 LLM 輸出解析為文字、工具呼叫、sub-agent 派送與 framework commands。
tags:
  - concepts
  - impl-notes
  - parser
---

# 串流剖析器

## 這要解決的問題

LLM 的一次回答裡可以有好幾個工具呼叫，前後還有文字。框架什麼時候開始執行這些工具？

這要看 `tool_format`：

- **native**（預設）：回答寫完時，框架從 LLM 供應商那裡讀到所有呼叫，然後一起啟動。
- **bracket 和 XML**：呼叫就寫在文字裡。每個呼叫的區塊一結束就啟動，和回答剩下的部分同時進行；LLM 寫完時，有些工具已經跑完了。

不管哪種格式，同一次回答裡的工具都是平行執行，只有不能安全平行的工具（`bash`、`edit`、`write`）照順序來。還沒寫完的呼叫絕不會執行。

## 曾考慮的方案

- **回答寫完才派送。** native 呼叫就是這樣。回答中途斷掉時還沒有啟動任何工具，所以可以重新請求一次，不會有事情做了兩遍。
- **推測式派送。** 呼叫還在寫就先跑工具，後來發現不完整再取消。太容易出錯。
- **在區塊結束時，以確定性的狀態機派送。** 文字格式就是這樣。文字區塊解析完的那一刻才啟動工具，絕不拿不完整的輸入去執行。

## 我們實際怎麼做

用 native 呼叫時，文字一到就送往輸出。回答寫完後，控制器從 LLM 供應商那裡取得呼叫，每個呼叫變成一個 `ToolCallEvent` 或 `SubAgentCallEvent`。

用文字格式時，LLM 輸出的串流會逐塊送入 parser 狀態機。Parser 會追蹤三種巢狀區塊：

- **工具呼叫**：在 bracket 格式中是 `[/bash]@@command=ls\n[bash/]`；在 XML 中是 `<bash command="ls"></bash>`。
- **sub-agent 派送**：使用相同的格式家族，只是改用 agent tag。
- **Framework commands**：`info`、`jobs`、`wait`（以及在 parser 的 DEFAULT_COMMANDS 集合中的 `read_job`）。這些和工具呼叫共用相同的 bracket/XML 框架。關於格式如何設定，請參閱 [工具：formats](../modules/tool.md) 與[外掛](../modules/plugin.md)。

當一個區塊關閉時，parser 會在其輸出 generator 上發出事件。從這裡開始，兩種方式都一樣，事件這樣處理：

- `TextEvent` → 串流到輸出。
- `ToolCallEvent` → `Executor.submit_from_event(event, is_direct=True)` → `asyncio.create_task(tool.execute(...))`。立即返回。
- `SubAgentCallEvent` → 類似處理，但走 `SubAgentManager.spawn`。
- `CommandEvent` → 直接就地執行（讀取 job 輸出、載入文件等）；這些操作很快且具確定性。

回答寫完、呼叫都啟動之後，這一輪會等 `direct` 的呼叫跑完，再把所有結果隨下一次請求一起交給 LLM。

## 維持不變的條件

- **每個完整的呼叫只派送一次。** 不完整的呼叫絕不執行。
- **同一輪中的多個工具會並行執行。** 對它們的 tasks 做 `gather`，而不是依序執行。不能安全並行的工具（`bash`、`edit`、`write`）照它們在回答裡的順序執行。
- **LLM 串流不會被工具執行阻塞。** 用文字格式時，LLM 繼續寫，工具在旁邊同時跑。
- **背景工具不會讓輪次維持開啟。** 被標記為 background 的工具，會先以 job id 作為占位結果返回；控制器繼續前進；真正結果會在之後以事件形式送達。

## 程式碼中的位置

- `src/kohakuterrarium/parsing/`：parser 狀態機和工具呼叫格式。
- `src/kohakuterrarium/core/controller/controller.py`：消費 parser 事件。
- `src/kohakuterrarium/core/jobs/executor.py`：把工具執行包成 tasks。
- `src/kohakuterrarium/core/agent/tools/dispatch.py`：submit-from-event 路徑，將 parser 輸出接到 executor。

## 延伸閱讀

- [組合一個 agent](../foundations/composing-an-agent.md)：從輪次層級理解本頁所放大的流程。
- [工具](../modules/tool.md)：執行模式（direct / background / stateful）。
