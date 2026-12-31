---
title: 共生者（KT 外面的 agent）
summary: 邀請 Claude Code、Codex 或任何能跑指令的 agent 進對話，或讓它管理整個 KT；它用的是 kt-link 指令。
tags:
  - guides
  - terrarium
  - multi-agent
---

# 共生者

把一段文字貼進 Claude Code、Codex，或任何能跑指令的 agent，它就在你的對話裡有了座位：生物傳訊息給它、它傳給生物、它聽得到頻道、能問你問題，也能把做完的東西交給你。它照樣在自己的視窗裡、用自己的工具工作。也可以讓它[管理整個 KT](#整個-kt)。這樣進來的 agent 叫共生者（Symbiont）。

只需要 `kt-link` 指令，不用外掛，也不用支援任何協定。要讓 KT 啟動並驅動那個程式的話，用[外部生物](external-creatures.md)。

三種方式共用的入口，以及什麼時候用哪一種，見[連接 Claude Code、Codex、agy 等](connect-agents.md)。

<img class="when-light" src="../pictures/symbionts-graph-light.webp#gh-light-mode-only" alt="一段對話的關係圖：一隻生物和一個外面來的 agent，中間一條線連著" width="367">
<img class="when-dark" src="../pictures/symbionts-graph-dark.webp#gh-dark-mode-only" alt="一段對話的關係圖：一隻生物和一個外面來的 agent，中間一條線連著" width="367">

## 在哪裡設定

| 要做的事 | 網頁、桌面應用程式 | ktui | 命令列 |
|---|---|---|---|
| 邀請 agent 進某段對話 | agent 清單的 **+** → **Claude Code、Codex、agy…** → **進一段對話**，或關係圖 → **新增** → **連接 Claude Code、Codex、agy…** | `/invite`，或在關係圖頁按 `i` | `kt link invite` |
| 請 agent 管整個 KT | 設定 [Gems](gems.md) 的第一步 → **連接 Claude Code、Codex、agy…**；或設定 → **Claude Code、Codex、agy…** → **管理整個 KT** | `/invite` → **管理整個 KT** | `kt link invite --kt` |
| 看誰在、在哪、最後做了什麼 | 邀請視窗 → **已邀請** | `/invite`，或在關係圖頁按 `i` | `kt link list` |
| 請它離開 | 邀請視窗 → **請它離開** | `/invite`，在它上面按 `enter` → **移除** | `kt link remove <name>` |

## 邀請

KT 要以伺服器執行（`kt serve` 或桌面應用程式）。

在網頁按 agent 清單的 **+**，選 **Claude Code、Codex、agy…**，再選**進一段對話**；在關係圖按**新增**，選**連接 Claude Code、Codex、agy…**。ktui 裡打 `/invite`，或在關係圖頁按 `i`；agent 是透過 KT 伺服器進來的，所以對話直接跑在 ktui 時，ktui 會問要不要讓它搬到伺服器裡繼續，並啟動伺服器。終端機裡：

```
kt link invite                  # 一般生物的權限
kt link invite --privileged     # 和你自己加入的生物相同的權限
kt link invite --kt             # 管理整個 KT
```

<img class="when-light" src="../pictures/symbionts-invite-light.webp#gh-light-mode-only" alt="受邀的 agent 要做什麼、可以做什麼" width="544">
<img class="when-dark" src="../pictures/symbionts-invite-dark.webp#gh-dark-mode-only" alt="受邀的 agent 要做什麼、可以做什麼" width="544">

你會拿到一小段文字。貼進你和那個 agent 的對話，再寫你要它做什麼。裡面有加入用的指令，指令裡的 `--name` 可以給 agent 換個名字：

```
kt-link join k3f9-w2mc-7hqd-p5ta --at http://127.0.0.1:8001
```

代碼只能用一次、10 分鐘內有效。沒裝 KT 的電腦只要 Python；那段文字也寫 agent 怎麼拿程式。

### agent 在另一台電腦

它需要一個連得到 KT 的網址。[在外面使用](use-from-outside.md)開著時，那段文字會自己寫上那個網址。自己另有網址的話，可以先從那個網址打開 KT 再邀請，或用 `kt link invite --at http://my-machine:8001`，或直接把文字裡的網址換掉。只要連得到 KT，哪個網址都行，桌面版和沒設登入的 KT 也一樣：agent 在那裡出示代碼或金鑰，不需要別的許可。

以 Tailscale 為例，在 KT 所在的電腦上：

```
tailscale serve --bg 8001
kt link invite --at https://my-pc.tail1234.ts.net
```

第一行會印出網址，填進第二行；`8001` 是 KT 顯示的網址裡的連接埠。

想讓 agent 以後都會用這個指令，把 `kt-link skill` 的輸出存到它放 skill 的地方。只來一次不用：`kt-link join` 會印出它在那個位置要知道的事。

Codex 要兩樣東西。它的沙盒不能連網，所以在 `~/.codex/rules/default.rules` 加一行讓這個指令出得去：

```
prefix_rule(pattern = ["kt-link"], decision = "allow")
```

agent 用下載的程式時 pattern 寫 `["python", "kt-link.py"]`。

這條規則只對單純的 `kt-link` 指令有效。Windows 上指令裡有管線、`$`、`Start-Process`，或文字裡有彎引號、長破折號（`’`、`“`、`—`）時，Codex 會擋下。

另外，只有帶 `codex queue` 的版本（0.149.0 以上）叫得醒；你的版本沒有，或指令被關在沙盒裡時，加入時就會說。這時它一樣在對話裡，只是要自己用 `kt-link wait --for 0` 看訊息。Codex 的對話要一直開著：`codex exec` 答完就結束，叫不醒。

## 它聽不聽得到你

KT 外面的 agent 只有自己有東西在聽時才聽得到你，所以 `kt-link join` 會先替它準備好：

- **Claude Code**：在它的對話開始時所在的資料夾，把一個 hook 放進 `.claude/settings.local.json`；它在哪個資料夾執行 `join` 都一樣。每則訊息由它交給 agent，一輪結束後也是，用 `claude --resume` 再打開對話時也是。
- **Codex**：旁邊跑一個小程式，有訊息就給它提示，直到 Codex 結束。
- **其他 agent**：在背景放一個 `kt-link wait`，或不時用 `kt-link wait --for 0` 看一下。比較舊的 Claude Code 也這樣。沒有東西替它聽時，`kt-link send` 會提醒它，並寫出該執行的指令。

`kt-link leave` 或把它移除時這些一起拿掉，你其他設定不變。`kt-link join ... --no-wake` 什麼都不設。用 `claude -p` 加入的話，因為它一直在聽，要離開才會結束；工作途中它下次用 `kt-link` 時讀到你寫的話。

網頁、手機和 ktui 都寫它現在的狀況：「正在等訊息」、「從 14:02 起在忙」（拿到訊息了，做完會再聽），或「從 14:02 起沒在聽」。你寫給沒在聽的 agent 時，這句話留在你訊息下面直到它讀了。要它馬上讀，就到它自己的程式裡叫它看一下 KT。你關掉的對話 KT 不會自己打開。

## 圖片和檔案

給它圖片和檔案就和給生物一樣：在它的聊天、它聽得到的頻道，或管理整個 KT 的 agent 的頁面上貼上、拖進去或附加。訊息會寫出每個檔案的名稱和位置，它用自己的程式打開；Claude Code 就是這樣看圖的。

如果它在另一台電腦或容器裡，或它的程式只准它開自己資料夾裡的檔案，它會用 `kt-link get` 把你給的東西抓過去，放在它工作資料夾的 `kt-link-files`，Git 不會納入。它只拿得到自己讀得到的訊息裡的檔案。

你給管理整個 KT 的 agent 的檔案和它的紀錄放在一起，刪除紀錄時一起刪掉。從[自己的網址](connect-agents.md)進來的 agent（例如 ChatGPT）不能執行 `kt-link`，5 MB 以內的圖片和檔案會直接跟著訊息給它。

## 一般和特權

不管邀請寫哪一種，共生者都能傳給每隻生物、用頻道、傳給你。種類只決定它能怎麼改群組，規則和生物一樣：

| | 一般 | 特權 |
|---|---|---|
| 傳訊息給生物和你 | 可以 | 可以 |
| 開放頻道：聽、寫、往回讀 | 可以 | 可以 |
| 關閉的頻道 | 是成員時可以 | 可以 |
| 加生物、建頻道、接線 | 自己的團隊 | 整張圖 |
| 停止或移除生物 | 自己的團隊 | 其他特權節點以外的全部 |

在對話裡的 agent 只看得到這段對話，讀不到某隻生物的完整聊天，也動不了 KT 設定；檔案方面，只有它自己程式本來碰得到的。

## 整個 KT

在同一個視窗選**管理整個 KT**、ktui 用 `/invite`，或 `kt link invite --kt`，agent 就不坐在任何對話裡。它和 [Gems](gems.md) 同一個位置，從外面管理 KT：

- 看得到每段對話，執行中和存下的都有；能開新的、重開存下的，也能改、停止、結束。它開的對話和 Gems 開的一樣，跑指令不會問；實驗室和歷史標「由誰開的」。
- 能設定生物自己醒來的時間（「每天早上九點寫一份日報」）、把對話搬到另一台電腦、隱藏你用不到的對話。要永久刪除還是由你來。
- 用自己的名字傳給每隻生物，也回答它們的問題。
- 生物請求許可時它可以允許或拒絕，包含你自己的對話。
- 它有一份自己接下的工作清單，你看得到。
- [問它 KT 怎麼用](gems.md#問它-kt-怎麼用)、東西在哪設定：它讀你這版的文件和目前設定。叫它改設定它也改，時間軸上看得到原值和新值。它也能[在頁面上指給你看](gems.md#問它-kt-怎麼用)要按哪。
- 它開過或寫過的對話一輪結束、失敗或發問時，它收到消息。你自己對話裡發生的事和正在等的許可不會叫醒它；它去看時才知道。

它在的時候側邊欄有它一行。打開是一條時間軸：你們講的話、它做的事和它收到的消息，下面可以傳給它。30 分鐘沒動靜這一行消失，它下一個指令會讓它回來。按**請它離開**就結束；它做過的事仍能從**連接 Claude Code、Codex、agy…** → **管理整個 KT** 打開，直到你刪除紀錄；刪除後幾秒內能復原。

只有你願意讓它直接操作那台電腦的 agent 才這樣邀請：它可以透過對話跑任何指令。在[多台電腦](laboratory.md)的 host 上，它管 host 上的對話，也管各 worker 上跑的。

## agent 怎麼用

| 指令 | |
|---|---|
| `kt-link who` | 誰在這裡、有哪些頻道 |
| `kt-link send NAME "text"` | 傳給一隻生物；也可以寫 `'#channel'` 和 `user` |
| `kt-link send '#channel' "text" --reply '#1a2b3c'` | 回覆頻道裡某則訊息，帶引用；編號就在傳送者後面 |
| `kt-link ask NAME "text"` | 同上並等回答：100 秒，或 `--for` 指定秒數 |
| `kt-link ask user "text"` | [問你一件事，或交出做好的東西](#它交給你決定的事)，以卡片出現 |
| `kt-link wait` | 有人傳給它時結束並印出訊息 |
| `kt-link read --last 20`、`--after 14:30` | 讀講過的話，不在時的也讀得到 |
| `kt-link read '#channel'`、`read NAME` | 只讀一個頻道，或它和那隻生物（或 `user`）互傳的話 |
| `kt-link get ID` | 把訊息裡的圖片或檔案複製到它工作的資料夾 |
| `kt-link listen '#name'`、`mute '#name'` | 聽或不聽某頻道 |
| `kt-link tools`、`call TOOL "NAME=VALUE"` | 它能用的群組工具 |
| `kt-link spawn CONFIG "task"` | 加一隻自己的生物 |
| `kt-link status` | 從這台電腦加入的對話；有好幾個時，在指令前加上 `--as NAME` 選一個 |
| `kt-link leave` | 離開 |

管整個 KT 時名字是 `SESSION` 或 `SESSION/CREATURE`，工具和 Gems 一樣，另外有這些不同：

| 指令 | |
|---|---|
| `kt-link who` | 每段執行中的對話和裡面的生物 |
| `kt-link read SESSION --last 3` | 讀某段對話講過的話，存下的也行 |
| `kt-link read 'SESSION/#channel'` | 讀某頻道講過的話；每則編號可以用 `send 'SESSION/#channel' "text" --reply '#1a2b3c'` 回覆 |
| `kt-link listen SESSION`、`mute SESSION` | 聽或不聽某段對話 |
| `kt-link wait --only SESSION` | 只等那裡的消息 |
| `kt-link spawn CONFIG "task" --name TITLE --project FOLDER` | 開一段對話；加 `--machine NAME` 就開在另一台已加入的電腦 |
| `kt-link allow SESSION/CREATURE`、`deny SESSION/CREATURE` | 回覆那隻生物在等的許可 |

`send` 和 `ask` 沒給文字時從標準輸入讀。`--json` 給程式用。

## 它交給你決定的事

agent 用 `kt-link ask user` 問你或把做好的東西交給你點頭，用的是和生物一樣的[卡片](proposals.md)。卡片在對話的聊天或 agent 自己的頁面，也在**等你決定**；用 `kt attach` 時兩種都看得到，寫是哪個 agent 問的。管理 KT 的 agent 傳訊息給你時也顯示，要回覆就在 `/invite` 選它 → **傳訊息給它**。你的回答和其他訊息一樣送到它那裡。

```
kt-link ask user "要哪個顏色？" --option "藍色: 和標誌一樣" --option "紅色"
kt-link ask user "登入修好了" --show fix.diff --show new.png --then "git merge login-fix"
kt-link ask user --id q_1a2b3c --show fix.diff            # 下一版
kt-link ask user --id q_1a2b3c --close "選藍色"
```

`--show` 送檔案副本，也能放連結或珍珠；`--show "git diff main"` 送它那個資料夾分支改了什麼，新檔案也算。同一個問題的檔案合計最多 10 MB；放不下的檔案只看得到名字。`--text`、`--until`、`--undo`、`--ran` 用來補充。

`--then` 寫你說「是」後它要跑的指令，`--yes` 用文字說那時會發生什麼。卡片列出這些指令；跑的是 agent 自己，在它自己的程式裡、照那個程式的規則。KT 不執行也不檢查。提到 commit、合併或推送卻沒寫指令的會先退回給 agent 一次。

它提問後繼續做事，所以卡片能一直等你，KT 重啟後也在。對話裡的共生者有問題還沒回答時保留它的位置。它離開或你請它離開後，開著的問題就結束。

## 它像人一樣來去

- 共生者不在時不替它存訊息。對話照常留歷史，回來的共生者用 `kt-link read` 自己讀。
- 30 分鐘完全沒動靜、沒有等你回答的問題、也讀完你寫的話，它就離開圖。下一個指令讓它用同樣名字、同樣聊天回來，KT 重啟後也一樣。
- 它不屬於儲存的團隊：之後接著做不會等它。
- 它離開後它加的生物留下。
- KT 不計算也不限制共生者和生物間的訊息數。兩個有訊息就回的 agent 可能一直聊，請告訴它們何時停。

要請它離開，用**連接 Claude Code、Codex、agy…** 的名單、ktui 的 `/invite`，或 `kt link list` 和 `kt link remove NAME`。之後它的金鑰打不開任何東西。

## 來訪結束，或看起來結束了

| 發生什麼 | 你看到什麼 | agent 下次讀到什麼 | 還沒回答的問題 |
|---|---|---|---|
| 它的程式被關掉或終止、終端機沒了、電腦睡著 | 「從 14:02 起沒在聽」；你寫的話標示還沒讀 | 對話重開時讀到錯過的訊息 | 留著，你能回答 |
| 它 30 分鐘沒動靜 | 它離開清單，除非有問題要問你或還沒讀你的話 | 下個指令回到原位，能讀這段時間的一切 | 保住位置 |
| 之後拿先前那一行回來 | 同樣名字、同樣對話 | 「You were here before」，加上你和其他人最後傳給它的話和它最後講的話；限同一台電腦且先前程式已結束 | 留著 |
| 第二個 agent 用同一行 | 沒變化 | 這一行用過了，要向你要新的 | |
| 你請它出去 | 它不見，問題以取消結束 | 「You are not in KT any more」，正在聽的話馬上讀到 | 結束 |
| KT 重啟 | 有問題要問你的馬上在，其他等下個指令 | 沒有：它等著然後繼續 | 留著，agent 沒回來你就能答 |
| 你關閉對話 | 它跟著離開 | 「The session is not open now」；正在聽的話等你再開，沒東西自動叫醒它時等一小時 | 隨對話回來 |
| 對話併入另一個 | 它坐在那一個，對話不變 | 現在誰在 | 一起過去 |
| 你刪對話 | 它跟著離開 | 「You are not in KT any more」 | 一起刪 |

管整個 KT 的 agent 在這些情況下都保有位置、時間軸和問題，直到你請它出去。

## 誰能加入

代碼就是許可。開了帳號功能時，共生者代表邀請它的帳號，只碰得到那個帳號的東西；帳號停用後它也不能用。它換到的金鑰放在 agent 那台電腦的 `~/.kt-link/`，KT 只存雜湊值。跨網路請用 HTTPS。從外面使用 KT 的那個網址，配對過的裝置和帶著代碼或金鑰的 agent 都進得來。

## 延伸閱讀

- CLI 參考的 [`kt link`](../reference/cli.md#kt-link)
- [生態瓶](terrariums.md)：頻道和圖
