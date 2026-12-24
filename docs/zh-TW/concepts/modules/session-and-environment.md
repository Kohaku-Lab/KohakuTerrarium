---
title: 工作階段與 environment
summary: 每隻生物的私有狀態（session）與生態瓶共用狀態（environment）之間的差異，以及它們如何互動。
tags:
  - concepts
  - module
  - session
  - environment
---

# Session 與 environment

## 它是什麼

狀態分成兩個層級：

- **工作階段**：屬於單一生物的私有狀態。包含該生物的
  記憶、私有頻道、TUI 參照、job store，以及任何
  自訂 extras。
- **Environment**：整個執行過程共用的狀態（更精確地說，是整個
  生態瓶共用）。包含共用的 channel registry，以及一個小型的
  自訂 context dict。

獨立執行的生物會有一個工作階段。生態瓶則會有一個 environment，
並且每隻生物各自有一個工作階段。

## 為什麼會有它

在多代理系統裡，錯誤的預設是「所有東西都共用」。
如果每隻生物都能寫入其他生物的記憶，
那你其實只是繞了一大圈做出「全域可變狀態（Global Mutable State）」。
除錯會變得不可能。

這個框架的預設剛好相反：**預設私有，必須明確 opt-in 才共享**。
生物會保留自己的狀態，除非它明確把資料送到共用頻道。
生態瓶是唯一能看見所有生物的東西；
生物只能看見自己的工作階段，以及那些它主動要求監聽的共用頻道。

## 我們如何定義它

```
Environment（可選，每個 terrarium 一個）
├── shared_channels  （ChannelRegistry）
├── context          （dict，由使用者定義）
└── <這裡沒有私有狀態>

Session（每個生物一個）
├── scratchpad       （記憶：有名字的筆記，私有）
├── channels         （私有 ChannelRegistry；可別名到共用 registry）
├── tui              （TUI 參照，適用時）
├── extras           （dict，由使用者定義）
└── key              （session 識別鍵）
```

規則：

- 一隻生物只會有一個工作階段。
- environment 會在生物之間共享。獨立生物可以不使用它。
- 共用頻道存在於 environment 上。生物透過為特定頻道名稱
  加上一個 `ChannelTrigger` 來 opt-in。
- 記憶永遠是工作階段私有的。

## 我們如何實作它

`core/session.py` 定義了 `Session`，以及依照 key 取得／建立工作階段的輔助函式。
`core/environment.py` 定義 `Environment`。
`Terrarium` 會建立 graph/environment 語境，並將工作階段掛到每隻生物上。

內建的 `memory` 工具會讀寫目前生物的筆記，存放在 `session.scratchpad`。
`send_message` 工具則會選擇正確的 channel registry
（先私有，再共用）。

## 因此你可以做什麼

- **跨輪的私有記憶。** 每隻生物都可以把記憶當成工作筆記本使用；
  不會有資料外漏。
- **共用會合點。** 兩個都在監聽同一個共用頻道的生物，
  可以在不了解彼此內部實作的情況下協調工作。
- **把工作階段當成單一生物的狀態匯流排。** 同一隻生物內彼此協作的工具，
  可以把 `session.scratchpad` 當成 KV 會合點。
- **以 environment 為範圍的自訂 context。** 驅動生態瓶的 HTTP 應用程式，
  可以把使用者識別／request-id 放進 environment 的 `context` dict，
  讓外掛自行取用。

## 不要被框住

獨立生物不需要 environment。只靠觸發器的生物也不一定需要記憶。
框架只會在真正重要的地方強制區分私有／共用；
如果只有單一生物，它也很樂意把工作階段當成唯一的狀態來源。

## 另請參考

- [頻道](channel.md)：需要明確 opt-in 的共享原語。
- [Drive](../multi-agent/drive.md)：在工作階段旁邊持久化的持久承諾執行期資源（在它自己的 sidecar 檔案裡）。
- [多代理 / 生態瓶](../multi-agent/terrarium.md)：environment 真正重要的地方。
- [impl-notes/session-persistence](../impl-notes/session-persistence.md)：工作階段狀態實際如何落在磁碟上。
