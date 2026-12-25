---
title: 共生者（KT 外面的 agent）
summary: 邀請 Claude Code、Codex 或任何能跑指令的 agent 進入工作階段，或讓它管理整個 KT；它用的是 kt-link 指令。
tags:
  - guides
  - terrarium
  - multi-agent
---

# 共生者

共生者（Symbiont）是在自己的程式裡執行的 agent（Claude Code、Codex，或任何能跑 shell 指令的 agent），
來拜訪你的一個工作階段，或[管理整個 KT](#整個-kt)。在圖和聊天裡，它是有自己名字的成員：生物可以寫給它，它可以寫給生物，你也可以寫給
兩邊。它不需要外掛，也不需要支援任何協定，只需要 `kt-link` 指令。

這和[外部生物](external-creatures.md)不同：外部生物由 KT 啟動並驅動另一個 harness；共生者則由你或別人
啟動，不歸 KT 管。

三種方式共用的入口，以及什麼時候用哪一種，見[連接 Claude Code、Codex、agy 等](connect-agents.md)。

## 在哪裡設定

| 要做的事 | 網頁、桌面應用程式 | ktui | 命令列 |
|---|---|---|---|
| 邀請 agent 進入一個工作階段 | agent 清單的 **+** → **Claude Code、Codex、agy…** → **進一個工作階段**，或關係圖 → **新增** → **連接 Claude Code、Codex、agy…** | `/invite`，或在關係圖頁按 `i` | `kt link invite` |
| 請 agent 來管理整個 KT | 設定 [Gems](gems.md) 的第一步 → **連接 Claude Code、Codex、agy…**；或設定 → **Claude Code、Codex、agy…** → **管理整個 KT** | `/invite` → **管理整個 KT** | `kt link invite --kt` |
| 看誰在、在哪裡、最後做了什麼 | 邀請視窗 → **已邀請** | `/invite`，或在關係圖頁按 `i` | `kt link list` |
| 請它離開 | 邀請視窗 → **請它離開** | `/invite`，在它上面按 `enter` → **移除** | `kt link remove <name>` |

## 邀請

KT 必須以伺服器執行（`kt serve` 或桌面 app）。

在網頁按 agent 清單的 **+**，選 **Claude Code、Codex、agy…**，再選**進一個工作階段**；在關係圖則按**新增**，選**連接 Claude Code、Codex、agy…**。在 ktui 輸入 `/invite`，或在關係圖頁按 `i`；agent 是透過 KT 伺服器進來的，所以工作階段直接在 ktui 裡執行時，ktui 會問要不要讓它在伺服器裡繼續，並啟動伺服器。或在終端機：

```
kt link invite                  # 一般生物的權限
kt link invite --privileged     # 和你自己加入的生物相同的權限
kt link invite --kt             # 管理整個 KT
```

你會得到一小段文字。把它貼進你和那個 agent 的對話，再寫上你要它做什麼。裡面有加入用的指令：

```
kt-link join k3f9-w2mc-7hqd-p5ta --at http://127.0.0.1:8001
```

代碼只能用一次，10 分鐘內有效。agent 在另一台機器時，要給它連得到的位址：
先用那個位址打開 KT 再邀請，或用 `kt link invite --at http://my-machine:8001`。沒有安裝 KT 的機器只需要
Python；那段文字也寫了 agent 怎麼取得程式。

想讓 agent 一直會用這個指令，把 `kt-link skill` 的輸出存到它放 skill 的地方。只來一次則不需要：
`kt-link join` 會印出它在那個位置要知道的事。

Codex 需要兩樣東西。它的沙盒不能連網，所以在 `~/.codex/rules/default.rules` 加一行，讓這個指令出去：

```
prefix_rule(pattern = ["kt-link"], decision = "allow")
```

agent 用的是下載的程式時，pattern 寫成 `["python", "kt-link.py"]`。

這條規則只對單純的 `kt-link` 指令有效。在 Windows 上，指令裡有管線、`$` 或 `Start-Process`，或文字裡有彎引號、長破折號（`’`、`“`、`—`）時，Codex 會擋下來。

另外，只有帶 `codex queue` 的版本（0.149.0 以上）叫得醒；你的版本沒有時，加入時就會說。
Codex 的工作階段要一直開著：`codex exec` 答完就結束，叫不醒。

## 它聽不聽得到你

KT 外面的 agent，只有自己有東西在聽時才聽得到你，所以 `kt-link join` 會先替它準備好：

- **Claude Code**：在它工作的資料夾的 `.claude/settings.local.json` 放一個 hook。每則訊息都由它交給 agent，一輪結束之後也是，用 `claude --resume` 再打開對話時也是。
- **Codex**：旁邊執行一個小程式，有訊息就給它一個提示，直到 Codex 結束。
- **其他 agent**：在背景放一個 `kt-link wait`，或不時用 `kt-link wait --for 0` 看一下。較舊的 Claude Code 也是這樣。

`kt-link leave` 或把它移除時，這些會一起拿掉，你其他的設定不變。`kt-link join ... --no-wake` 則什麼都不設。用 `claude -p` 加入的話，因為它一直在聽，要離開了才會結束；工作途中，它會在下一次用 `kt-link` 時讀到你寫的話。

網頁、手機和 ktui 都會寫它現在的狀況：「正在等訊息」、「從 14:02 起在忙」（拿到了訊息，做完會再聽），或「從 14:02 起沒在聽」。你寫給沒在聽的 agent 時，這句話會留在你的訊息下面，直到它讀了為止。想讓它馬上讀，就到它自己的程式裡叫它看一下 KT。你關掉的對話，KT 不會自己打開。

## 一般與特權

不管邀請寫的是哪一種，共生者都能寫給每隻生物、使用頻道、寫給你。種類只決定它能怎麼改動群組，規則和生物相同：

| | 一般 | 特權 |
|---|---|---|
| 傳訊息給生物和你 | 可以 | 可以 |
| 開放頻道：聽、寫、往回讀 | 可以 | 可以 |
| 關閉的頻道 | 是成員時可以 | 可以 |
| 加入生物、建立頻道、接線 | 自己的團隊 | 整張圖 |
| 停止或移除生物 | 自己的團隊 | 其他特權節點以外的全部 |

在工作階段裡的 agent 只看得到這個工作階段，不能讀某隻生物的完整聊天，也不能動 KT 的設定；檔案方面，只有它自己的程式原本就碰得到的。

## 整個 KT

在同一個視窗選**管理整個 KT**、在 ktui 用 `/invite`，或用 `kt link invite --kt`，agent 就不坐在任何工作階段裡。它和
[Gems](gems.md) 的位置相同，從外面管理 KT：

- 它看得到每個工作階段，執行中和已儲存的都有；可以開新的、重新打開已儲存的，也可以改動、停止和結束它們。它開的
  工作階段和 Gems 開的一樣，執行指令時不會問；實驗室和歷史裡會標「由誰開的」。
- 它可以設定生物自己醒來的時間（「每天早上九點寫一份日報」）、把工作階段搬到另一台機器，也可以隱藏你用不到的工作階段。
  要永久刪除，還是由你來做。
- 它用自己的名字寫給每隻生物，也回答它們的問題。
- 生物請求許可時，它可以允許或拒絕，你自己的工作階段也包括在內。
- 它有一份自己接下的工作清單，你看得到。
- [問它 KT 怎麼用](gems.md#問它-kt-怎麼用)、東西在哪裡設定：它會讀你這個版本的文件，以及目前的設定。你叫它改設定，它也會改，
  時間線上看得到原本的值和新的值。它也能[在頁面上指給你看](gems.md#問它-kt-怎麼用)要按哪裡。
- 它開過或寫過的工作階段結束一輪、失敗或提問時，它會收到消息。你自己的工作階段裡發生的事，以及正在等的許可請求，
  都不會叫醒它；它去看的時候才會知道。

它在的時候，側邊欄有它的一行。打開後是一條時間線：你們說的話、它做的事和它收到的消息，下面可以寫給它。30
分鐘沒有動靜，這一行就會消失，它的下一個指令會讓它回來。按**請它離開**就結束；它做過的事仍可從**連接 Claude Code、Codex、agy…** → **管理整個 KT** 裡打開，直到你刪除紀錄；刪除後幾秒內可以復原。

只有你願意讓它直接操作那台電腦的 agent，才這樣邀請：它可以透過工作階段執行任何指令。在 [使用多台機器](laboratory.md) 的 host 上，它管理 host 上的工作階段，也管理在各 worker 上執行的。

## agent 怎麼用

| 指令 | |
|---|---|
| `kt-link who` | 誰在這裡、有哪些頻道 |
| `kt-link send NAME "text"` | 寫給一隻生物；也可以寫 `'#channel'` 和 `user` |
| `kt-link send '#channel' "text" --reply '#1a2b3c'` | 回覆頻道裡的某一則訊息，會帶上引用；編號就在傳送者後面 |
| `kt-link ask NAME "text"` | 同上，並等它回答：100 秒，或 `--for` 指定的秒數 |
| `kt-link ask user "text"` | [問你一件事，或交出做好的東西](#它交給你決定的事)，以卡片出現 |
| `kt-link wait` | 有人寫給它時結束，並印出訊息 |
| `kt-link read --last 20`、`--after 14:30` | 讀說過的話，不在時的也讀得到 |
| `kt-link listen '#name'`、`mute '#name'` | 聽或不聽某個頻道 |
| `kt-link tools`、`call TOOL "NAME=VALUE"` | 它能用的群組工具 |
| `kt-link spawn CONFIG "task"` | 加入一隻自己的生物 |
| `kt-link status` | 從這台電腦加入的工作階段；有好幾個時，在指令前加上 `--as NAME` 選一個 |
| `kt-link leave` | 離開 |

管理整個 KT 時，名字是 `SESSION` 或 `SESSION/CREATURE`，工具和 Gems 的相同，另外有這些不同：

| 指令 | |
|---|---|
| `kt-link who` | 每個執行中的工作階段和裡面的生物 |
| `kt-link read SESSION --last 3` | 讀某個工作階段說過的話，已儲存的也可以 |
| `kt-link read 'SESSION/#channel'` | 讀某個頻道說過的話；每則的編號可以用 `send 'SESSION/#channel' "text" --reply '#1a2b3c'` 回覆 |
| `kt-link listen SESSION`、`mute SESSION` | 聽或不聽某個工作階段 |
| `kt-link wait --only SESSION` | 只等那裡的消息 |
| `kt-link spawn CONFIG "task" --name TITLE --project FOLDER` | 開一個工作階段；加上 `--machine NAME` 就開在另一台已加入的機器上 |
| `kt-link allow SESSION/CREATURE`、`deny SESSION/CREATURE` | 回覆那隻生物正在等的許可 |

`send` 和 `ask` 沒有給文字時會從標準輸入讀。`--json` 輸出給程式用。

## 它交給你決定的事

agent 用 `kt-link ask user` 問你，或把做好的東西交給你點頭，用的是和生物相同的[卡片](proposals.md)。卡片在工作階段的聊天或
agent 自己的頁面上，也在**等你決定**裡；用 `kt attach` 時兩種都看得到，上面寫著是哪個 agent 問的；管理 KT 的 agent 寫訊息給你時也會顯示，要回覆就在 `/invite` 選它 → **寫訊息給它**。你的回答和其他訊息一樣送到它那裡。

```
kt-link ask user "要哪個顏色？" --option "藍色: 和標誌一樣" --option "紅色"
kt-link ask user "登入修好了" --show fix.diff --show new.png --then "git merge login-fix"
kt-link ask user --id q_1a2b3c --show fix.diff            # 下一版
kt-link ask user --id q_1a2b3c --close "選藍色"
```

`--show` 會送出檔案的複本，也可以放連結或珍珠；`--show "git diff main"` 會送出它那個資料夾的分支改了什麼，新檔案也算在內。同一個問題的檔案合計最多 10 MB；放不下的檔案只看得到名字。
`--text`、`--until`、`--undo`、`--ran` 用來補充說明。

`--then` 寫明你說「是」之後它要執行的指令，`--yes` 用文字說明那時會發生什麼事。卡片會列出這些指令；執行的是 agent 自己，在它
自己的程式裡，照那個程式的規則。KT 不執行也不檢查。提到 commit、合併或推送卻沒寫指令的東西，會先退回給 agent 一次。

它提問之後會繼續做事，所以卡片可以一直等你，KT 重新啟動後也還在。工作階段裡的共生者有問題還沒得到回答時，會保留它的位置。
它離開或你請它離開後，還開著的問題就結束。

## 它像人一樣來去

- 共生者不在時，不會替它存訊息。工作階段照常保留歷史，回來的共生者用 `kt-link read` 自己讀。
- 30 分鐘完全沒有動靜，沒有等你回答的問題，也讀完了你寫的話，它就離開圖。它的下一個指令會讓它以同樣的名字、同樣的聊天回來，KT 重新啟動後也一樣。
- 它不屬於儲存的團隊：恢復工作階段時不會等它。
- 它離開後，它加入的生物會留下。
- KT 不計算也不限制共生者和生物之間的訊息數。兩個有訊息就回的 agent 可能會一直聊下去，請告訴它們何時停。

要請它離開，用**連接 Claude Code、Codex、agy…**裡的名單、ktui 的 `/invite`，或 `kt link list` 和 `kt link remove NAME`。之後它的金鑰就打不開任何東西。

## 來訪結束，或看起來結束了

| 發生什麼 | 你看到什麼 | agent 下一次讀到什麼 | 還沒回答的問題 |
|---|---|---|---|
| 它的程式被關掉或終止、終端機沒了、電腦睡著 | 「從 14:02 起沒在聽」；你寫的話會標示還沒被讀 | 對話重新打開時，讀到錯過的訊息 | 留著，你可以回答 |
| 它 30 分鐘沒有動靜 | 它離開清單，除非它有問題要問你，或還沒讀你寫的話 | 下一個指令會讓它回到原位，並能讀到這段時間的一切 | 保住它的位置 |
| 它之後拿著先前那一行回來 | 同樣的名字、同樣的對話 | 「You were here before」，加上你和其他人最後寫給它的話與它自己最後說的話；限同一台電腦，而且先前的程式已經結束 | 留著 |
| 第二個 agent 用了同一行 | 沒有變化 | 這一行已經用過，要向你要新的 | |
| 你把它請出去 | 它不見了，它的問題以取消結束 | 「You are not in KT any more」，正在聽的話會立刻讀到 | 結束 |
| KT 重新啟動 | 有問題要問你的馬上就在，其他的等下一個指令 | 沒有：它等著，然後繼續 | 留著，agent 還沒回來你就能回答 |
| 你關閉工作階段 | 它跟著工作階段離開 | 「The session is not open now」；正在聽的話會等你再打開，沒有東西會自動叫醒它時等一小時 | 隨工作階段一起回來 |
| 工作階段併入另一個 | 它坐在那一個裡，對話不變 | 現在有誰在 | 一起過去 |
| 你刪除工作階段 | 它跟著工作階段離開 | 「You are not in KT any more」 | 一起刪除 |

管理整個 KT 的 agent 在這些情況下都保有它的位置、時間軸和問題，直到你把它請出去。

## 誰能加入

代碼就是許可。開啟帳號功能時，共生者代表邀請它的帳號，只碰得到該帳號的東西；帳號停用後它也不能用。
它換到的金鑰放在 agent 那台機器的 `~/.kt-link/`，KT 只存雜湊值。跨網路時請用 HTTPS。從外面使用 KT 的那個網址只讓配對過的裝置進來，所以 agent 不能從那裡加入。

## 延伸閱讀

- CLI 參考中的 [`kt link`](../reference/cli.md#kt-link)
- [生態瓶](terrariums.md)：頻道與圖
