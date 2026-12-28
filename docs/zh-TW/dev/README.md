---
title: 開發
summary: 給一起開發 KT 的人：內部結構、模組之間的相依、前端和測試。
tags:
  - dev
  - overview
---

# 開發

給所有改 KohakuTerrarium 本身的人：它怎麼蓋的、怎麼測、怎麼維持整齊。只是想使用的話，看[使用指南](../guides/README.md)。

<a id="章節"></a>

## 有哪些文件

- [內部結構](internals.md)：執行時各部分怎麼接在一起：事件佇列、控制器、工具、sub-agent 和外掛。
- [相依圖](dependency-graph.md)：哪個模組可以匯入哪個，以及檢查它的測試。
- [前端](frontend.md)：Vue 3 網頁介面怎麼分、狀態放在哪裡、怎麼連 WebSocket。
- [什麼在等使用者](what-waits.md)：頁面、ktui 和外面每一個「有問題沒回答」的標記背後的同一份狀態。
- [在別處工作的生物](hypha.md)：工具怎麼在另一個地方執行，以及新增工具時要看什麼。
- [各語言的用詞](languages.md)：每種語言用哪些詞、文字放在哪裡。
- [測試](testing.md)：三種測試（unit、integration、e2e）各測什麼、改完怎麼自己檢查一遍、`ScriptedLLM` 和 `TestAgentBuilder` 怎麼用，以及多節點的測試寫法（`RealLabWorker`）。
- [Tauri 原始碼開發模式](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/packaging/desktop/DEVELOPMENT.md)（英文）：在真正的桌面視窗裡試你的修改。

<a id="專案治理"></a>

## 參與專案

- 怎麼裝開發環境、分支怎麼取、PR 怎麼送，看 [CONTRIBUTING.md](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/CONTRIBUTING.md)。
- 改程式之前先看 [CLAUDE.md](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/CLAUDE.md)：裡面是架構規則（生物和生態瓶、控制器把工作交出去、模型還在寫時工具就開始跑）和寫法慣例（新式型別註記、函式裡不 import、用 logging 不用 `print`）。
- 行為準則在 repository 的根目錄。
- 做完了什麼、接下來做什麼，見 [ROADMAP](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/ROADMAP.md)。

<a id="什麼時候讀什麼"></a>

## 先看哪個

- 第一次來：先看 [CONTRIBUTING.md](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/CONTRIBUTING.md)，再把[內部結構](internals.md)看過一遍。
- 要加工具、觸發器或別的模組：先看[模組的概念](../concepts/modules/README.md)，知道為什麼這樣設計，再看這裡說程式碼在哪裡。
- 要改 agent 怎麼啟動、執行和停止：看[內部結構](internals.md)，以及[非阻塞壓縮](../concepts/impl-notes/non-blocking-compaction.md)和[串流剖析器](../concepts/impl-notes/stream-parser.md)。
- 要改存檔：先看[對話持久化](../concepts/impl-notes/session-persistence.md)。

## 程式碼旁邊的文件

`src/kohakuterrarium/` 下的每個資料夾都有 `README.md`，說明裡面的檔案，那是最準確的。
