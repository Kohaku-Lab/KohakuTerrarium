---
title: 輸出
summary: 生物怎麼對外說話：把文字、活動和結構化事件分送到各個輸出的 router。
tags:
  - concepts
  - module
  - output
---

# 輸出

## 它是什麼

**輸出 (output)** 模組是生物回應外界的方式。控制器送出的所有東西它都接：
LLM 的文字片段、工具開始和完成、活動通知、token 用量，
然後把每一種送到該去的地方（sink）。

sink 可以不只一個：一隻生物可以同時印到 stdout、串流給 TTS、推到 Discord、
寫進檔案。

## 為什麼需要它

「把 LLM 的回答印到 stdout」只是最簡單的情況。實際部署時還要回答這些問題：

- 有三個在聽的對象時，串流中的文字要送給誰？
- 工具活動跟文字走同一條，還是另一條？
- 給使用者看的文字和寫進 log 的文字，要不要走同一個出口？
- 生物跑在網頁介面裡時，到底是誰在接這些事件？

框架不想替每種介面寫特例，所以提供一個統一的 router，每個出口都是一個有名字的輸出。

## 它做什麼

`OutputModule` 是一個非同步的接收端，有
`write(text)`、`write_stream(chunk)`、`flush()`、
`on_activity(type, detail)`（工具開始與結束）、`on_resume(events)`、`start()`、`stop()` 等方法。`OutputRouter`
持有一組這類模組（一個預設輸出，以及任意數量的 `named_outputs`），
並把事件分送給它們。

控制器的文字串流送到預設輸出。想在途中改寫文字（改寫、安全過濾、摘要），
就把自訂模組設成預設輸出。

## 怎麼實作的

內建輸出：

- **`stdout`**：一般終端機輸出，可設定 prefix / suffix / stream-suffix。
- **`stdout_prefixed`**：為每一行加上前綴的 stdout，適合標記側邊輸出。
- **`console_tts`**：僅限終端機的 TTS shim，會逐字列印文字，適合 demo 與測試。
- **`dummy_tts`**：靜默的 TTS 形態輸出，適合測試與生命週期布線。
- **`tui`**：當生物在 TUI 下執行時，使用 Textual 顯示。
- **（隱含）web streaming output**：當生物跑在 HTTP/WebSocket server
  裡時使用。

`TTSModule` 仍然存在，可作為更完整 custom/package TTS 後端的基底；但沒有純內建的 `tts` registry key。

`OutputRouter`（`modules/output/router/router.py`）也提供一條 activity stream，
供 TUI 與 HTTP client 顯示工具開始 / 完成事件，而不必把它們混進文字通道。

## 所以你可以做什麼

- **按用途分流。** 給使用者看的回答送 stdout，除錯筆記送到寫檔的
  `logs` 輸出，最後的成品送到 Discord webhook。
- **後處理文字。** 把自訂模組設為預設輸出，
  在控制器文字抵達使用者之前先清理、翻譯或加上浮水印。
- **不用管怎麼傳輸。** 同一隻生物可以跑在 CLI、網頁或桌面，
  因為傳輸的事由輸出這一層處理。

## 不用被它限制住

沒有輸出的生物也很合理：有些只做副作用（寫檔、寄信）。
反過來，輸出也可以很複雜：輸出模組甚至可以跑一隻小 agent，
決定每一段文字該怎麼排版。聽起來很誇張，通常也真的沒必要，但做得到。

## 延伸閱讀

- [控制器](controller.md)：實際把資料交給 router 的地方。
- [內建功能參考：輸出](../../reference/builtins.md)：內建列表。
- [自訂模組](../../guides/custom-modules.md)：如何撰寫你自己的模組。
