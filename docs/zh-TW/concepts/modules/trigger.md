---
title: 觸發器
summary: 任何在沒有明確使用者輸入時喚醒控制器的東西：計時器、context 更新、頻道，以及自訂 watcher。
tags:
  - concepts
  - module
  - trigger
---

# 觸發器

## 它是什麼

**觸發器 (trigger)** 是任何在沒有明確使用者輸入時喚醒控制器的東西。計時器、context 更新 watcher、頻道監聽器，以及自訂監看條件，全部都屬於觸發器。每個觸發器都會作為背景作業執行，並在觸發條件成立時把 `TriggerEvent` 推進事件佇列。

## 為什麼它存在

純粹由輸入驅動的 agent，只有在使用者出現時才能工作。但真實的 agent 需要：

- 在沒人盯著時執行 `/loop` 風格的週期性計畫；
- 回應另一隻生物送來的頻道訊息；
- 在共享 context 變化後醒來；
- 由 agent 自己在執行時安裝未來的排程喚醒；
- 輪詢某個資源，並在條件翻轉時觸發。

你可以把這些各自用臨時程式碼硬接上去。這個框架的看法是：它們其實全都是同一種東西（事件來源），所以值得共享同一個抽象。

## 我們怎麼定義它

一個觸發器會實作：

- 非同步方法 `wait_for_trigger()`：等到有事時回傳下一個 `TriggerEvent`，沒有事要說時回傳 `None`；
- `to_resume_dict()` / `from_resume_dict()`：讓觸發器能存進對話，恢復時再建回來。

trigger manager 用 `trigger_id` 認每個觸發器（設定裡有 `name` 就用它），所以可以列出或取消它。

trigger manager 會為每個已註冊觸發器啟動一個背景作業。每個作業一次又一次呼叫 `wait_for_trigger()`，拿到事件就立刻放進佇列，一輪進行中也一樣。設了 `waits_for_turn = True` 的觸發器類別（`timer`、`scheduler`、`context`）會等回應上一次觸發的輪次結束後，才開始下一次等待，所以緩慢的輪次不會積壓觸發。

## 我們怎麼實作它

內建觸發器類型：

- **`timer`**：每 N 秒觸發一次。
- **`schedule`**：按鐘點觸發：每天、每小時，或每 N 分鐘；可以每天都觸發，也可以只在每週或每月的某幾天。
- **`context`**：在 debounced 的 context 更新後觸發。
- **`channel`**：監聽具名頻道；收到訊息時觸發。
- **`custom` / `package`**：從模組載入你自己的觸發器類別。

`schedule` 背後的類別 `SchedulerTrigger` 同時也是 setup tool `add_schedule`，讓生物自己訂時間。

接收端常見的 `TriggerEvent` 類型有：`user_input`（來自輸入模組）、`timer`、`channel_message`（來自 channel trigger）、`tool_complete`（工具和 sub-agent 的結果）、`creature_output`（另一隻生物透過 `output_wiring` 在一輪結束時送出的輸出；這是框架自動發出的，不是由模組觸發），以及 `error`。

`TriggerManager`（`core/trigger_manager.py`）擁有這些執行中的作業，會把完成結果接回 agent 的事件 callback，並把觸發器狀態持久化到對話儲存中，讓 `kt resume` 可以重新建立它們。

設定期的觸發器宣告在 `config.triggers[]`。執行期觸發器也可以由 agent 自己安裝：每個通用觸發器類別（`universal = True` + `setup_*` metadata）都會被包成它自己的工具（`add_timer`、`watch_channel`、`add_schedule`），生物可在 `tools: [{ name: add_timer, type: trigger }]` 下列出它，也能透過 `agent.add_trigger(...)` 以程式方式安裝。

## 因此你可以做什麼

- **週期性 agent。** 每小時觸發一次的 `timer`，可以讓某隻生物定期重新整理它對檔案系統或某組指標的觀察。
- **跨生物接線。** `channel` 觸發器是讓以頻道為基礎的生態瓶通訊成立的機制。對於確定性的 pipeline 邊，框架也會在生物宣告 `output_wiring` 時，於輪次結束發出 `creature_output` 事件，見 [生態瓶](../multi-agent/terrarium.md)。
- **由 context 驅動的摘要。** `context` 觸發器可以對快速更新做 debounce，等共享狀態穩定後再派遣 `summarize` sub-agent。
- **執行期排程。** `add_schedule` setup tool 讓 agent 能在執行時安裝時鐘對齊的重複喚醒，而不必把它硬編碼進 `triggers:`。
- **自適應監看器。** 在自訂觸發器的 `wait_for_trigger()` 裡跑一隻小 agent，就能靠判斷而不是固定規則決定*何時*喚醒外層的生物。參見 [patterns](../patterns.md)。

## 不要被它框住

一隻生物可以沒有任何觸發器。也可以只有觸發器（沒有輸入）。框架不替這些設定排高低，只是全部都支援。而且因為觸發器本身就是一個 Python 物件，你完全可以把一隻 agent 塞進去，做出一個會*思考*是否該觸發，而不是照手寫規則執行的 watcher。這種模式讓「具 agent 特性的環境式行為」變得很便宜。

## 延伸閱讀

- [輸入](input.md)：使用者內容這個特殊案例的觸發器。
- [頻道](channel.md)：支撐多 agent 通訊的那種觸發器。
- [reference/builtins.md：觸發器](../../reference/builtins.md)：完整清單。
- [patterns.md：adaptive watcher](../patterns.md)：agent-inside-trigger。
