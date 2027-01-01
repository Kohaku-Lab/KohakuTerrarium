---
title: 什麼在等使用者
summary: 每一個「有問題沒回答」的標記都讀同一份狀態：各處何時出現、何時消失。
tags:
  - dev
  - attention
---

# 什麼在等使用者

生物在呼叫工具之前會先問你，會用 `ask` 工具提問，也可能有一個停下來、等你決定的 Drive，或有一輪被 KT 重新啟動打斷、又不會自己接著做。很多地方會顯示這件事。它們都讀同一份狀態，所以在一處回答，其他各處也會清掉。

## 狀態

1. **狀態在生物那裡。** `WidgetService.open_asks()` 有它停下來等的所有 id，`QuestionDesk.listed` 有每一個還沒回答的問題，包括生物自己繼續往下做的那些。問題也在這裡結束：在任何地方回答、被收回或換成新版本、時間到了、「所有對話都不再問」放行，或者生物沒了。
2. **引擎會說出來。** `Creature._turn_changed` 比較所有未回答的 id，每次變化都是一個 `CREATURE_TURN` 事件。`SessionNews`（`studio/node/sessions/news.py`）從伺服器自己的 process、節點 process 和每一台工作電腦聽到它，電腦離開或回來時也會聽到。
3. **伺服器有一份清單。** `GET /api/sessions/open` 為每個對話給出 `waiting`、`asks`、`questions`、`stopped_drives`、`cut_off`，以及總數 `to_decide`。KT 外面的 agent 不在任何對話裡問的，在 `GET /api/symbionts`。一個問題在各處的 id 都一樣。
4. **`/ws/changes` 說它變了**（`open_sessions`、`symbionts`），一秒最多兩次。沒有引擎事件的（共生者的問題、在睡著的對話裡回絕的問題）用 `tell_asked(service)` 說。為離線電腦保存的回答，或把它收回，另外以 `held` 這一類說出：打開著的聊天會重新讀取保存著的內容。

`to_decide` 只在一處計算：`studio/persistence/listed/waiting.py`。`kt` 的清單和 `/resume` 顯示這台電腦上的伺服器給的數字；沒有伺服器列出的對話，則按檔案來算（`to_decide_in_files`）。

client 聽到了才讀清單；只有連不上時，才按自己的節拍讀。

## 各處

網頁上全部讀 `useWaiting()`（`features/waiting/useWaiting.js`）：伺服器的清單，加上這個頁面正在跟隨的聊天裡的問題，後者取代清單裡的那幾列。在這裡回答，馬上就算數。

側欄、浮標、標題和圖示數的是**別處**的：讓畫面上的對話停下來的問題，就在那裡問，使用者在這個視窗時不算進去。對話在畫面上，指的是它的分頁開著，或者一個顯示它的對話的頁面用 `useShowsSession`（`features/waiting/shownBeside.js`）說了出來；Studio 的飼育員、試用和比較的左右兩邊都是這樣。這種對話的那一列會帶到 Studio 裡那個生物的頁面。

Studio 的對話以它所做的生物稱呼，不叫飼育員：伺服器把名字寫進那一列的 `called`（`{"keeper": "tea-friend"}`）和 `title`（`api/routes/persistence/lists/kept.py` 的 `call_by_creature`），生物還沒有名字時用願望的第一行。`who` 和 `creature` 仍是對話裡的名稱；畫面各處顯示 `shownWho(item)`，通知用 `Item.called`。

比較的兩邊名字相同，所以它們的列另有 `generation`（`{"id", "at", "by", "why", "now"}`），各處都寫明是哪一代在問，寫法和比較的頁面一樣：「現在 · 緣由」或「13:25 · 緣由」（`generationText`、`Item.side`，ktui 是 `generation_line`）。ktui 就在使用者所在的地方問 Studio 的問題，再把回答送到那段對話；沒有在執行的飼育員或試用由 `raising.load_saved` 載入，Studio 給它的東西都在。停下來的 Drive 到它的對話裡決定。

| 位置 | 讀什麼 | 何時出現 | 何時消失 |
|---|---|---|---|
| 聊天裡的卡片 | 聊天的 socket：`widget`、`widget_close` | 提問時；重新載入後從記錄的事件來 | 留著，並寫明是怎麼結束的 |
| 輸入框上方的停靠列、生物條、手機輸入框的資料夾 | `useWaiting` | 有問題而卡片不在畫面上時 | 問題結束時 |
| 側欄、浮標、首頁、歷史、分頁、手機上的清單 | `useWaiting` | 任何對話，包括睡著的 | 問題結束時 |
| 圖（卡片、群組、頂上的按鈕）和實驗室 | `useWaiting`，經過 `features/graph/store/live.js` | 生物停下來等的時候 | 問題結束時 |
| 頁面的標題和圖示、系統匣、VS Code 狀態列 | `useWaiting().count` | 問題不在使用者眼前的畫面上時 | 問題結束時 |
| 頁面的通知 | `useWaiting`，經過 `features/waiting/notices.js` | 使用者不在頁面上時，每個問題一次；斷線後隨歷史紀錄到來的也算 | 問題結束或被打開時 |
| 網頁推播（KT 關著） | 同一份清單，`api/push/watch.py` | 那台裝置上沒有頁面在最前面時 | 問題結束 2 秒後，一則訊息把它收走 |
| Android App 的通知 | 同一份清單，`api/push/`：訊息帶 `ask`，裡面是選項和回答要送到哪裡 | 和 Web push 一樣；手機上的 KT 直接呼叫，`api/push/in_app.py` | 一樣；在通知上的回答送到 `POST /api/sessions/saved/{name}/questions/{id}/answer`，睡著的對話會被叫醒。先到的回答算數，後到的得到 `over` |
| Android App 的小工具 | `GET /api/push/now` | 每次有通知時，以及每半小時 | 下次讀取時 |
| ktui：卡片和佇列 | 聊天的 socket；`kt run` 時是引擎本身 | 提問時 | 問題結束時；那一行寫明是怎麼結束的 |
| ktui：其他對話、標題 | 同一份清單，`terminal/ktui/asked/` | 連到伺服器的 ktui；Gems 自己留著的在它自己的清單裡 | 問題結束時 |
| `kt gems` | 呼叫時讀 `gems/view.py::questions` | Gems 的問題還沒回答時 | 問題結束時 |
| 帶著問題的 Gems 結果：響鈴、Discord、Telegram | `Results`，每則都有它的問題的 id | 可以響的時候 | 問題結束就算看過；還沒響的不再送出。聊天軟體裡的訊息會留著，和其他訊息一樣 |
| KT 外面的 agent（`kt-link`、`kt mcp-serve`） | 呼叫時讀引擎裡的 `open_questions_of` | 它查看或等消息時 | 回答晚了會被告知問題已經結束 |
| Studio 試用的左右兩邊 | 試用的引擎，看得見時每 2 秒 | 生物停下來等的時候 | 問題結束時 |

