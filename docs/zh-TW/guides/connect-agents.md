---
title: 連接 Claude Code、Codex、agy 等
summary: 你在用的 agent 進 KT 的三種方式（由 KT 啟動、進一段對話、管理整個 KT），以及什麼時候用哪一種。
tags:
  - guides
  - creature
  - multi-agent
---

# 連接 Claude Code、Codex、agy 等

你本來就在用的 agent 可以加入你的團隊：在頻道裡跟你的生物講話、把做完的東西交給你點頭，或是從它自己的視窗管理整個 KT，用它自己的訂閱。入口只有一個，**連接 Claude Code、Codex、agy…**，要它做什麼決定它怎麼進來：

| 要它做什麼 | 誰啟動 | 在哪裡工作 | 在其他文件裡叫什麼 |
|---|---|---|---|
| **在團隊裡工作** | KT | 在 KT 裡，跟每隻生物一樣 | 生物；agy 是[外部生物](external-creatures.md) |
| **進一段對話** | 你，在它自己的視窗 | 它自己的視窗；在對話裡讀寫訊息 | [共生者](symbionts.md) |
| **管理整個 KT** | 你，在它自己的視窗 | 它自己的視窗；開對話並照看它們 | [管理 KT 的共生者](symbionts.md#整個-kt) |

## 什麼時候用哪一種

- **在團隊裡工作**：要它跟其他生物分工、對話在它就在。KT 啟動它、隨對話一起接著做，並顯示它做的每件事。
- **進一段對話**：你已經在它自己的視窗裡跟它一起工作，想讓它跟你的生物講話。它保留自己的對話、設定和工具。
- **管理整個 KT**：只想跟一個 agent 講要做什麼，讓它開對話、分派工作、回報給你，像 [Gems](gems.md) 一樣。

## 每個程式能做什麼

| | 在團隊裡工作 | 進一段對話 | 管理整個 KT |
|---|---|---|---|
| Claude Code | 可以：用 Claude Code 思考的生物，透過套件 `kt-claude-code` | 可以 | 可以 |
| Codex | 可以用它的模型：用你 ChatGPT 訂閱模型的生物。Codex 本身則走另外兩種 | 可以 | 可以 |
| agy（Google Antigravity） | 可以：agy 自己就是那隻生物，透過套件 `kt-agy` | 可以 | 可以 |
| 其他能跑指令的 agent | 不行 | 可以 | 可以 |

## 在哪裡設定

| 位置 | 網頁、桌面應用程式 | ktui | 命令列 |
|---|---|---|---|
| 隨時 | 設定 → **Claude Code、Codex、agy…**；或 `Ctrl+K` → **連接 Claude Code** | `/invite` 或 `/setup` | `kt link` |
| 在對話裡 | agent 清單的 **+** → **Claude Code、Codex、agy…** | `/invite` | `kt link add`、`kt link invite` |
| 在關係圖 | **新增** → **連接 Claude Code、Codex、agy…** | 在關係圖頁按 `i` | |
| 管理 KT | 設定 [Gems](gems.md) 的第一步 | `/invite` → **管理整個 KT** | `kt link invite --kt` |
| 第一次啟動 | 「用你的訂閱」的最後一列 | `/setup`，接好模型之後在同一個位置 | `kt link` |
| KT 發現電腦上有的時候 | 實驗室頁的**連接** | 提到它的那一行：`/setup` | `kt link` |

## 在團隊裡工作

1. 挑一個程式。那一列寫它在不在這台電腦、登入了沒，沒有的話怎麼辦。有[多台電腦](laboratory.md)時，先選在哪台跑。
2. **使用**會檢查那個程式。還缺套件時，按鈕寫的是**安裝…並使用**：KT 會裝上套件、檢查程式，再向模型送一個很短的請求。登入之後，KT 會自己做完這些。已經有預設模型的話，不會改它。
3. 挑模型和名稱，加入。沒有對話時選一個資料夾，就用它開新對話。

在終端機：

```
kt link add                          # 會問是哪一個、用哪個模型
kt link add claude-code --model claude-code/opus
kt link add codex --session harbour
```

`kt link add` 需要 KT 伺服器（`kt serve` 或桌面應用程式）。沒有開著的對話時，它在目前資料夾開一段。

Claude Code 和 agy 用它們自己在那台電腦上的登入。Codex 用 KT 的登入：按那一列的**登入 ChatGPT**，或 `kt login codex`。

### 在 Android App 裡，不用電腦

KT 的 Android App 不用電腦也能有 Claude Code 和 Antigravity。iPhone 不行：iOS 不讓 App 啟動別的程式。

1. 打開那一列按**在這裡安裝**。KT 從原廠抓程式、檢查、啟動一次。Claude Code 下載約 126 MB、占手機 342 MB；Antigravity 是 89 MB 和 288 MB。**停止**中斷下載，之後從斷掉的地方接著抓。切到別的 App，安裝照樣繼續，通知上看得到進度。網路斷過，或 Android 把 KT 結束掉，之後它也會自己接著裝。
2. 按**登入**，程式在終端機裡打開要你登入。按**打開頁面**到那邊登入，複製頁面給的代碼，回來按**貼上代碼**。Antigravity 接著會問你用哪個方案：點一下終端機，輸入方案的編號，再按 Enter。你登入的是那個程式，不是 KT：登入資料由它自己存，KT 什麼都不留。
3. 之後 KT 會自己繼續：安裝套件、檢查程式、試一次模型。哪一步失敗，原因和**再試一次**就寫在那裡。

那一列顯示版本和大小；原廠有新版時有**更新**，也有**移除**，移除會保留程式的登入和設定。那裡的生物也有 `bash` 和 `git`。

只要 KT 的通知還在，App 不在前景、螢幕關著也繼續工作。沒插電時，手機休眠期間工作可能會暫停。手機把 KT 結束掉的話，關掉 KT 的省電限制。

## 進一段對話，或管理整個 KT

你會拿到一小段文字，貼進你和那個 agent 的對話。之後怎麼進行、它能做什麼、Codex 要哪些設定，都在[共生者](symbionts.md)。

## 延伸閱讀

- [模型與金鑰](models-and-keys.md)：各種訂閱，以及任何生物都能用的模型。
- [生物](creatures.md)：改變一隻生物是什麼、做什麼。
