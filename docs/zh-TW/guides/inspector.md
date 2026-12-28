---
title: 檢視器與歷史
summary: 把一段對話攤開來看：時間軸上的每一輪、花了多少、搜尋、兩段比較、列出所有存檔的歷史頁，以及狀態和除錯頁面。
tags:
  - guides
  - interface
  - session
  - history
  - debug
  - cost
---

# 檢視器與歷史

一段對話說了什麼、做了什麼、花了多少，KT 全部記著。有四個地方可以看：

| 地方 | 看什麼 |
|---|---|
| [**檢視器**](#the-record-of-a-session) | 執行中對話的完整紀錄，可以放在聊天旁邊 |
| [**歷史**](#history) | 所有存下來的對話，不用啟動就能看同樣的紀錄 |
| [**狀態**](#status) | 目前這段對話的現況：context、token、花費、工作 |
| [**除錯**](#debug) | 事件、log、系統提示詞、工具呼叫，即時看 |

## 一段對話的紀錄

**執行中的**：在左側清單按右鍵 → **開啟檢視器**，或按**執行中**那一行上的圓形按鈕。分頁名稱後面標著**檢視器**，對話跑著的時候內容跟著更新。**存下來的**：**歷史** → **檢視**。

裡面分這幾頁：

### 總覽

名稱和摘要（這裡可以改）、最近一次問答、開始和最近活動時間、輪次、工具呼叫、錯誤、壓縮次數、token 和花費，以及用量最高的幾輪。左欄是**對話的來歷**：從哪段分支出來、分出了哪些、併進了哪些對話，以及外掛跑過的 agent。

### 軌跡（Trace）

<img class="when-light" src="../../en/pictures/trace-light.webp#gh-light-mode-only" alt="軌跡頁面：輸入、模型、工具、sub-agent 四條軌道，下面是某一輪的時間、token、費用和事件" width="800">
<img class="when-dark" src="../../en/pictures/trace-dark.webp#gh-dark-mode-only" alt="軌跡頁面：輸入、模型、工具、sub-agent 四條軌道，下面是某一輪的時間、token、費用和事件" width="800">

一條時間軸，分輸入、模型、工具、sub-agent 四軌。刻度有四種：

- **順序**：每個事件一樣寬，照先後排。看什麼事接在什麼事後面。
- **耗時**：照實際長度，空檔壓掉。看哪裡慢。
- **時間**：照發生的時間點分布，空檔壓掉。看事件哪裡密、哪裡疏。
- **實際**：照時鐘，空檔也留著。看對話在哪裡等。

拖選一段就只看那段，滾輪縮放，按兩下回到全部。下面列每一輪的時間、token、花費和工具數；點開一輪看它的事件，再點開事件看輸入、輸出、token 和原始 JSON。可以用**生物**、**事件類型**、**只看錯誤**和搜尋框縮小範圍。

### 對話

全部內容從頭讀，每隻生物、每個頻道都有，排版和聊天一樣，檔案和珍珠也在。回答下面可以按**從這裡開新的對話繼續**。

### 費用

<img class="when-light" src="../../en/pictures/cost-light.webp#gh-light-mode-only" alt="費用頁面：總計、每一輪一根長條，以及每輪 token 和金額的表格" width="800">
<img class="when-dark" src="../../en/pictures/cost-dark.webp#gh-dark-mode-only" alt="費用頁面：總計、每一輪一根長條，以及每輪 token 和金額的表格" width="800">

每一輪的金額或 token 畫成長條，附表格和最貴的幾輪。可以看單一隻生物，或**合計所有生物**。想省錢看[費用](cost.md)。

### 搜尋

照關鍵字、照語意或兩種一起，搜這段對話的全部內容。結果可以跳到對話裡的那個位置，上面的小按鈕跳到**軌跡**的那一輪。語意搜尋要有向量索引，按**建立向量索引**就有。見[歷史搜尋](history-search.md)。

### Drive

這段對話的 [Drive](goal.md)：各自的目標、誰負責、做到哪些步驟、現在狀態。

### 比較

拿另一段對話放在旁邊比：兩邊共同的開頭、之後改了什麼、哪些只有其中一邊有。拿來比同一段對話的兩個分支最合用。

最上面的**匯出**可以存成 Markdown、HTML、JSONL，或一個[能在另一套 KT 打開的檔案](sessions.md#copying-or-archiving-sessions)。**繼續**就接著做。

## 歷史

所有對話，最近用過的排前面。

<img class="when-light" src="../../en/pictures/history-light.webp#gh-light-mode-only" alt="歷史頁面：六段對話，各有標題、最後說的話、生物、輪數、資料夾，以及檢視和繼續按鈕" width="800">
<img class="when-dark" src="../../en/pictures/history-dark.webp#gh-dark-mode-only" alt="歷史頁面：六段對話，各有標題、最後說的話、生物、輪數、資料夾，以及檢視和繼續按鈕" width="800">

<img class="when-light" src="../pictures/history-search-light.webp#gh-light-mode-only" alt="在歷史裡搜尋 3 a.m.，用說過的話找到那段對話，旁邊有檢視和繼續" width="536">
<img class="when-dark" src="../pictures/history-search-dark.webp#gh-dark-mode-only" alt="在歷史裡搜尋 3 a.m.，用說過的話找到那段對話，旁邊有檢視和繼續" width="536">

- **搜尋**比對標題、摘要，以及你和生物說過的話。靠內容找到的那一行會顯示是哪一句。
- 可以只看某個專案、某個月份或某隻生物。**以專案而非日期分組**會加上專案標題。
- 行上的箭頭展開最近一次問答。
- **檢視**只讀，不啟動。**繼續**接著做，可以選在這台或別台電腦；已經在跑的按**開啟**就過去。
- 選單（`···`）：**釘選**、**收起**、重新命名、摘要、匯出、[送副本給另一個帳號](give-a-copy.md)、刪除。
- **選取多個**可以一次釘選、收起或刪除。
- **打開紀錄檔**：開別人給你的檔案。

接著做的時候哪些東西會回來、檔案放在哪裡，見[對話與恢復](sessions.md)。

## 狀態

對話的第三個頁面（`Ctrl+3`）。

<img class="when-light" src="../../en/pictures/status-light.webp#gh-light-mode-only" alt="狀態頁面：對話資訊、token 和花費、每隻生物的 context 和它會壓縮的位置，以及生物表格" width="800">
<img class="when-dark" src="../../en/pictures/status-dark.webp#gh-dark-mode-only" alt="狀態頁面：對話資訊、token 和花費、每隻生物的 context 和它會壓縮的位置，以及生物表格" width="800">

- **對話**：跑了多久、在哪台電腦、模型、供應商、ID。
- **用量**：輸入、快取、輸出的 token、花費，以及每隻生物的 context。長條上的記號是會壓縮的位置。
- **生物**：換模型、啟動、停止、打開聊天、分化成兩隻、移除。已經離開的仍列著用量，對話也能讀。
- **頻道**、**Drive**、**執行中的工作**。
- **壓縮紀錄**：每一次換掉了哪些內容，附完整摘要。

## 除錯

第五個頁面（`Ctrl+5`），生物做出你沒料到的事時來這裡查。

<img class="when-light" src="../../en/pictures/debug-light.webp#gh-light-mode-only" alt="除錯頁面列出對話的事件，點開一列在右邊看它的 JSON" width="800">
<img class="when-dark" src="../../en/pictures/debug-dark.webp#gh-dark-mode-only" alt="除錯頁面列出對話的事件，點開一列在右邊看它的 JSON" width="800">

- **事件**：每個對話的每一則訊息，可以用文字和類型篩選。點一列看 JSON。
- **log**：KT 和跑生物的 process 即時寫出的內容，可以暫停或下載。
- **提示詞**：模型實際收到的系統提示詞。**與上次比較**顯示你上次看過之後改了什麼。
- **軌跡**：某隻生物的工具和 sub-agent 呼叫，以及外掛在旁邊跑的 agent。

**完整紀錄**打開檢視器。

## 延伸閱讀

- [費用](cost.md)：所有對話花了多少。
- [對話與恢復](sessions.md)：紀錄檔、接著做、分支。
- [用 Python 讀紀錄檔](session-files.md#reading-sessionreader)
