---
title: 輸入
summary: 把使用者訊息放進事件佇列的一種特殊觸發器。
tags:
  - concepts
  - module
  - input
---

# 輸入

## 它是什麼

**輸入 (input)** 模組是外面的人把工作交給生物的方式。在前面的推導裡，
它排在控制器前面，負責送進第一個事件。實際上它只是一種特定的觸發器，
按慣例標成「使用者輸入」的那一種。

## 為什麼需要它

如果一隻生物只會回應外界的觸發器（計時器、頻道、webhook），
你就沒辦法跟它聊天。大多數 agent 至少有時候要和人一起工作，
而那個人需要一個打字的地方。

## 它做什麼

`InputModule` 實作一個非同步方法 `get_input()`，它會一直等到有
`TriggerEvent` 可以給。它回傳的東西和計時器、頻道訊息一樣，
放進事件佇列。

所以文件一直說「輸入也是觸發器」，結構上確實如此。
兩者主要差在生命週期（輸入通常在前景，觸發器通常在背景）
和用途（輸入帶的是使用者的話）。

## 怎麼實作的

內建輸入模組：

- **`cli`**：從標準輸入一行一行讀取；以 `/` 開頭的是 slash command。
- **`cli_nonblocking`**：和 `cli` 表面相近，但會在每次按鍵之間把控制權還給
  event loop，讓觸發器在輸入過程中也能觸發。
- **`tui`**：當生物在 Textual 下執行時，TUI composer 就是輸入來源。
- **`none`**：永遠不產生事件的 stub；給純觸發器驅動的生物使用。

語音（ASR）的實作不在核心套件裡。請參考 `examples/agent-apps/conversational/custom/` 底下 opt-in 的 ASR 與 Whisper 輸入模組，並透過 `type: custom` 載入。

自訂輸入可透過生物設定中的 `type: custom` 或 `type: package`
註冊。它們必須實作 `InputModule`，並由 `bootstrap/io.py` 載入。

## 所以你可以做什麼

- **純觸發器生物。** `input: { type: none }` 加上一個或多個
  觸發器：cron 生物、channel watcher、webhook receiver。
- **多種介面聊天。** 用 HTTP 的部署不需要 CLI 輸入：
  `Creature`、`Studio` 這一層可以用 `inject_input()` 直接把使用者的話送進去。
- **感測器式輸入。** 接上檔案系統監看器、Discord listener，或 MQTT
  consumer。生物本身不會知道差別。
- **在輸入這一層做規則。** 輸入模組可以在內容到控制器之前先處理：
  翻譯、審查內容、去掉機密資訊。

## 不用被它限制住

輸入可有可無。沒有人坐在終端機前的 Discord bot，可以完全不要輸入，
改用 HTTP WebSocket 觸發器叫醒自己。反過來，一隻生物也可以同時有好幾個輸入：使用者能在 CLI 打字，同時 webhook 在推
事件，timer 也能一起觸發。

## 延伸閱讀

- [觸發器](trigger.md)：一般情況；輸入只是它的特定形狀。
- [內建功能參考：輸入](../../reference/builtins.md)：內建輸入模組完整列表。
- [自訂模組](../../guides/custom-modules.md)：如何寫你自己的輸入。
