---
title: 頻道聊天室
summary: 團隊的頻道就是一間聊天室：對大家說或點名某隻生物、決定誰立刻讀、引用回覆、標記決定、調整成員。
tags:
  - guides
  - interface
  - channel
  - team
---

# 頻道聊天室

[團隊](terrariums.md)裡的生物在頻道裡交談。每個頻道是一間聊天室，你也在裡面：在聊天左邊清單的**頻道**底下點它就進去。

<img class="when-light" src="../pictures/chat-room-light.webp#gh-light-mode-only" alt="一間聊天室：你點名 reviewer 提問，它引用你的話回答；lead 的回答被標記為決定；每則下面寫著誰稍後才讀" width="412">
<img class="when-dark" src="../pictures/chat-room-dark.webp#gh-dark-mode-only" alt="一間聊天室：你點名 reviewer 提問，它引用你的話回答；lead 的回答被標記為決定；每則下面寫著誰稍後才讀" width="412">

你的訊息靠右，生物的靠左，附上它的臉和名字。誰加入、誰離開都會寫出來。你不在的時候進來的訊息，從**新訊息**那條線開始，每台裝置看到的都一樣。

## 點名

打 `@` 會列出成員、**全部**和檔案。

<img class="when-light" src="../pictures/chat-room-names-light.webp#gh-light-mode-only" alt="打 @ 之後的清單：成員和他們在頻道裡的角色、全部，以及剛改過的檔案" width="432">
<img class="when-dark" src="../pictures/chat-room-names-dark.webp#gh-dark-mode-only" alt="打 @ 之後的清單：成員和他們在頻道裡的角色、全部，以及剛改過的檔案" width="432">

- **`@名稱`**：那隻生物馬上讀、馬上回。其他成員也收得到。
- **`@all`**：每隻都馬上讀。
- **沒點名**：正在這場對話裡的那幾隻回答；沒有誰在對話時，大家都讀。
- 按訊息下面的**回覆**會引用它，也算是寫給原作者。

要交工作給某一隻，就點它的名。沒點名的話，可能好幾隻一起接。

## 誰立刻讀

每則訊息每個成員都收得到。立刻讀一則要花一輪，所以多數成員會先放著：訊息下面的**稍後再讀**列出這幾隻，等頻道安靜一分鐘或累積夠多，再跟後面的訊息一起讀。點某一隻的名字，可以叫它現在就讀。

規則可以在成員清單下面改，整個頻道一套，或單獨幫某隻生物設（**什麼時候讀…**）：

| 選項 | 什麼會讓它開始一輪 |
|---|---|
| **訊息所指的生物** | 點到它名字的訊息、回覆它的訊息、`@all` |
| **所有生物** | 每一則訊息，每個成員都算 |
| **只有被點名的** | 只有點到它名字；其他訊息等它下一輪再順便讀 |

整個 KT 的預設在設定 → **行為** → **頻道裡的訊息**；配方裡用 [`attention`](../reference/configuration.md#when-a-channel-message-is-read) 寫。

## 成員

右上角的按鈕打開聊天室的側欄。

<img class="when-light" src="../pictures/chat-room-decisions-light.webp#gh-light-mode-only" alt="聊天室的側欄：搜尋、一項決定、三個成員、誰立刻讀，以及新增生物" width="238">
<img class="when-dark" src="../pictures/chat-room-decisions-dark.webp#gh-dark-mode-only" alt="聊天室的側欄：搜尋、一項決定、三個成員、誰立刻讀，以及新增生物" width="238">

- **聽和寫**、**只聽**、**只寫**：在成員的選單裡切換，也能停掉那隻生物或把它移出去。移出去了可以復原。
- 這段對話裡還沒進聊天室的生物，點一下就加入。**新增生物…** 開一隻新的。
- 新成員會讀到之前還沒有人回的訊息。

輸入框旁的紅色方塊，一次停掉聊天室裡所有正在工作的生物。

## 決定和搜尋

- 在訊息的選單裡按**標記為決定**。生物也會標自己的。側欄的**決定**列出全部。
- **在 #… 裡找**：照內容或發話者找訊息，點了跳到那裡。

## 頻道放在聊天旁邊

按住 `Ctrl`（`Cmd`）點頻道，它會[開在目前對話旁邊](conversation.md#two-conversations-at-once)。在[關係圖](graph.md)上，頻道可以直接在圖裡打開。在 ktui 裡，它是其中一個[對話](ktui.md#several-creatures)。

## 延伸閱讀

- [生態瓶](terrariums.md)：頻道和交接線怎麼宣告。
- [頻道](../concepts/modules/channel.md)：頻道是什麼。
