---
title: sub-agent
summary: 父生物為一件範圍明確的任務開出的巢狀生物，有自己的 context 和一部分工具。
tags:
  - concepts
  - module
  - sub-agent
---

# sub-agent

## 它是什麼

**sub-agent** 是父生物為了一件範圍明確的任務開出來的巢狀生物。它有自己的 LLM 對話、自己的工具（通常是父生物工具裡的一部分），和自己（比較小）的 context。做完後回傳一份濃縮的結果，然後結束。

一句話講完：*它其實也是一種工具*。從父控制器看來，呼叫 sub-agent 和呼叫別的工具完全一樣。

## 為什麼需要它

context 視窗是有限的。實際的任務（例如「翻一下這個 repo，告訴我登入是怎麼做的」）可能要讀上百個檔案。如果全放在父生物自己的對話裡，主要工作的額度就被吃光了。交給 sub-agent 去做，花的是另一份額度，回來的只是摘要。

這份額度可以設定。sub-agent 可以有自己的多軸執行期預算（turn、工具呼叫，以及可選的 walltime），也可以不設限制，或共享父級的舊式 iteration budget。內建的查閱型 sub-agent 只會每 12 次模型呼叫與每 40 次工具呼叫被提醒收尾，也不會自動壓縮；服務型 preset 有各自的預設值。只完成一部分的報告會寫出缺了什麼。

第二個理由是**專長**。一個提示詞專門用來審查決定的 `critic` sub-agent，通常比讓一般 agent 順手兼做審查好得多。有了 sub-agent，可以在通才的工作流程裡接上專家，不用改寫通才。

## 它做什麼

sub-agent = 一份生物設定 + 一個父層 registry。當它被派生時：

- 它會繼承父生物的 LLM 與工具格式；
- 它會拿到一部分工具（定義於 sub-agent 設定中的 `tools` 清單）；
- 它像生物一樣詢問模型、執行工具，直到某個回答不再呼叫工具；
- 它可以有自己的統一 `budget` 外掛選項（`turn_budget`、`tool_call_budget`，以及可選的 `walltime_budget`）；
- 它也可以繼承父級舊式 iteration budget、拿到自己的 `budget_allocation`，或完全不共享預算；
- 它的結果像工具的結果一樣送到父生物：父生物在等它時在同一輪次裡，否則作為 `tool_complete` 事件。

sub-agent 執行到完成，只回傳一次。使用者讀到的是父生物的回答；sub-agent 自己的對話可在網頁的 sub-agent 面板中查看。

sub-agent 在執行期間能接收訊息：在網頁的 sub-agent 面板中送出，sub-agent 會在下一次模型呼叫之前讀到。

## 怎麼實作的

`SubAgentManager`（`modules/subagent/manager.py`）會把 `SubAgent`（`modules/subagent/base.py`）派生成 `asyncio.Task`，依 job id 追蹤它們，並把完成結果作為 `TriggerEvent` 送出。

sub-agent 是父生物的一個工具，本身不能再產生 sub-agent；巢狀協作由生態瓶圖負責。父生物可以用 `stop_task` 停止它，使用者可以在介面上停止它：還在執行的工具呼叫會被停止，結果裡留有它到那時為止說過的話。

執行期預算由統一的 `budget` 外掛執行，並透過 `plugins[].options` 設定 `turn_budget`、`tool_call_budget` 以及可選的 `walltime_budget`。自動壓縮另外透過 `auto-compact` 外掛包啟用（它展開為 `compact.auto`）。舊式共享 iteration budget 在派生時解析：`budget_allocation` 優先，否則 `budget_inherit: true` 會在存在父級預算時複用同一個預算物件。

內建的任務型 sub-agent：`explore` 與 `critic`；`fork` 預設啟用，從父 agent context 的快照開始。服務型 preset：`summarize`、`memory_read`、`memory_write`。kt-biome 的生物提供那兩個任務型幫手。舊設定裡寫了現在沒有的內建名稱時，會出警告並略過，不會讓生物啟動不了。

## 所以你可以做什麼

- **查閱 / 審查。** 輕量的幫手回答範圍明確的問題，或評估交給它的東西。規劃與決定由父生物負責；大份的實作或研究交給圖裡的其他生物。
- **直的包在橫的裡。** 生態瓶裡的生物自己也用 sub-agent，兩種多 agent 的方向一起用。

## 不用被它限制住

sub-agent 可有可無。大部分短任務，只有工具的生物就夠了。而且 sub-agent 概念上就是「實作剛好是一整隻 agent 的工具」，兩者的界線本來就模糊：某個工具完全可以在 Python 裡開一隻 agent，從 LLM 看來和呼叫 sub-agent 沒有差別。

## 延伸閱讀

- [工具](tool.md)：「它也是一種工具」這個視角。
- [多 agent 概覽](../multi-agent/README.md)：縱向（sub-agent）與橫向（生態瓶）的差異。
- [sub-agent 指南](../../guides/sub-agents.md)：設定內建/行內 sub-agent、預算與執行期外掛。
- [內建功能參考：sub-agent](../../reference/builtins.md)：內建 sub-agent 工具包。