## 按下去算的是看到的那一題

回答之後那張卡片會離開，下一張可能正好落在同一個位置。所以問題的按鍵要在原地待滿 `SETTLE_MS`（450 毫秒，
`state/waiting/useSettledTap.js`）才接受按下：比連按兩下久，比有意按的兩下之間短。按鍵剛出現、被別的東西推開一個按鍵的高度，或有別的問題離開時，
重新計時；使用者自己捲動不算，只是回答了一題也不算。這段時間按鍵看起來比較淡，一直按著的鍵也只回答一次。有這種按鍵的卡片、
面板和列都用 `useSettledTap(el)`：`el` 是按鍵的 ref，`guard(fn)` 送出回答，`ready` 決定外觀。

## 狀態的界限

- **藏起來的頁面**只有在自己外面還顯示著什麼（標題、圖示、系統匣、通知）時才留著連線，而且只聽上面兩份清單（`platform/ws/serverChanges/feed.js` 的 `hearHidden`）。伺服器有消息時為它讀，沒有時每 32 秒讀一次。手機會讓藏起來的頁面睡著，由網頁推播代替。
- **離線的電腦**沒有引擎可問，所以它的問題從對話的副本裡讀（`studio/attach/asked_away.py`），並以 `away_at` 寫明電腦。它們和別的一樣列出、計數、通知，每一處都會說明電腦回來時才聽到回答。回答由主機保存（`studio/attach/held_inputs.py`）；從那時起這個問題不再等誰，收回回答後又會出現。將被停止的、已在別的電腦上繼續的，什麼都不問。
- **停止的對話**保留它還沒回答的問題，回答會把對話帶回來。被移除的生物會把它的問題一起帶走。
- **節點行程睡著或正在啟動的帳號**（`OwnDirectory.is_current` 為 false），清單按對話的檔案來寫（`api/routes/persistence/lists/without_process.py`），所以這期間回絕的問題不會再列出來。
- **KT 重新啟動之後**，`ask` 的未回答問題會從對話裡回來。許可屬於被中斷的那次呼叫，跟著它一起沒了。
- 「**所有對話都不再問**」在一個 process 裡選了，節點 process 一秒內會跟上（`studio/node/process.py`），每台工作電腦也是（`studio/sessions/cluster/host_settings.py`）。

- **被重新啟動中斷的輪次**（當掉、更新、節點 process 結束），只有 KT 不會自己接著做時才算在等。KT 收到通知才結束的，會自己接著做，當掉之後一律不會（`studio/sessions/live/run_classes.py` 的 `left_in_order`）。Drive 開的那一輪被打斷時，要確定 Drive 不會自己把這件工作再交給生物，才算在等。`cut_off` 每次重新啟動一筆，`{id, creatures, at, crashed, unexpected}`：一個團隊是一列，`id` 指的是那次重新啟動，所以在每個對話裡都一樣。`crashed` 表示只有節點 process 結束了，伺服器還在；伺服器當下就記在 live 清單裡（`studio/sessions/live/after_start.py` 的 `crashed`），每一處於是寫「執行生物的 process 結束了」，而不是「KT 重新啟動了」。`unexpected` 表示整個 KT 沒有收到通知就結束了，寫的是「KT 意外結束時中斷」。通知按 id 來：一次重新啟動一則，寫明有幾個對話。`POST /api/sessions/{session_id}/go-on` 讓它們全部接著做，被生出來的先於等它的。接著做了、有了下一則訊息或生物被停止時就結束。檔案裡的執行記錄保存著它（`session/run_state.py` 的 `cut_by`），所以睡著的對話也還有；哪些算數由 `studio/persistence/listed/waiting.py` 決定。手動關閉的對話，在重新打開之前不算在等；使用者再打開它，或 KT 重新載入它（別處來的對話按「全部使用」）之後，就照舊算在等，`id` 也不變。KT 結束時沒開著的對話，以及 Studio 和 Gems 保管的對話，都不算。

## 新的位置

網頁上讀 `useWaiting()`，其他地方讀開著的對話的清單。不要從輪的狀態自己數，也不要開計時器。在引擎之外問使用者的，在開始和結束時都要呼叫 `tell_asked`。
