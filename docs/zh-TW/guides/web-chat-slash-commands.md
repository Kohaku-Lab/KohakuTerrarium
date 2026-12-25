---
title: 網頁聊天的 slash 指令
summary: 網頁聊天裡的指令和 skill：/ 選單、打指令會怎樣、/goal 和 /btw。
tags:
  - guides
  - chat
  - commands
---

# 網頁聊天的 slash 指令

在空的網頁聊天輸入框打 `/`，打開目前這隻生物的指令和 skill 選單。繼續打字用名稱篩選；上下鍵移動，Enter 或 Tab 選取，Esc 關閉，也可以直接點。

選單分組列出這隻生物全部的指令和啟用中的 skill，你最常用的五個排最前。選不需要參數的指令直接執行；能帶參數的寫進輸入框讓你接著打。列尾有箭頭的改為打開頁面或控制項：`/model` 開模型選單，`/status` 開狀態頁。Tab 只寫入名稱。

指令和 skill 撞名或撞別名時以指令為準。

打的指令透過指令 API 執行，權限跟目前登入的使用者一樣，結果或錯誤顯示在聊天裡你打的那行下面，模型看不到。`/clear` 這類要確認的指令會先跳確認框。`/exit` 和 `/settings` 是給終端機的；在網頁聊天裡它們只告訴你該怎麼做，對話繼續。

`/btw QUESTION` 也走指令路徑：它開一段知道目前 context 的順便問，不會送出主對話的一輪。問題和答案都不會變成主對話的模型輸入。用 `/btw --open`、`/btw --continue QUESTION`、`/btw --stop` 重新打開、接著問或停掉；被費用上限停下時 `/btw --more` 放寬上限並接著回答。順便問不顯示它繼承的主對話前文。設定 `fork_enabled: false` 時 `/btw` 停用。見 [sub-agent](sub-agents.md#fork-和-btw)。

選 skill 會插入 `/<skill>`。送出後用那個 skill 的說明加你給的參數開一輪；聊天顯示你打的那一行，說明收在下面。停用的 skill 會拒絕並提示。`/` 開頭但不是指令或 skill 的文字（例如路徑）原樣送給模型。複製對話的 `/fork` 和 `/btw` 是兩回事。

指令和 skill 清單按對話分頁短暫快取，過期後重抓。切換對話或分頁後，舊的回應不會套到新的輸入框。

指令用介面語言回答，選單的描述也是。內建指令和內建外掛的指令（例如 `/goal`）都適用；底層的錯誤細節、id 和狀態值照原樣。套件、builder 或其他外掛的指令不翻譯，就算和內建指令同名。skill 的描述來自 `SKILL.md` front matter 裡選填的 `description_i18n` 對照表（見[生物](creatures.md#skill-的按語言描述)）；選單照目前語言挑，沒有就退回 `description`。切換介面語言時開著的選單立刻更新、不用重抓清單：快取裡已經有所有語言。清單裡的指令和 skill 用 `description_i18n` 帶各語言描述。

## 在關係圖裡切換模型

在**關係圖**點一隻生物，它在原地打開，有**聊天**和**詳情**。點**詳情**裡的模型，或輸入框下的模型，打開和聊天一樣的模型選單。選好模型和變體按**切換**。只換這隻；**取消**照舊。

## API

- `GET /api/sessions/{session_id}/creatures/{creature_id}/command-inventory`
- `POST /api/sessions/{session_id}/creatures/{creature_id}/command`
