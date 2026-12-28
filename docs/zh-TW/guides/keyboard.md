---
title: 按鍵與螢幕報讀
summary: KT 網頁的按鍵、Enter 的行為，以及不用滑鼠或搭配螢幕報讀軟體怎麼操作。
tags:
  - guides
  - interface
  - keyboard
  - accessibility
---

# 按鍵與螢幕報讀

按 `?` 列出目前頁面能用的按鍵。在 Mac 上，搜尋和傳送用 `Cmd` 代替 `Ctrl`。

## 全部頁面

| 按鍵 | 作用 |
|---|---|
| `Ctrl+K` | [搜尋 KT、下指令](interface.md#search-and-commands-ctrlk) |
| `Ctrl+1` … `Ctrl+6` | 一段對話的[六個頁面](interface.md#the-six-pages-of-a-session) |
| `F6`、`Shift+F6` | 跳到視窗的下一塊或上一塊：清單、分頁、對話、旁邊的東西 |
| 方向鍵 | 在分頁、選單、檔案樹和關係圖裡移動 |
| 分頁上按 `F2`、`Delete` | 重新命名、關閉 |
| `Ctrl+Shift+>`、`<`、`0` | 放大、縮小、還原 |
| `Ctrl` 加 `+`、`-`、`0` 或滾輪 | 游標所在區塊的字級：聊天、檔案樹、檔案、文件 |
| 按一下 `Ctrl+Alt` 再放開 | 從[終端機](terminal-in-the-page.md)或即時[畫面](computer-use.md)拿回按鍵 |

並排分頁的按鍵見[分頁](interface.md#tabs)。停在兩區中間的分隔線上時，方向鍵調寬窄，`Home` 和 `End` 調到最窄和最寬，`Enter` 回到一般寬度。

## 打字

| 按鍵 | 作用 |
|---|---|
| `Enter` | 傳送；螢幕鍵盤上是換行 |
| `Ctrl+Enter`、`Cmd+Enter` | 一律傳送 |
| `Shift+Enter` | 一律換行 |
| `Esc` | 停下生物 |
| `Ctrl+Shift+Space` | 對著輸入框[用講的](voice.md) |
| `/`、`@` | [指令和 skill](conversation.md#commands)、[檔案和生物](conversation.md#name-a-file-or-a-creature) |

單按 `Enter` 要做什麼，每台裝置分開選：設定 → **外觀** → **這台裝置的 Enter 鍵**。在任何對生物打字的地方都照這個設定。

## 在工作區

| 按鍵 | 作用 |
|---|---|
| `Ctrl+S` | 儲存檔案 |
| `Ctrl+I` | [針對選取的行發問](workspace.md#ask-about-lines)，沒選就是游標那一行 |

尋找、取代、搬移行這些，用的是 VS Code 的按鍵。

## 在關係圖上

| 按鍵 | 作用 |
|---|---|
| 方向鍵 | 在節點之間移動 |
| 節點或線上按 `Enter` | 打開節點裡的對話，或線的卡片 |
| 連接點上按 `Enter`、方向鍵、`Enter` | 把兩個節點接起來 |
| `Delete` | 移除選取的東西 |
| `F`、`/` | 整張圖縮到畫面內、在圖裡搜尋 |

## 使用螢幕報讀軟體

每個控制項都有名稱，`F6` 在視窗各區塊之間移動。生物寫回覆時，一段一段念出來；做得久的時候，會聽到它還在忙、忙什麼。問題和同意卡片會立刻念，並念出可以選的答案。清單裡的每一行先念名稱，再念狀態。

關係圖上用方向鍵在節點間移動，每個節點會念出它有哪些頻道和交接線。用 Tab 進到關係圖後，報讀軟體會自動把方向鍵交給網頁。如果你的仍然一行一行念，切到焦點模式：Orca 是 `Insert+A`，NVDA 是 `Insert+Space`。

## 延伸閱讀

- [終端機介面](ktui.md)：ktui 的按鍵。
- [應用程式的設定](settings.md)：字級、縮放、版面。
