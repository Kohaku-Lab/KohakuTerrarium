---
title: 教學
summary: 一步一步帶你做，從什麼都沒有到一隻跑得起來的 agent。
tags:
  - tutorials
  - overview
---

# 教學

教學是認識 KohakuTerrarium 的一條路。每一篇挑一個功能，從頭到尾做一遍。一次讀一篇就好，邊讀邊把指令打一打。

使用指南回答「這件事怎麼做」，參考是拿來查的，核心概念說明為什麼設計成這樣。教學介在中間：實際做出一個東西，讓一個想法變得清楚。

## 順序

不知道從哪裡開始？看[從這裡開始](start-here.md)：直接使用、自己組一隻，或放進你的程式。

想自己組一隻生物，順便弄懂每個部分在做什麼：

1. [從零組一隻生物](creature-from-scratch.md)：從一個只有名字和說明的檔案開始，每次加一樣。
2. [行為該放在哪裡](thinking-in-modules.md)：哪些事可以讓模型決定，哪些事每次都一定要發生。
3. [第一個觸發器](first-trigger.md)：有新檔案時叫醒生物。

或是一次學一個功能：

1. [第一隻生物](first-creature.md)：安裝、登入、執行、接著做、改成自己的、加工具。一隻 agent 的整個流程走一遍。
2. [第一個生態瓶](first-terrarium.md)：用頻道把兩隻生物接起來，看訊息怎麼傳，也看看它有哪些事做不到。
3. [第一次從 Python 使用](first-python-embedding.md)：用 Python 腳本指揮一隻生物。agent 是程式裡的一個物件，不只是指令列工具。
4. [第一個自訂工具](first-custom-tool.md)：寫一個 `BaseTool` 子類別，寫進設定檔，讓模型呼叫它。
5. [第一個外掛](first-plugin.md)：在模組和模組之間加行為：一個往提示詞裡加內容，一個擋工具呼叫。
6. [第一個套件](first-package.md)：把一個工具、一個有設定的外掛和一隻生物放進一個資料夾，用 `kt install` 就能安裝。
7. [在 Studio 做第一個套件](first-package-in-studio.md)：在網頁上做一隻有自己工具的生物，再帶到另一台電腦。
8. [分享套件](sharing-a-package.md)：用 git 位址分給別人、發布下一版、上架到市集。

## 在伺服器上跑起來之後

[給你的主機加鎖](locking-down-your-host.md)：四個層級的驗證，從自己桌機上什麼都不用做，到 host token、管理員密碼和每個人的帳號。原理寫在[登入與 token](../guides/authentication.md)，不想看的話，這一篇照著複製貼上就好。

## 接下來看哪裡

- [做一隻生物](../guides/creatures.md)：生物的設定檔能寫什麼。
- [生態瓶](../guides/terrariums.md)：更複雜的接法。
- [自訂模組](../guides/custom-modules.md)：只寫一個工具不夠的時候。
- [外掛](../guides/plugins.md)：每一個 hook，以及什麼時候用哪個。
- [從 Python 使用](../guides/programmatic-usage.md)：完整的 Python 介面。
- [核心概念](../concepts/README.md)：這一切背後的想法。
