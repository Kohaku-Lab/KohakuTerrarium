---
title: 等你決定的事
summary: 生物要問你的事都收在一張清單上：同意、問題、要你挑的選項，和做好的成果。怎麼回答，怎麼指出要改的地方。
tags:
  - guides
  - interface
  - approvals
---

# 等你決定的事

生物需要你時，所有對話的事都講在同一個地方：左側清單最上面的**等你決定**。有事情還沒回時才出現這一列，後面標著數量。

<img class="when-light" src="../pictures/ask-waiting-light.webp#gh-light-mode-only" alt="「等你決定」清單，列著三段對話各一個問題" width="360">
<img class="when-dark" src="../pictures/ask-waiting-dark.webp#gh-dark-mode-only" alt="「等你決定」清單，列著三段對話各一個問題" width="360">

| 在等什麼 | 你做什麼 |
|---|---|
| **要你同意**：它想跑一個指令、想改一個檔案 | **允許一次**、**這段對話裡都允許**、**拒絕**。見[改東西前先問你](asking-before-changes.md) |
| **一個問題** | 挑一個答案，或用自己的話回答 |
| **要你挑**：幾個可以先看的東西 | 看過之後挑一個 |
| **做好的成果** | 看一看、提意見、說好或不要 |
| **停住的 Drive、被中斷的一輪** | 讓它繼續，或就放著 |

有生物停下來等的排在最前面，其他由新到舊。清單上、聊天裡、手機上、ktui 或一般終端機裡都能回答。

## 在哪裡設定

| 要做的事 | 網頁、桌面應用程式 | ktui、終端機 |
|---|---|---|
| 看所有對話裡等你決定的事 | 左側清單的**等你決定** | `kt` 和 `/resume` 的清單在每段對話旁寫有幾件：問題、停住的 Drive、被中斷的一輪；打開來回答 |
| 回答其中一件 | 聊天裡、聊天旁或那張清單上的卡片；管理 KT 的 agent 發的卡片在它自己的頁面也有 | 聊天裡的卡片；[Gems](gems.md) 和管理 KT 的 agent 的卡片，在任何用 `kt attach` 打開的對話旁都看得到 |
| 決定生物改東西前要不要先問 | 見[改東西前先問你](asking-before-changes.md) | 同一頁 |

## 回答

- 按**是**或**不要，或先不要**、挑一個選項，或用自己的話說。自己的話一律算回答。
- `Enter` 送出，`Shift+Enter` 換行。用螢幕鍵盤時 `Enter` 是換行，按**傳送**才送出。
- 有些選項要你補一句話，例如費用由誰出：選下去會出現輸入框，按**傳送**就兩個一起送出。
- 沒答案就做不下去的生物，會停下來等你回答。在聊天打字也算回答。
- 其他情況它先繼續做，你有空再回。答案會用一則訊息送給它。只回「不要」不會開新的一輪，它跟你的下一則訊息一起讀到。

<img class="when-light" src="../pictures/ask-choice-light.webp#gh-light-mode-only" alt="一個問題：三款麵包店招牌讓你挑，每一款都附圖" width="360">
<img class="when-dark" src="../pictures/ask-choice-dark.webp#gh-dark-mode-only" alt="一個問題：三款麵包店招牌讓你挑，每一款都附圖" width="360">

## 做好的成果

下一步要你下令時，生物會把成果交出來：它自己分支上可以合併進 main 的改動、別人會收到的訊息、要花錢買的東西。你叫它直接改你檔案的事，它就直接改。

<img class="when-light" src="../pictures/ask-proposal-light.webp#gh-light-mode-only" alt="一張卡片問要不要合併一個修正，附上 diff、按「是」代表什麼、會執行的指令，以及怎麼還原" width="360">
<img class="when-dark" src="../pictures/ask-proposal-dark.webp#gh-dark-mode-only" alt="一張卡片問要不要合併一個修正，附上 diff、按「是」代表什麼、會執行的指令，以及怎麼還原" width="360">

卡片寫著做了什麼、哪裡還不確定、按「是」會發生什麼，以及怎麼還原。它可以在聊天旁打開，所有能看的東西都在裡面：
diff、檔案、圖片、連結和[珍珠](canvas.md)。一個分支會顯示成一份 diff，包含它比 main 多出的全部內容，還沒 commit 的和新檔案也算。檔案在生物提出時就複製一份，所以你看到的就是它交出來的樣子。

### 針對某一處說

<img class="when-light" src="../pictures/ask-remark-light.webp#gh-light-mode-only" alt="對 diff 裡的一行寫下意見，下面有「是」和「否」按鈕" width="460">
<img class="when-dark" src="../pictures/ask-remark-dark.webp#gh-dark-mode-only" alt="對 diff 裡的一行寫下意見，下面有「是」和「否」按鈕" width="460">

選一行、一段文字、幾個字，或圖上的一處，寫下你的想法。這些意見會跟你的回答一起送給生物。

- 有好幾個檔案或圖時，按**不放進去**可以拿掉其中一個。
- 按**是，附上 1 則意見**，生物會先照你說的做。
- 下一版會取代原本的卡片；**只看新的部分**顯示改了什麼。
- 在 ktui 裡，`alt+3` 到工作頁看全部內容，`F2` 回答；**對某一行提意見**和**拿掉其中一部分**在那裡也能用。

生物可以列出它拿來證明的指令。KT 在對話裡查每個指令最近一次執行的結果，標成功或失敗；KT 找不到結果的就不加標記。

### 過時的時候

清單會直接告訴你：要合併進去的分支已經有全部改動時寫**已經在 main 裡了**；分支或檔案不存在了寫**已經不在了**。按**不用了**當場結束這張卡片。

## 按「是」會允許什麼

卡片可以列出按「是」之後直接執行的呼叫。每一個只跑一次、而且要跟卡片上寫的完全一樣，才不會再問。其他呼叫照[你的設定](asking-before-changes.md)。
在聊天裡打「好」不會允許這些呼叫。一般終端機沒有按鈕：卡片會寫要打什麼字，只打 `yes` 就等於按按鈕。
KT 外面來的 agent（[共生者](symbionts.md)）是在它自己的程式裡跑卡片上的指令。

## 誰還能回答

[Gems](gems.md) 或管理 KT 的外部 agent 可以替你回答一般問題。做好的成果一律由你決定：它們的意見署名寫在卡片上，卡片繼續開著。KT 外面的 agent 透過
[`kt-link ask user`](symbionts.md#what-it-puts-to-you) 問你時，用的也是這張卡片。

生物所在的電腦離線時照樣可以回答，電腦回來後答案就會送到。

## 在設定檔裡

套件裡的生物本來就有這個工具。自己的設定裡這樣寫：

```yaml
tools:
  - { name: ask, type: builtin }
```

設定裡的 `ask_user` 就是這個工具；`show_card` 會直接略過，不會出錯。參數見[參考](../reference/builtins.md#interactive-and-memory)。

## 延伸閱讀

- [KT 關著時的通知](use-from-outside.md#notifications-while-kt-is-closed)
- [改東西前先問你](asking-before-changes.md)
