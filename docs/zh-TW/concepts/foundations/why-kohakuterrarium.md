---
title: 為什麼是 KohakuTerrarium
summary: 每個 agent 產品都在重寫同一層底層程式，所以我們做了一個框架。
tags:
  - concepts
  - foundations
  - philosophy
---

# 為什麼有 KohakuTerrarium

## 你大概也注意到了

過去兩年冒出了很多 agent 產品：Claude Code、Codex、OpenClaw、Gemini CLI、Hermes agent、OpenCode，還有一大堆。它們是真的彼此不同：工具介面不同、控制器迴圈不同、記憶的做法不同、多 agent 的設計也不同。

但它們也都從零開始，把同一層底層的東西重寫了一次：

- 一個從 LLM 讀串流、解析工具呼叫的控制器
- 一套工具註冊和派發
- 處理 `/loop`、背景工作、idle check 的觸發器系統
- 為了隔開 context 而做的 sub-agent 機制
- 一個或多個互動介面的輸入和輸出接線
- 對話、持久化和恢復
- 某種多 agent 的連接方式

每個團隊只要想試一種新形狀的 agent，最後都得把這些再蓋一遍。大量的程式碼花在重寫上，只是為了走到真正有意思的地方：*那個新的設計本身*。

## 常見的解法，以及它為什麼行不通

最常見的想法是：「做一個夠通用的 agent，讓它應付所有情況。」這條路走到後面是一道懸崖：想涵蓋的形狀越多，要加的特例就越多；特例越多，這個通用 agent 就越脆弱。一年後有人又有新點子，發現它裝不下，大家只好重新開始。

把「通用」寄託在某一個產品上，是最佳化錯了地方。

## 真正該做的事

讓**打造一隻目的明確的 agent 變得便宜**。

如果每一種新形狀的 agent 只需要一份設定檔、幾個自訂模組，加上一套清楚的理解方式，大家就不用一直重造輪子。那層底層的東西（每個 agent 都需要、而且幾乎都一樣的部分）可以集中放在一個地方。你只需要寫真正新的部分。

那層底層就是 KohakuTerrarium：一個**做 agent 用的框架**。

## 「底層」指的是什麼

列一份具體清單，讓你心裡有個底：

- 一套統一的事件模型。使用者輸入、計時器、工具完成、頻道訊息，全都用同一種信封。
- 六個模組組成的生物。見[什麼是 agent](what-is-an-agent.md)。
- 一套對話系統，同時負責執行中的保存，以及可以搜尋的知識庫。
- 一個多 agent 的執行引擎（terrarium）：它容納生物、管理頻道圖和圖的變化，自己不跑任何 LLM。
- 一個管理層（studio）：處理生物目錄、身分、對話的生命週期、保存和編輯器，讓每一個網頁、命令列和 API 共用同一份實作。
- 用 Python 組合：每個模組都是 Python class，每個 agent 都是一個 async 的 Python 值。
- 現成可用的介面（CLI、TUI、HTTP、WebSocket、桌面應用程式、常駐服務），傳輸的程式不用你自己寫。

當你想試一種新的 agent 設計時，這些都是你不會想重蓋的部分。

## 你跑的是什麼

你跑的是生物。現成的在 [`kt-biome`](https://github.com/Kohaku-Lab/kt-biome) 套件裡；你自己的，是一個放著設定檔和提示詞的資料夾。下一步做什麼由生物自己決定；要固定順序的地方，就接起來，或寫成 [Python 流程](../../guides/composition.md)。

## 一句話說它是什麼

> KohakuTerrarium 是一部用來打造 agent 的機器，讓你每次想做新的 agent 時，不必重新發明這部機器。

## 延伸閱讀

- [什麼是 agent](what-is-an-agent.md)：這個框架是圍著哪個定義設計的。
- [適用範圍](../boundaries.md)：什麼情況適合用 KT，什麼情況不適合。
- [kt-biome](https://github.com/Kohaku-Lab/kt-biome)：示範用的生物和外掛套件。
