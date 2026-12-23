---
title: 核心概念
summary: 生物、生態瓶、頻道、觸發器、外掛與 compose 代數的心智模型。
tags:
  - concepts
  - overview
---

# 核心概念

概念文件教的是心智模型。它不是參考：欄位名稱、函式簽名、指令都放在[參考](../reference/README.md)裡。
它也不是使用指南：一步一步的做法放在[使用指南](../guides/README.md)裡。

概念文件的目的是讓你理解**這個框架為什麼是現在這個樣子**。讀完之後，你應該能夠看著一份從來沒看過的設定檔，大致猜到它想幹嘛，而不必先回頭查所有欄位。

## 讀的順序

這些文件不必依序讀。挑一條符合你來意的路。

### 評估的人（20 分鐘）

你想知道這個框架是什麼、適不適合你。

1. [為什麼是 KohakuTerrarium](foundations/why-kohakuterrarium.md)
2. [什麼是 agent](foundations/what-is-an-agent.md)
3. [組合一個 agent](foundations/composing-an-agent.md)
4. [邊界](boundaries.md)

### 建造的人（1 小時）

你想做一隻 `kt-biome` 裡沒有的生物。

1. 上面那條路
2. [模組總覽](modules/README.md)，再視需要讀各模組的文件
3. [Agent 作為 Python 物件](python-native/agent-as-python-object.md)
4. [模式](patterns.md)
5. [組合代數](python-native/composition-algebra.md)（想用程式把 agent 串起來時）

### 使用多隻生物的人

你想讓一組生物一起工作。

1. 從建造的那條路開始。
2. [多代理總覽](multi-agent/README.md)
3. [生態瓶](multi-agent/terrarium.md)
4. [特權節點](multi-agent/privileged-node.md)
5. [動態圖](multi-agent/dynamic-graph.md)（團隊的形狀在執行中會變時）
6. [頻道](modules/channel.md)（它們所依靠的基本元件）
7. [Drive](multi-agent/drive.md)（選用的持久承諾，由引擎以事件送達）

### 嵌入或做介面的人

你想在自己的 Python 行程、服務或介面裡托管 KohakuTerrarium。

1. [生態瓶](multi-agent/terrarium.md)：執行期引擎與圖模型。
2. [Studio](studio.md)：引擎之上的管理層。
3. [Agent 作為 Python 物件](python-native/agent-as-python-object.md)：較底層的生物內部。
4. [工作階段與環境](modules/session-and-environment.md)：生物的私有狀態與圖共用的狀態。

### 跨機器部署

你想讓生物執行在和網頁介面不同的機器上（GPU 伺服器、sandbox VM、雲端節點）。

1. [生態瓶](multi-agent/terrarium.md)：Lab 包覆的引擎。
2. [Studio](studio.md)：Lab 在單機與多節點之間保持一致的管理表面。
3. [Laboratory](laboratory.md)：線路協定、session 同步、resume、identity 模型。
4. 操作手冊：[guides/laboratory.md](../guides/laboratory.md)。

### 貢獻者 / 深入閱讀

你想改框架本身。

1. 基礎裡的全部文件。
2. 每一份模組文件。
3. [實作筆記](impl-notes/README.md)裡的每一篇。
4. 接著是開發區的 [`dev/internals.md`](../dev/internals.md)。

## 結構

```
concepts/
├── foundations/         為什麼這個框架存在；什麼是 agent；如何組合一隻。
├── modules/             每個生物模組一份文件。
├── python-native/       Agent 作為 Python 值；compose 代數。
├── multi-agent/         Terrarium 引擎 + 特權節點 + 動態圖。
├── studio.md            Terrarium 之上的管理層。
├── laboratory.md        跨多台機器的網路層。
├── impl-notes/          值得教學的特定實作選擇。
├── patterns.md          模組組合後浮現的典型用法。
├── boundaries.md        抽象是預設，不是鐵律。
└── glossary.md          白話的一段式定義。
```

讀到一半被某個詞卡住時，[詞彙表](glossary.md)查得最快。

## 概念文件盡量做到的事

- **推導，而不是列清單。** 每個模組都有它存在的理由。
- **沒有哪個模組是必要的。** 每份文件最後都有「不要被它框住」。
- **對粗糙的地方誠實。** 框架還在實驗的地方，文件會說明並連到 [ROADMAP](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/ROADMAP.md)。
- **教學，而不是編目。** 目錄見[參考](../reference/README.md)。

## 另見

- [使用指南](../guides/README.md)：任務導向的做法。
- [參考](../reference/README.md)：指令、API、欄位的完整查詢。
- [開發](../dev/README.md)：給貢獻者的內部說明。
