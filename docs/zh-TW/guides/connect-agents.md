---
title: 連接 Claude Code、Codex、agy 等
summary: 你已經在用的 agent 進 KT 的三種方式（由 KT 啟動、進一個工作階段、管理整個 KT），以及什麼時候用哪一種。
tags:
  - guides
  - creature
  - multi-agent
---

# 連接 Claude Code、Codex、agy 等

入口只有一個：**連接 Claude Code、Codex、agy…**，它只問一件事：要它做什麼？你的回答決定它怎麼進來。

| 要它做什麼 | 誰啟動 | 在哪裡工作 | 在其他文件裡的名稱 |
|---|---|---|---|
| **在團隊裡工作** | KT | 在 KT 裡，和每隻生物一樣 | 生物；agy 是[外部生物](external-creatures.md) |
| **進一個工作階段** | 你，在它自己的視窗 | 在它自己的視窗；在工作階段裡讀寫訊息 | [共生者](symbionts.md) |
| **管理整個 KT** | 你，在它自己的視窗 | 在它自己的視窗；開工作階段並照看它們 | [管理 KT 的共生者](symbionts.md#整個-kt) |

## 什麼時候用哪一種

- **在團隊裡工作**：要它和其他生物分工，而且工作階段在它就在。KT 啟動它、隨工作階段一起恢復，並顯示它做的每件事。
- **進一個工作階段**：你已經在它自己的視窗裡和它一起工作，想讓它和你的生物說話。它保留自己的對話、設定和工具。
- **管理整個 KT**：你想只告訴一個 agent 要做什麼，由它開工作階段、分派工作、向你回報，就像 [Gems](gems.md) 一樣。

## 每個程式能做什麼

| | 在團隊裡工作 | 進一個工作階段 | 管理整個 KT |
|---|---|---|---|
| Claude Code | 可以：用 Claude Code 思考的生物，透過套件 `kt-claude-code` | 可以 | 可以 |
| Codex | 可以用它的模型：使用你的 ChatGPT 訂閱模型的生物。Codex 本身則用另外兩種方式進來 | 可以 | 可以 |
| agy（Google Antigravity） | 可以：agy 本身就是那隻生物，透過套件 `kt-agy` | 可以 | 可以 |
| 其他能跑指令的 agent | 不行 | 可以 | 可以 |

## 在哪裡設定

| 位置 | 網頁、桌面應用程式 | ktui | 命令列 |
|---|---|---|---|
| 隨時 | 設定 → **Claude Code、Codex、agy…**；或 `Ctrl+K` → **連接 Claude Code** | `/invite` 或 `/setup` | `kt link` |
| 在工作階段裡 | agent 清單的 **+** → **Claude Code、Codex、agy…** | `/invite` | `kt link add`、`kt link invite` |
| 在關係圖 | **新增** → **連接 Claude Code、Codex、agy…** | 在關係圖頁按 `i` | |
| 管理 KT | 設定 [Gems](gems.md) 的第一步 | `/invite` → **管理整個 KT** | `kt link invite --kt` |
| 第一次啟動 | 「用你的訂閱」的最後一列 | `/setup`，接好模型之後在同一個位置 | `kt link` |
| KT 發現電腦上有時 | 實驗室頁的**連接** | 提到它的那一行：`/setup` | `kt link` |

## 在團隊裡工作

1. 選一個程式。那一列會說它在不在這台電腦上、有沒有登入，以及沒有時該怎麼做。有[多台機器](laboratory.md)時，先選在哪一台執行。
2. **使用**會在缺少套件時安裝它，並檢查那個程式。這一步不會問任何模型。
3. 選模型和名稱，加入。沒有工作階段時，選一個資料夾，就會用它開始新的工作階段。

在終端機：

```
kt link add                          # 會問是哪一個、用哪個模型
kt link add claude-code --model claude-code/opus
kt link add codex --session harbour
```

`kt link add` 需要 KT 伺服器（`kt serve` 或桌面應用程式）。沒有開著的工作階段時，它會在目前的資料夾開一個。

Claude Code 和 agy 用它們自己在那台電腦上的登入。Codex 用 KT 的登入：在那一列按**登入 ChatGPT**，或執行 `kt login codex`。

### 在 Android App 裡，不用電腦

KT 的 Android App 不需要電腦，也能有 Claude Code 和 Antigravity。iPhone 不行：iOS 不讓 App 啟動其他程式。

1. 打開那一列，按**在這裡安裝**。KT 會從原廠取得程式、檢查，並啟動一次。Claude Code 大約下載 126 MB，在手機上占 342 MB；Antigravity 是 89 MB 和 288 MB。**停止**會中斷下載，之後從斷掉的地方繼續。
2. 按**登入**，程式本身會在終端機裡打開，要你登入。按**打開頁面**，在那裡登入，複製頁面顯示的代碼，回來按**貼上代碼**。你登入的是程式，不是 KT：登入資料由程式自己保存，KT 什麼都不留。
3. 接著按**使用**，和在電腦上一樣。

那一列會顯示版本和大小；原廠有新版本時有**更新**，還有**移除**，移除會保留程式的登入和設定。那裡的生物也有 `bash` 和 `git`。

只要 KT 的通知還在，App 不在前景、螢幕關著時也會繼續工作。Android 15 會在背景六小時後結束它；再打開 KT，工作階段還在。如果手機更早就結束它，請關掉 KT 的省電限制。

## 進一個工作階段，或管理整個 KT

你會得到一小段文字，把它貼進你和那個 agent 的對話。接下來怎麼進行、它能做什麼、Codex 需要的設定，都在[共生者](symbionts.md)。

## 延伸閱讀

- [模型與金鑰](models-and-keys.md)：各種訂閱，以及任何生物都能用的模型。
- [生物](creatures.md)：改變一隻生物是什麼、做什麼。
