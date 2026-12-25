---
title: sub-agent
summary: 由父生物為界定範圍的任務所派生的巢狀生物，擁有自己的 context 與一部分工具。
tags:
  - concepts
  - module
  - sub-agent
---

# sub-agent

## 它是什麼

**sub-agent** 是由父生物為某個界定範圍的任務所派生出的巢狀生物。它有自己的 LLM 對話、自己的工具（通常是父生物工具的子集），以及自己的（較小）context。當它完成工作後，會回傳一份濃縮結果，然後消失。

投影片版的總結是：*其實它也是一種工具*。從父控制器的角度來看，呼叫 sub-agent 和呼叫其他工具看起來完全一樣。

## 為什麼它存在

context 視窗是有限的。真實任務（例如「探索這個 repo，然後告訴我 auth 是怎麼運作的」）可能會牽涉上百次讀檔。如果把這些探索都放在父生物自己的對話裡，就會把主要工作的預算吃光。改由 sub-agent 去做，通常會消耗另一份預算，而回傳的只是一份摘要。

這份預算可以設定。sub-agent 可以有自己的多軸執行期預算（turn、工具呼叫，以及可選的 walltime），也可以不設限制，或共享父級的舊式 iteration budget。內建的查閱型 sub-agent 只會每 12 次模型呼叫與每 40 次工具呼叫被提醒收尾，也不會自動壓縮；服務型 preset 有各自的預設值。只完成一部分的報告會寫出缺了什麼。

第二個理由是：**專門化**。一個專門為審查決策而提示的 `critic` sub-agent，通常會比讓一般 agent 順手兼做 review 來得更好。sub-agent 讓你可以把專家接進通才型工作流，而不用重寫那個通才。

## 我們怎麼定義它

sub-agent = 一份生物設定 + 一個父層 registry。當它被派生時：

- 它會繼承父生物的 LLM 與工具格式；
- 它會拿到一部分工具（定義於 sub-agent 設定中的 `tools` 清單）；
- 它像生物一樣詢問模型、執行工具，直到某個回答不再呼叫工具；
- 它可以有自己的統一 `budget` 外掛選項（`turn_budget`、`tool_call_budget`，以及可選的 `walltime_budget`）；
- 它也可以繼承父級舊式 iteration budget、拿到自己的 `budget_allocation`，或完全不共享預算；
- 它的結果像工具的結果一樣送到父生物：父生物在等它時在同一輪次裡，否則作為 `tool_complete` 事件。

sub-agent 執行到完成，只回傳一次。使用者讀到的是父生物的回答；sub-agent 自己的對話可在網頁的 sub-agent 面板中查看。

sub-agent 在執行期間能接收訊息：在網頁的 sub-agent 面板中送出，sub-agent 會在下一次模型呼叫之前讀到。

## 我們怎麼實作它

`SubAgentManager`（`modules/subagent/manager.py`）會把 `SubAgent`（`modules/subagent/base.py`）派生成 `asyncio.Task`，依 job id 追蹤它們，並把完成結果作為 `TriggerEvent` 送出。

sub-agent 是父生物的一個工具，本身不能再產生 sub-agent；巢狀協作由生態瓶圖負責。父生物可以用 `stop_task` 停止它，使用者可以在介面上停止它：還在執行的工具呼叫會被停止，結果裡留有它到那時為止說過的話。

執行期預算由統一的 `budget` 外掛執行，並透過 `plugins[].options` 設定 `turn_budget`、`tool_call_budget` 以及可選的 `walltime_budget`。自動壓縮另外透過 `auto-compact` 外掛包啟用（它展開為 `compact.auto`）。舊式共享 iteration budget 在派生時解析：`budget_allocation` 優先，否則 `budget_inherit: true` 會在存在父級預算時複用同一個預算物件。

內建的任務型 sub-agent：`explore` 與 `critic`；`fork` 預設啟用，從父 agent context 的快照開始。服務型 preset：`summarize`、`memory_read`、`memory_write`。

## 因此你可以做什麼

- **查閱 / 審查。** 輕量的幫手回答範圍明確的問題，或評估交給它的東西。規劃與決定由父生物負責；大份的實作或研究交給圖裡的其他生物。
- **縱向包在橫向裡。** 一個生態瓶中的生物本身還會使用 sub-agent，混合兩種多 agent 軸向。

## 不要被它框住

sub-agent 是可選的。對大多數短任務來說，只有工具的生物就已經夠用。而且既然「sub-agent」在概念上就是「其實作剛好是一整隻 agent 的工具」，兩者的界線本來就會模糊：某個工具完全可以在 Python 裡派生一隻 agent，而從 LLM 的角度看，這和呼叫 sub-agent 沒有差別。

## 延伸閱讀

- [工具](tool.md)：「它也是一種工具」這個視角。
- [多 agent 概覽](../multi-agent/README.md)：縱向（sub-agent）與橫向（生態瓶）的差異。
- [sub-agent 指南](../../guides/sub-agents.md)：設定內建/行內 sub-agent、預算與執行期外掛。
- [內建功能參考：sub-agent](../../reference/builtins.md)：內建 sub-agent 工具包。
