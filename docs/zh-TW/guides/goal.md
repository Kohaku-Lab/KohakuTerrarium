---
title: 目標，以及自己會繼續做的工作
summary: "給生物一個目標，它就一輪接一輪做到達成：/goal、額度、誰決定算完成、停下和繼續。也講 /persistent、定時叫醒，以及什麼時候用哪一個。"
tags:
  - guides
  - goal
  - drive
---

# 目標，以及自己會繼續做的工作

在任何一隻生物的聊天打這一行，它就自己一輪接一輪做下去，直到它認為目標達成：

```text
/goal make every test in this folder pass
```

這段時間你可以離開。它交給幫手的工作會等回來，碰到你設的額度就停，停下來的時候說明原因。

## 什麼時候用哪一個

| 你想要 | 用 | 誰決定下一步什麼時候做 |
|---|---|---|
| 有終點的工作：「做到每個測試都過」 | [`/goal`](#goal) | 每一輪做完就接下一輪，直到達成目標 |
| 沒有明確終點、要等很久的工作：「盯著這次訓練」 | [`/persistent`](#persistent) | 生物自己定下次什麼時候醒 |
| 固定時間做同一件事，或有事發生時做：「每個上班日九點」 | [叫醒生物的時間](creatures.md#定時提醒) | 時鐘，或你的手機 |
| 有個傢伙照看你所有的對話和專案 | [Gems](gems.md) | 它自己每天醒來 |

## 在哪裡設定

| 要做的事 | 網頁、桌面應用程式 | ktui | 命令列、檔案 |
|---|---|---|---|
| 這個 KT 准不准有目標的 Drive | 設定 → **行為** → **進階** → **Drive** → `goal` | | `kt config drive set registration:goal off` |
| 拿掉某隻生物的 `/goal` | 在它的聊天打 `/plugin disable goal` | 相同 | 生物設定的 `plugins:` |
| 開始一個 Drive | 在聊天打 `/goal <objective>`，或 **Drive** → **新增 Drive** | `/goal <objective>`，或在工作頁（`alt+3`）按 `n` | |
| 暫停、修改、結束 | **Drive** | 工作 | `kt drive` |
| 讓停住的 Drive 繼續，或算它完成 | 聊天結尾、**等你決定**和它自己頁面上的卡片 | 工作 → **需要你** | |

## `/goal`

在 `/goal` 後面寫一句話就開始了，網頁、桌面應用程式、ktui、`kt run` 和你自己的 `Terrarium` 裡都能用，什麼都不用設定。它做出來的東西叫 **Drive**：這件工作的紀錄，有目標、狀態和歷史，在對話的 **Drive** 面板或 ktui 的工作頁看得到、改得了。

同一行或 **新增 Drive** 表單裡還能多講幾件事：

- **怎樣算達成**，以及什麼事不准發生：寫在表單裡，或在那一行裡寫成 `criteria=a;b`，放在句子前面，每個是一個詞。
- **額度**：輪數、工具呼叫和時間，在表單裡填。要限制花費就用 [`cost_budget`](../reference/builtin-plugins.md#budget)，它算的是整個團隊。
- **誰決定算完成**：生物自己（平常是這樣）、你，或一個要看證據的檢查；見[下面](#誰決定算完成了)。

按**停止**會停到你下次傳訊息為止，`/goal pause` 停到你讓它繼續為止。

## `/persistent`

`/persistent on` 替某一隻生物打開一種模式：它一直盯著手上的任務，直到它說做完了，下次什麼時候醒由它自己定，例如「40 分鐘後看一下 loss」。每次醒來它會讀到現在時間、這件事做了多久、還有什麼在跑，所以卡住的東西它看得出來。時間和輪數都沒有上限。

<img class="when-light" src="../pictures/goal-persistent-light.webp#gh-light-mode-only" alt="一隻負責盯著網站的生物看了一下，自己定好下次什麼時候再看" width="412">
<img class="when-dark" src="../pictures/goal-persistent-dark.webp#gh-dark-mode-only" alt="一隻負責盯著網站的生物看了一下，自己定好下次什麼時候再看" width="412">

- 背景有工作在跑、它又沒定下次時間時，每 30 分鐘叫醒它一次。
- 一輪結束、已經沒有東西可以等時，會問它一次任務做完了沒。
- 按停止會暫停到你下次傳訊息為止。
- `/persistent` 看排了什麼，`/persistent off` 關掉這個模式。

細節看[外掛參考](../reference/builtin-plugins.md#persistent)。

## 做不出進展的時候

用 `continue_when_ready` 時，一輪結束下一輪就開始。一輪裡除了 Drive 的工具什麼都沒跑，話又不到 1000 字，就算沒有進展。連續兩輪這樣，Drive 等一分鐘才開下一輪，再來兩分鐘、四分鐘，最長一小時。網頁上看得到它什麼時候繼續。生物因為別的事得到一輪（例如你傳訊息或計時器到了）、你改了或叫醒了這個 Drive，它馬上繼續；只要有一輪做出事情，就不用再等。

## 在等別人的時候

生物結束這一輪時，如果它開的生物還在忙，或它自己的背景工作還在跑，Drive 不再給它下一輪。其中一個傳訊息給它、做完或失敗時，它就繼續；最晚等到全部都停下來。別台電腦上的生物也一樣，那台電腦離線的話算還在忙。只在背景等人連線的伺服器不用等。你隨時可以自己給 Drive 一輪。

這段時間每個清單寫它在等什麼，取代「進行中」，前面有正在工作的記號：「正在等：scout、writer」、「正在等：1 個指令」，超過三個就寫「scout、writer，另外 2 個」。狀態本身仍是 `active`。

## 額度

額度算的是 Drive 自己開的那幾輪裡的輪數、工具呼叫和秒數。任何一項用完，Drive 停下來問你；只有某個人把它完成，它才算完成。每個頁面都把它標成**停住了**，寫出什麼用完了（「已用 40 / 40 次」）和它最後一輪說的最後一行。它一直等你，重開 KT 之後也一樣，直到你再給它一些（已經填好同樣的數量）或算它完成。生物自己說卡住或說做完了的 Drive，也用同樣的方式等你；你自己標成卡住的不會等你。只是因為沒進展而等比較久的，標成**休息中**，附上繼續的時間。

生物自己或它上面某隻生物的金額上限也會讓 Drive 停住（[`cost_budget`](../reference/builtin-plugins.md#budget)）。上限還沒放寬時它得不到下一輪，寫「已達 $5.00 的金額上限，已用了 $5.10」；一准它多花，不管是用那裡的按鈕、聊天裡的按鈕還是生物的設定，它就自己繼續。

程式可以用 `POST /api/sessions/{session_id}/drives/{drive_id}/go-on` 再給它一些，用 `/finish` 結束它（[所有 route](../reference/http-routes.md)）。

## 停下、暫停和繼續

按**停止**會暫停那隻生物所有會自己做下去的 Drive（`paused`，原因是 `user_interrupted`），不管你停掉的那一輪是 Drive 的、是回你話的，還是當時 Drive 正在休息。

暫停一直維持到你回來。你下次傳訊息給那隻生物（或編輯、重新產生）時，Drive 在那一輪之後恢復、重新送給它，所以停掉一次回答不會讓 Drive 悄悄結束。想讓它一直停著，用 `/goal pause` 自己暫停：你的下一則訊息不會解除這種暫停。Drive 開的每一輪，開頭在對話裡都有標記。

暫停、卡住或取消的 Drive，不管是誰停的，你、負責它的生物、團隊裡在它上面的生物和特權生物都能讓它再跑起來。Drive 那一列寫是誰、什麼時候做的，歷史裡每個變更都留著，你隨時可以再暫停。生物把你停掉的 Drive 重新跑起來時，聊天裡出現一張卡片告訴你，並請它說明原因。

重開 KT 之後，進行中的 Drive 會繼續。生物會被告知上一次嘗試可能已經做了一些事，重做某一步之前先看看現在的狀態。會影響外部世界的工具（例如付款），應該拿這一輪的 `delivery_id` 當自己的 key，避免做兩次：投遞是[至少一次](../concepts/multi-agent/drive.md#送達至少一次邏輯上去重)。

## 誰決定算完成了

那一行裡的 `policy=`，或 Drive 的 `completion_policy`，決定由誰把它完成：

- **`self_propose`**（預設）：生物判斷目標達成時，自己把 Drive 完成。
- **`user_confirm`**：由你決定。生物提出完成後 Drive 停下來等，不再有下一輪，網頁上出現這個提議和**接受**、**退回**兩個按鈕。退回的話 Drive 變成卡住，要有人讓它繼續。`/goal complete` 也能完成它。
- **`verifier`**：生物提出時必須附上證據，沒有證據會被退回。

進行中或暫停中的 Drive 都能完成；完成暫停中的 Drive 不會讓它多跑一輪。`/goal complete` 沒寫 ID 時，選目前這隻生物最新的那個進行中或暫停中的 Drive。

## 指令

```text
/goal [set] [autonomy=manual] [policy=user_confirm] [criteria=a;b] <objective>
/goal show [id]
/goal list
/goal pause  [id]
/goal resume [id]
/goal cancel [id]
/goal complete [id]         # user-authoritative completion
/goal assign <id> <creature>
```

`/goal` 用你的身分做事。沒寫 id 的指令，作用在這隻生物最近一個符合這個指令的 Drive；要指別的就寫 id。`/goal set` 一定建新的，不寫動作、直接寫一句話也一樣：`/goal make every test pass`。

`/goal set` 預設 `autonomy=continue_when_ready`：生物自己一直做到它認為達成為止。寫 `autonomy=manual` 時它現在做一輪，之後每次 `/goal resume` 再叫它做一輪。`/goal list` 列出目前這隻生物所在的團隊裡所有還活著的目標 Drive 和各自交給誰，所以交給別隻的也看得到。`/goal resume` 讓暫停、等待或卡住的 Drive 再跑起來並給它一輪；對進行中的手動 Drive 來說就是叫醒。寫上 id，取消掉的 Drive 也能重新開始，原本的內容都在。還有其他 Drive 進行時又建新的，指令會告訴你有哪些；每隻生物能同時進行的數量由執行環境限制，到了上限會請你先暫停或取消一個。

在網頁上、Python 裡、用 HTTP，或生物用 `drive_create(kind="goal")` 建的 Drive，跟 `/goal` 建的是同一種東西。

## 目標的 spec

`goal` 是 [Drive](../concepts/multi-agent/drive.md) 的一種。在 Python 和 HTTP 裡，它的 `spec` 是：

```python
spec = {
    "objective": "Ship the release",              # required
    "success_criteria": ["CI is green"],
    "constraints": ["No new dependencies"],
    "completion_policy": "self_propose",          # or "user_confirm", "verifier"
    "autonomy": "continue_when_ready",            # or "manual"
    "budgets": {
        "max_turns": 40,                          # each one a number or None
        "max_tool_calls": None,
        "max_walltime_s": None,
    },
}
```

只有 `objective` 必填；其他預設是 `continue_when_ready`、`self_propose`、沒有額度。`autonomy` 在建立 Drive 時寫進 spec，之後改 spec 沒寫到它就維持原樣。每一輪生物都會讀到這個目標、知道自己還在做同一件事，以及回報進度時要附證據。

### 自主程度

- `continue_when_ready`（預設）：每一輪結束就開下一輪。
- `manual`：叫一次做一輪，然後等下一次（`/goal resume`、網頁上的**繼續**，或它依賴的事完成）。

明確把狀態改成 `waiting` 會讓 Drive 停下。預設只有設了 `not_before` 或 `dependency_ids`，而且條件達成時，定期掃描才會叫醒它；沒設這些條件就一直等。等的結果到了，負責的生物可以用 `drive_transition(status="active")` 帶目前的 revision 讓它恢復。這樣只是讓它重新符合條件，什麼時候送到仍照原本的自主程度和額度規則。手動的 Drive 用掉第一次機會後，還是要再有一次 `/goal resume` 之類的叫醒。

只設 `continue_when_ready` 不會蓋過 `waiting`。[`registrations.goal.unconditional_wake`](../reference/configuration.md#drive-設定-drive-settingsyaml) 讓沒有這些條件的 Drive 也能自己醒。

## Drive 是誰的

擁有者是誰（以及誰能完全管理它）看它怎麼建立的。擁有和指派是兩回事：負責的生物做這件事，也能讓停下的 Drive 再跑起來；擁有者掌管這筆紀錄。

| 怎麼建立 | 預設擁有者 | 預設負責的生物 | 誰能完全管理 |
|---|---|---|---|
| 人打 `/goal set ...` | 登入的使用者 | 目前聊天的生物 | 使用者或管理員；負責的生物可以回報、提出完成 |
| 網頁或 TUI 的 Drive 表單 | 登入的使用者 | 你選的生物 | 使用者或管理員；負責的生物可以回報、提出完成 |
| 生物呼叫 `drive_create(kind="goal")` | 那隻生物 | 那隻生物 | 那隻生物或管理員 |
| 特權生物用 `group_drive` 建立 | 團隊或指定的身分 | 團隊裡選定的成員 | 團隊裡有特權的身分或管理員 |
| 程式用 Python 或 API 建立 | 呼叫時給的服務或使用者身分 | 明確指定 | 擁有者或依權限規則 |

## 關掉

有兩個分開的開關，預設都開著：

| 開關 | 管什麼 | 在哪裡切換 |
|---|---|---|
| `goal` 這個種類 | 這個 KT 到底能不能跑有目標的 Drive | 設定 → **行為**、`kt config drive`，或 [`drive-settings.yaml`](../reference/configuration.md#drive-設定-drive-settingsyaml)；Python 裡是 `Terrarium(drive_registrations=[...])` |
| `goal` 這個外掛 | 某隻生物有沒有 `/goal` 指令 | 在它的聊天打 `/plugin disable goal`，或在它設定的 `plugins:` 寫 `enabled: false`。不在 `Terrarium` 裡的 `Agent` 一開始就沒有它。 |

沒有這個種類時，`/goal` 和 `drive_create(kind="goal")` 會告訴你，已經存在的 Drive 照樣讀得到。沒有這個外掛時，Drive 照樣跑，透過面板、`kt drive` 和 `drive_*` 工具操作。

整個 KT 都關掉，在設定裡改，或改它寫出的檔案：

```yaml
# ~/.kohakuterrarium/drive-settings.yaml
registrations:
  generic:
    enabled: true
  goal:
    enabled: false
```

只關一隻生物，寫在它的設定：

```yaml
plugins:
  - name: goal
    enabled: false
```

在 Python 裡，列出引擎可以跑哪些種類：

```python
from kohakuterrarium import Terrarium
from kohakuterrarium.terrarium.drive.registration.registration import GenericDriveRegistration

async with Terrarium(drive_registrations=[GenericDriveRegistration()]) as engine:
    creature = await engine.add_creature("@kt-biome/creatures/general")
```

## 延伸閱讀

- [把 Drive 還給它的生物](drive-identity-recovery.md)：Drive 會留下什麼，以及怎麼保守地修好已經失聯的 Drive。
- [Drive 的概念](../concepts/multi-agent/drive.md)：Drive 是什麼，每一種都算。
- [在 Python 裡使用 Drive](programmatic-drive.md)：用 Python 操作 Drive，以及生物自己能用的工具。
- 原始碼：`kohakuterrarium.terrarium.drive.goal` 的 `GoalDriveRegistration`，和 `kohakuterrarium.terrarium.drive.goal_plugin` 的 `GoalPlugin`。
- [設定檔參考](../reference/configuration.md#drive-設定-drive-settingsyaml)：在 `drive-settings.yaml` 打開或關掉註冊項。
