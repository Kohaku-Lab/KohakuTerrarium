---
title: 關係圖
summary: 關係圖頁面：團隊畫成即時的圖，有四種檢視，可以在節點裡直接聊天、拉線把生物接起來、新增和移除成員。
tags:
  - guides
  - interface
  - graph
  - team
---

# 關係圖

一段對話的**關係圖**頁面（`Ctrl+2`）把生物、頻道和交接線畫出來，團隊一邊做事，圖一邊跟著變。改團隊也在這裡改。[實驗室](interface.md#lab)頁面上的**關係圖**按鈕，把所有執行中的對話畫在同一張。

<img class="when-light" src="../../en/pictures/graph-network-light.webp#gh-light-mode-only" alt="「網路」檢視：六隻生物、兩個綠色的頻道，以及生物之間的藍色交接線" width="800">
<img class="when-dark" src="../../en/pictures/graph-network-dark.webp#gh-dark-mode-only" alt="「網路」檢視：六隻生物、兩個綠色的頻道，以及生物之間的藍色交接線" width="800">

- **方框**是生物：寫著它正在做什麼、用什麼模型、有哪些 sub-agent 和工具。邊框變琥珀色代表它在等你。
- **綠色膠囊**是頻道，上面的數字是你還沒讀的訊息數。
- **綠線**連著生物和頻道：它在那裡說話、收聽，或兩者都有。
- **藍線**是交接線：一隻生物做完一輪，回答會交給另一隻。

## 四種檢視

| 檢視 | 最適合看什麼 |
|---|---|
| **網路** | 誰跟誰相連。接線就用這個 |
| **流向** | 工作怎麼往下走：從帶頭的那隻往下排，頻道寫在路上 |
| **誰開了誰** | 從你開始的一棵樹。每張卡片寫著這隻生物聽什麼、在哪裡說話、回答交給誰 |
| **頻道表** | 一張表：頻道和交接線是列，生物是欄。點格子切換收聽、傳送、收發、無 |

<img class="when-light" src="../../en/pictures/graph-tree-light.webp#gh-light-mode-only" alt="「誰開了誰」檢視：最上面是你，下面是 lead，再下面是它開出來的生物" width="800">
<img class="when-dark" src="../../en/pictures/graph-tree-dark.webp#gh-dark-mode-only" alt="「誰開了誰」檢視：最上面是你，下面是 lead，再下面是它開出來的生物" width="800">

<img class="when-light" src="../../en/pictures/graph-bus-light.webp#gh-light-mode-only" alt="「頻道表」檢視：每個頻道一列，生物傳送或收聽的格子有記號" width="800">
<img class="when-dark" src="../../en/pictures/graph-bus-dark.webp#gh-dark-mode-only" alt="「頻道表」檢視：每個頻道一列，生物傳送或收聽的格子有記號" width="800">

## 在圖上直接聊

點一隻生物，它在原地展開，有**聊天**和**詳情**；拖角落調大小，可以同時開好幾個。點頻道則打開它的[聊天室](channel-rooms.md)。

<img class="when-light" src="../pictures/graph-chat-light.webp#gh-light-mode-only" alt="在關係圖上展開一隻生物：狀態、對話內容和輸入框" width="530">
<img class="when-dark" src="../pictures/graph-chat-dark.webp#gh-dark-mode-only" alt="在關係圖上展開一隻生物：狀態、對話內容和輸入框" width="530">

**詳情**裡有它的模型、token 和 context、各頻道的**送**和**聽**開關、交接線、誰開的它，以及它還能開幾隻幫手。

## 接線

每個方框有兩種連接點：圓形接頻道，菱形傳回答。進來的在上方或左側，出去的在下方或右側。從其中一個拉線出去：

<img class="when-light" src="../pictures/graph-connect-light.webp#gh-light-mode-only" alt="從一隻生物拉線到另一隻，旁邊寫著放手後會發生什麼" width="522">
<img class="when-dark" src="../pictures/graph-connect-dark.webp#gh-dark-mode-only" alt="從一隻生物拉線到另一隻，旁邊寫著放手後會發生什麼" width="522">

| 從 | 拉到 | 結果 |
|---|---|---|
| 生物的圓點 | 頻道 | 它在那個頻道說話 |
| 頻道 | 生物的圓點 | 它收聽那個頻道 |
| 生物的圓點 | 另一隻的圓點 | 開一個新頻道：一隻說，另一隻聽 |
| 生物的菱形 | 另一隻的菱形 | 第二隻收到第一隻的回答 |
| 說話的那個圓點 | 空白處 | 開一個它在裡面說話的新頻道 |
| 交出回答的那個菱形 | 空白處 | 開一隻會收到它回答的新生物 |

放手之前，游標旁邊會寫出這條線會做什麼。兩段對話之間拉一條線，就併成一段。

在線上按右鍵可以改它：傳內容或只傳一聲「做完了」、設定交接時附的提示詞範本、反轉方向、中斷連線。

## 調整團隊

右上角的**新增**，或在圖的空白處按右鍵，可以加一隻生物、一個頻道，或 [Claude Code、Codex 等等](connect-agents.md)。在生物上按右鍵有：

- **聊天**、**開啟分頁**、**檢視**、**中斷**、**啟動**、**停止**、**重新命名…**、**換形象**
- [**分化成兩隻…**](become-two.md)；分出來的那隻另外有**收回到…**
- **從這裡建立新頻道…**、**新增一隻生物，接手這裡的回答…**
- **用這個做一隻生物**：把它的檔案放進 [Studio](raising-creatures.md)
- **移除生物**：KT 會問它開出來的幫手要怎麼處理；如果這段對話會因此分成兩段，也會先告訴你

## 團隊很大的時候

- **尋找**直接找到某隻生物或頻道。**聚焦**把和選取項目無關的東西淡化。
- **分組**照對話或照電腦把生物框在一起，框可以收合。
- **顯示**選單決定畫哪些線、線的形狀、要不要小地圖，以及頻道畫成節點或寫在線上。
- 圓形箭頭重新排版，旁邊的框框按鈕縮放到整張看得到。

按鍵：方向鍵在節點間移動、`Enter` 打開、`Delete` 移除、`F` 符合畫面、`/` 搜尋。[全部按鍵](keyboard.md#on-the-graph)。

## 延伸閱讀

- [生態瓶](terrariums.md)：用檔案寫團隊、頻道和交接線。
- [一隻生物分化成兩隻](become-two.md)
- [終端機介面](ktui.md)：在它的關係圖頁面用表格做一樣的事。
