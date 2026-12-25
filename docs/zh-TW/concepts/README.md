---
title: 核心概念
summary: 生物、生態瓶、頻道、觸發器和外掛是什麼，為什麼這樣設計。
tags:
  - concepts
  - overview
---

# 核心概念

這裡說明 KT 的各個部分是什麼、為什麼**是這個樣子**。要查欄位和指令，看[參考](../reference/README.md)；要照著步驟做，看[使用指南](../guides/README.md)。

讀完之後，你看到一份沒見過的設定檔，也能大致猜到它要做什麼。

<a id="讀的順序"></a>

## 先看哪些

不用從頭讀到尾，選一條適合你的。

<a id="評估的人20-分鐘"></a>

### 想知道這是什麼（20 分鐘）

KT 是什麼，適不適合你。

1. [為什麼是 KohakuTerrarium](foundations/why-kohakuterrarium.md)
2. [什麼是 agent](foundations/what-is-an-agent.md)
3. [組合 agent](foundations/composing-an-agent.md)
4. [適用範圍](boundaries.md)

<a id="建造的人1-小時"></a>

### 想自己做一隻生物（1 小時）

`kt-biome` 裡沒有你要的。

1. 上面那幾篇
2. [模組](modules/README.md)，用到哪個再看哪個
3. [agent 作為 Python 物件](python-native/agent-as-python-object.md)
4. [用法模式](patterns.md)
5. [組合代數](python-native/composition-algebra.md)（想用程式把 agent 串起來時）

<a id="使用多隻生物的人"></a>

### 想讓好幾隻生物一起工作

讓一組生物合作。

1. 先看上面「想自己做一隻生物」的幾篇。
2. [多 agent 系統](multi-agent/README.md)
3. [生態瓶](multi-agent/terrarium.md)
4. [特權節點](multi-agent/privileged-node.md)
5. [動態圖](multi-agent/dynamic-graph.md)（執行中會增加或減少成員時）
6. [頻道](modules/channel.md)（它們怎麼互相說話）
7. [Drive](multi-agent/drive.md)（要做好幾輪的事）

<a id="嵌入或做介面的人"></a>

### 想放進自己的程式或介面

在自己的 Python 程式、服務或介面裡執行 KT。

1. [生態瓶](multi-agent/terrarium.md)：執行生物的引擎。
2. [Studio](studio.md)：引擎上面的管理層。
3. [agent 作為 Python 物件](python-native/agent-as-python-object.md)：一隻生物在程式裡是什麼。
4. [對話與環境](modules/session-and-environment.md)：哪些是自己的，哪些是大家共用的。

<a id="跨機器部署"></a>

### 想用好幾台電腦

網頁在一台，生物在另一台（GPU 伺服器、虛擬機、雲端）。

1. [生態瓶](multi-agent/terrarium.md)：每台電腦上執行生物的引擎。
2. [Studio](studio.md)：一台或好幾台，管理方式都一樣。
3. [多台電腦怎麼連在一起](laboratory.md)：電腦之間怎麼連線、怎麼同步和恢復對話。
4. 怎麼設定：[使用多台電腦](../guides/laboratory.md)。

<a id="貢獻者--深入閱讀"></a>

### 想改 KT 本身

或想知道得更深。

1. 「基礎」裡的全部文件。
2. 每一份模組文件。
3. [實作筆記](impl-notes/README.md)裡的每一篇。
4. 再看開發文件的[內部結構](../dev/internals.md)。

<a id="結構"></a>

## 有哪些文件

```
concepts/
├── foundations/         為什麼有這個框架；什麼是 agent；怎麼組成一隻。
├── modules/             每個部分一篇。
├── python-native/       agent 就是 Python 物件；組合代數。
├── multi-agent/         生態瓶、特權節點、會變動的圖。
├── studio.md            引擎上面的管理層。
├── laboratory.md        怎麼用好幾台機器。
├── impl-notes/          某些部分是怎麼寫出來的。
├── patterns.md          把各部分組合起來的常見用法。
├── boundaries.md        什麼時候不必照這套做法。
└── glossary.md          每個詞用一段話說明。
```

遇到不懂的詞，查[詞彙表](glossary.md)最快。

<a id="概念文件盡量做到的事"></a>

## 這些文件怎麼寫

- **說明理由。** 每個部分為什麼需要，都會說清楚。
- **沒有哪個部分是一定要的。** 每篇最後都說明什麼時候可以不用它。
- **還不成熟的地方直接說。** 並連到 [ROADMAP](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/ROADMAP.md)。
- **不列清單。** 清單在[參考](../reference/README.md)。

<a id="另見"></a>

## 延伸閱讀

- [使用指南](../guides/README.md)：怎麼完成某件事。
- [參考](../reference/README.md)：指令、API 和欄位。
- [開發](../dev/README.md)：給一起開發的人。
