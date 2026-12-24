---
title: 實作筆記
summary: 某些部分是怎麼寫出來的，給想改 KT 或想知道細節的人。
tags:
  - concepts
  - impl-notes
  - internals
---

# 實作筆記

只是使用 KT 的話，不需要看這些。它們說明**某些部分是怎麼寫出來的**，以及為什麼這樣寫。

- [提示詞聚合](prompt-aggregation.md)：系統提示詞由哪些部分組成，什麼時候放進去。
- [串流剖析器](stream-parser.md)：模型還在寫的時候，怎麼認出文字、工具呼叫和指令。
- [非阻塞壓縮](non-blocking-compaction.md)：生物繼續工作，同時在背景寫摘要，在兩輪之間換過去。
- [工作階段持久化](session-persistence.md)：`.kohakutr` 檔案裡有什麼，恢復時怎麼重建對話。
- [圖與工作階段](graph-and-sessions.md)：團隊合併和分開時，工作階段怎麼跟著合併和分開。
- [有期限的關閉](bounded-shutdown.md)：停止生物時最多等多久，時間到了還在執行的怎麼回報。
