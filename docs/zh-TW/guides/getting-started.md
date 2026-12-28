---
title: 快速開始
summary: 安裝 KohakuTerrarium、接上模型，交給生物第一件事。
tags:
  - guides
  - install
  - getting-started
---

# 快速開始

三步：安裝、接上模型、說出你要它做什麼。

## 1. 安裝

**有視窗的應用程式。** 到[下載頁](https://terrarium.kohaku-lab.org/download)拿：Windows、Apple 晶片的 macOS、Linux。

**終端機，加上瀏覽器裡的網頁。** 一行指令，只裝給你自己：

```bash
# Linux / macOS
curl -fsSL https://terrarium.kohaku-lab.org/install.sh | sh
```

```powershell
# Windows PowerShell
irm https://terrarium.kohaku-lab.org/install.ps1 | iex
```

apt、dnf、Homebrew、winget、pip、Docker、Android：見[安裝和設定的各種方法](setting-up.md)。

## 2. 接上模型

應用程式第一次打開時會問你，一行指令安裝完則會打開 `kt setup`。兩邊都會列出你電腦上已經有的，以及你可以用的：

- **你已經有的訂閱**：ChatGPT、Claude Code、Google Antigravity、Grok。
- **金鑰**：貼上去，KT 認得出是哪一家的。
- **自己電腦上的模型**：Ollama、LM Studio、vLLM、llama.cpp 等。
- **什麼都還沒有**：示範有五堂短課，回答是事先寫好的。

接著選生物執行指令、改檔案之前要不要先問你。

<img class="when-light" src="../pictures/start-found-light.webp#gh-light-mode-only" alt="第一次啟動：KT 在電腦上找到的東西，從裡面選一個模型" width="400">
<img class="when-dark" src="../pictures/start-found-dark.webp#gh-dark-mode-only" alt="第一次啟動：KT 在電腦上找到的東西，從裡面選一個模型" width="400">

每一種的細節：[模型與金鑰](models-and-keys.md)。

## 3. 說出你要它做什麼

**在網頁或應用程式裡：** 按左上角的**新對話**。選它要工作的資料夾和一隻生物，例如 **general**，然後打：

> 看看這個資料夾，告訴我裡面有什麼，哪些已經過時了。

<img class="when-light" src="../pictures/chat-window-light.webp#gh-light-mode-only" alt="一段對話：左邊是清單，中間是聊天" width="800">
<img class="when-dark" src="../pictures/chat-window-dark.webp#gh-dark-mode-only" alt="一段對話：左邊是清單，中間是聊天" width="800">

**在終端機裡：** 進到那個資料夾，打 `kt`。它會用你設定時選的生物打開[終端機介面](ktui.md)。`F1` 列出按鍵，按兩次 `Esc` 停下這一輪，`/exit` 離開。

你會看到：

- **它做的每件事各占一行**，例如讀了哪個檔案、跑了什麼指令。點一下展開。
- **改東西前它會先問你**，如果你選了要問。按**允許一次**就讓它做。
- **它改過的檔案**列在回答下面，可以按**復原這一輪**。
- **它工作時你可以繼續打字。** 它在下一步就讀到。

對話會存下來，在**歷史**裡找得到，`kt resume` 也會列出來。

就算你只裝了終端機版，`kt serve start` 也能啟動 KT 給瀏覽器用，它會印出網址。

## 接下來看哪裡

| 你想要 | 看這個 |
|---|---|
| 認識網頁上的東西 | [認識介面](interface.md)、[聊天](conversation.md) |
| 讓幾隻生物一起做事 | [生態瓶](terrariums.md)、[關係圖](graph.md) |
| 做一隻自己的生物 | [Studio：養一隻生物](raising-creatures.md) |
| 你不在時有人幫你顧著 | [Gems](gems.md) |
| 用手機用它 | [在外面使用](use-from-outside.md) |
| 從腳本交一件事給它 | [在腳本裡使用 KT](scripts.md) |
| 看看所有功能 | [KT 裡有什麼](../whats-in-kt.md) |
| 打不開 | [出問題的時候](setting-up.md#when-something-does-not-work) |
