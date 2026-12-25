---
title: 對話與環境
summary: 每隻生物私有的狀態（對話）和生態瓶共用的狀態（environment）差在哪、怎麼配合。
tags:
  - concepts
  - module
  - session
  - environment
---

# 對話與環境

## 它是什麼

狀態分成兩個層級：

- **對話**：屬於單一生物的私有狀態。包含該生物的
  記憶、私有頻道、TUI 參照、job store，以及任何
  自訂 extras。
- **Environment**：整個執行過程共用的狀態（更精確地說，是整個
  生態瓶共用）。包含共用的 channel registry，以及一個小型的
  自訂 context dict。

獨立執行的生物會有一段對話。生態瓶則會有一個 environment，
並且每隻生物各自有一段對話。

## 為什麼需要它

多 agent 系統裡，「什麼都共用」是錯的預設。
如果每隻生物都能寫別人的記憶，
你只是繞了一大圈做出全域可變狀態，根本沒辦法除錯。

這個框架的預設相反：**預設私有，要共享得明確開啟**。
生物的狀態留在自己身上，除非它主動把資料送到共用頻道。
只有生態瓶看得到所有生物；
生物只看得到自己的對話，和它主動要收聽的共用頻道。

## 長什麼樣子

```
Environment（可選，每個 terrarium 一個）
├── shared_channels  （ChannelRegistry）
├── context          （dict，由使用者定義）
└── <這裡沒有私有狀態>

Session（每個生物一個）
├── scratchpad       （記憶：有名字的筆記，私有）
├── channels         （私有 ChannelRegistry；可別名到共用 registry）
├── tui              （TUI 參照，適用時）
├── extra            （dict，由使用者定義）
└── key              （session 識別鍵）
```

規則：

- 一隻生物只會有一段對話。
- environment 會在生物之間共享。獨立生物可以不使用它。
- 共用頻道存在於 environment 上。生物透過為特定頻道名稱
  加上一個 `ChannelTrigger` 來 opt-in。
- 記憶是每隻生物私有的，只有它分享給團隊的筆記例外。

## 怎麼實作的

`core/session.py` 定義了 `Session`，以及依照 key 取得／建立對話的輔助函式。
`core/environment.py` 定義 `Environment`。
`Terrarium` 建立圖和 environment，再把對話掛到每隻生物上。

內建的 `memory` 工具會讀寫目前生物的筆記，存放在 `session.scratchpad`。
`send_message` 工具則會選擇正確的 channel registry
（先私有，再共用）。

## 所以你可以做什麼

- **跨輪的私有記憶。** 每隻生物都可以把記憶當工作筆記用，不會漏給別人。
- **共用的會合點。** 收聽同一個共用頻道的兩隻生物，
  不用知道對方內部怎麼做就能協調工作。
- **把對話當成一隻生物內部的狀態交換處。** 同一隻生物裡要配合的工具，
  可以透過 `session.scratchpad` 交換資料。
- **整個生態瓶共用的自訂資料。** 驅動生態瓶的 HTTP 應用程式，
  可以把使用者識別或 request-id 放進 environment 的 `context` dict，讓外掛取用。

## 不用被它限制住

單獨的生物不需要 environment，只靠觸發器的生物也不一定需要記憶。
框架只在真正要緊的地方強制區分私有和共用；
只有一隻生物時，對話就是唯一的狀態來源。

## 延伸閱讀

- [頻道](channel.md)：要明確開啟才共享的通訊方式。
- [Drive](../multi-agent/drive.md)：要持續做好的事，存在對話旁邊自己的檔案裡。
- [多 agent / 生態瓶](../multi-agent/terrarium.md)：environment 真正重要的地方。
- [對話持久化](../impl-notes/session-persistence.md)：對話狀態實際如何落在磁碟上。
