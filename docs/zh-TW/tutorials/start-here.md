---
title: 從這裡開始
summary: 直接使用、自己組一隻，或放進你的程式：選你今天要做的事，看第一步做什麼。
tags:
  - tutorials
  - getting-started
  - overview
---

# 從這裡開始

KohakuTerrarium 讓 AI 模型在你的電腦上做事：讀檔案、改檔案、查資料，有事發生時也能自己開始。做事的那一個叫**生物**。別人做好的、你自己組的、你的程式裡跑的，都是生物。

你今天想做什麼？選一個就好，另外兩個不用先看。

| 我想… | 第一步 | 做到這裡就可以停 |
| --- | --- | --- |
| [直接使用](#直接使用) | 安裝，連接模型，說第一句話 | 你能打開昨天的對話繼續做 |
| [自己組一隻](#自己組一隻) | 寫一個只有名字和說明的檔案 | 遇到新需求，你知道要改哪一段 |
| [放進我的程式](#放進我的程式) | 在 Python 裡跑一次，拿到結果 | 你的程式能處理成功和失敗，並且正常停止 |

## 直接使用

不需要會寫程式。

1. 照[快速開始](../guides/getting-started.md)的第 1、2 步安裝，並連接一個模型。模型就是回答你的 AI：可以用你的 ChatGPT 或 Claude 等帳號，也可以用自己電腦上的。設定時會問你，生物改東西前要不要先問。
2. 設定完，對話就會打開。請它做一件真的事，例如整理一個資料夾裡的檔案。
3. 關掉，再把同一段對話打開。[工作階段與恢復](../guides/sessions.md)有各種打開的方法。

還沒有任何模型的帳號？設定時選清單最後的「示範」，在練習資料夾裡看五堂短課。那裡的回答是事先寫好的，可以認識畫面，但做不了你自己的事。

之後想到什麼再看：

- 想改「先問我」的設定：[改東西前先詢問](../guides/asking-before-changes.md)。
- 想知道花了多少錢：[費用](../guides/cost.md)。
- 想要一隻一直都在、會自己醒來照看事情的：[Gems](../guides/gems.md)。

## 自己組一隻

前兩頁只寫設定檔（YAML），第三頁要看得懂一點 Python。先照[快速開始](../guides/getting-started.md)的第 1、2 步安裝並連接模型，然後照順序做：

1. [從零組一隻生物](creature-from-scratch.md)：每次加一樣，看它多了什麼。
2. [行為該放在哪裡](thinking-in-modules.md)：哪些事由模型決定，哪些事每次都要發生。
3. [第一個 Trigger](first-trigger.md)：沒有人打字，也能讓它開始工作。

每一頁最後都有一題換了情況的練習，附參考答案。答得出來就往下走，答不出來就再看一次那一頁。

不想從零開始，只想拿一隻現成的來改？看[第一隻生物](first-creature.md)。它從官方套件 `kt-biome` 的生物改起，不用先做上面三頁。

一隻生物就能做完很多事。等你需要幾隻各自工作、互相說話的生物，再看[第一個生態瓶](first-terrarium.md)。

## 放進我的程式

需要會寫 Python（3.12 以上），看得懂 `async` 和 `await`。不需要先學網頁介面。

1. 裝進你的程式用的 Python 環境：`pip install kohakuterrarium`。用一行指令裝的那一份，你的程式 `import` 不到。
2. 連接一個模型：`kt setup`，在終端機裡回答幾個問題。
3. 安裝範例用的生物：`kt install @kt-biome`。
4. 從[第一次 Python 嵌入](first-python-embedding.md)的「步驟 2」開始，步驟 1 只給要改 KohakuTerrarium 原始碼的人。

之後想到什麼再看：

- 想把幾隻生物接成一段流程：[組合](../guides/composition.md)。
- 想讓它用你自己寫的 Python 函式：[第一次 Python 嵌入](first-python-embedding.md)的「步驟 4」。
- 想知道生物的設定檔怎麼寫：上面的「自己組一隻」。

## 我只是來查東西

- 要完成某件事：[使用指南](../guides/README.md)。
- 要查某個指令或欄位：[參考](../reference/README.md)。
- 想知道為什麼這樣設計：[核心概念](../concepts/README.md)。
- 想先看它適不適合：[邊界](../concepts/boundaries.md)。
- 要改 KohakuTerrarium 本身：[開發](../dev/README.md)。
