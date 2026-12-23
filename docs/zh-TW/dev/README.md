---
title: 開發
summary: 給貢獻者看的文件：內部結構、相依圖、前端、測試策略。
tags:
  - dev
  - overview
---

# 開發

給框架本身貢獻者 (不是使用者) 的文件。如果你只是想用 KohakuTerrarium 跑 agent，請回到[使用指南](../guides/README.md)。

## 章節

- [內部結構](internals.md)：執行期的整體組裝：事件佇列、控制器迴圈、executor、子代理管理、外掛包裝。
- [相依圖](dependency-graph.md)：模組 import 方向的不變式與強制它們的測試。
- [前端](frontend.md)：Vue 3 dashboard 的版面、狀態 store、WebSocket 連接，以及如何貢獻 UI 變更。
- [測試](testing.md)：三層級紀律（unit / integration / e2e）、audit loop、`ScriptedLLM` / `TestAgentBuilder` harness，以及多節點測試 pattern（`RealLabWorker`）。
- [Tauri 原始碼開發模式](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/packaging/desktop/DEVELOPMENT.md)：在真實桌面視窗中用本機 Python 與 Vite 驗證修改（英文）。

## 專案治理

- 貢獻流程：Code of Conduct、CONTRIBUTING 指引都在倉庫根目錄。
- 發布節奏：參見 [ROADMAP](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/ROADMAP.md) 了解已完成與正在探索的方向。

## 什麼時候讀什麼

- 剛到？從 [CONTRIBUTING.md](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/CONTRIBUTING.md) 開始，再把[內部結構](internals.md)從頭到尾瀏覽一遍。
- 要加工具、觸發器或模組？先讀 [../concepts/modules/](../concepts/modules/README.md) 裡對應的概念文件。概念文件說明為什麼，這一區說明在哪裡。
- 要改 agent 的生命週期或控制器迴圈？讀[內部結構](internals.md)與實作筆記，尤其是[非阻塞壓縮](../concepts/impl-notes/non-blocking-compaction.md)與[串流解析](../concepts/impl-notes/stream-parser.md)。
- 要動持久化？先讀[工作階段持久化](../concepts/impl-notes/session-persistence.md)，再看程式碼。

## 程式碼旁邊的文件

`src/kohakuterrarium/` 下每個子套件都有自己的 `README.md`，說明裡面的檔案。那是「這裡實際放了什麼」最準確的描述，請和這一區一起使用。
