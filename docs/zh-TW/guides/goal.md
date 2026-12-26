---
title: Drive 與 /goal
summary: 交給生物一件要做很多輪、做到達成目標為止的事。/goal 怎麼用、誰能改、什麼時候算完成、額度，以及中途停下後怎麼辦。
tags:
  - guides
  - goal
  - drive
---

# Drive 與 /goal

Drive 是生物會一輪接一輪做到達成目標的事。在任何生物的聊天打：

```text
/goal 讓這個資料夾的測試全部通過
```

它就自己一輪接一輪做下去，直到它認為達成了目標（[由誰決定](#怎樣才算完成)）。按**停止**會停到你下次傳訊息為止，`/goal pause` 停到你讓它繼續為止。

`/goal` 不用設定，網頁、桌面應用程式、ktui、`kt run` 和你自己的 `Terrarium` 裡都能用。它是內建外掛 `GoalPlugin`，背後是一般的 [Drive](../concepts/multi-agent/drive.md)，種類叫 `goal`。`/goal` 做得到的事，用[工具和 API](programmatic-drive.md) 也都做得到。

## 在哪裡設定

| 要做的事 | 網頁、桌面應用程式 | ktui | 命令列、檔案 |
|---|---|---|---|
| 這個 KT 准不准有目標的 Drive | 設定 → **行為** → **進階** → **Drive** → `goal` | | `kt config drive set registration:goal off` |
| 拿掉某隻生物的 `/goal` | 在它的聊天打 `/plugin disable goal` | 相同 | 生物設定的 `plugins:` |
| 開始一個 Drive | 在聊天打 `/goal <objective>`，或 **Drive** → **新增 Drive** | `/goal <objective>`，或在工作頁（`alt+3`）按 `n` | |
| 暫停、修改、結束 | **Drive** | 工作 | `kt drive` |
| 讓停住的 Drive 繼續，或算它完成 | 聊天結尾、**等你決定**和它自己頁面上的卡片 | 工作 → **需要你** | |

<a id="兩個獨立開關"></a>

## 兩個開關

這種 Drive 有**兩個開關**，預設都開著，關一個不影響另一個。

| 開關 | 管什麼 | 在哪裡切換 |
|---|---|---|
| `goal` **註冊項** | 這個 KT 能不能跑有目標的 Drive。 | [Drive 設定](../reference/configuration.md#drive-設定-drive-settingsyaml)；Python 裡是不含它的 `Terrarium(drive_registrations=[...])`。 |
| `GoalPlugin` | 這隻生物有沒有 `/goal`。 | 在聊天打 `/plugin disable goal`，或在生物的 `plugins:` 寫 `enabled: false`。不在 `Terrarium` 裡、單獨跑的 `Agent` 沒有它。 |

- **關掉註冊項**：不能再建這種 Drive，`drive_create(kind="goal")` 和 `/goal set` 會說原因。已經有的還看得到。
- **關掉外掛**：`/goal` 從指令清單消失。之前建的 Drive 照樣繼續，可以在 **Drive** 頁或用工具管理。

整個 KT 都不要跑這種 Drive，就關註冊項；只是不想讓某隻生物有這個指令，就關它的外掛。

## 怎麼關

整個 KT：在設定裡關，或寫在設定檔：

```yaml
# ~/.kohakuterrarium/drive-settings.yaml
registrations:
  generic:
    enabled: true
  goal:
    enabled: false
```

單一生物，寫在它的設定：

```yaml
plugins:
  - name: goal
    enabled: false
```

Python 裡列出引擎能跑的種類：

```python
from kohakuterrarium import Terrarium
from kohakuterrarium.terrarium.drive.registration.registration import GenericDriveRegistration

async with Terrarium(drive_registrations=[GenericDriveRegistration()]) as engine:
    creature = await engine.add_creature("@kt-biome/creatures/general")
```

<a id="goal-命令集"></a>

## `/goal` 的全部指令

```text
/goal [set] [autonomy=manual] [policy=user_confirm] [criteria=a;b] <objective>
/goal show [id]
/goal list
/goal pause  [id]
/goal resume [id]
/goal cancel [id]
/goal complete [id]         # 由你宣布完成
/goal assign <id> <creature>
```

`/goal` 用你的身分做事，不是外掛或生物的身分，指令的文字裡也不能指定身分。它自己不存任何東西，每次 `show` 和 `list` 看到的都是現在的狀態。不寫 id 時指這隻生物最近那一個；要指別的就寫 id。`/goal set` 一定建新的；不寫動作、直接寫一句話也一樣：`/goal 讓測試全部通過`。

`/goal set` 預設 `autonomy=continue_when_ready`：生物自己一直做到它認為達成為止。寫 `autonomy=manual` 時現在做一輪，之後每次 `/goal resume` 再做一輪。`/goal list` 列同一張圖裡所有沒結束的 Drive，也寫交給了誰，所以交給別隻的也看得到。`/goal resume` 讓暫停、等待或受阻的繼續並馬上做一輪；加 id 也能重新開始取消掉的，原本內容都在。已經有其他 Drive 時建新的會順便告訴你。每隻生物能同時進行的數量有上限，到了會請你先暫停或取消一個。

暫停、受阻或取消的 Drive，不論誰停的，你、負責它的生物、團隊裡在它上面的生物和特權生物都能讓它繼續。那一列寫是誰、什麼時候做的，每次變更留在歷史，你也隨時能再暫停。生物讓你停下的 Drive 繼續時，聊天出現一張卡片告訴你，KT 也請它說原因。

用 `/goal`、Python、HTTP、網頁或工具建的 Drive 都一樣。

## GoalSpec

`goal` 是 Drive 的一種。它的 `spec`：

```python
spec = {
    "objective": "Ship the release",              # 必填
    "success_criteria": ["CI is green"],
    "constraints": ["No new dependencies"],
    "completion_policy": "self_propose",          # 或 "user_confirm"、"verifier"
    "autonomy": "continue_when_ready",            # 或 "manual"
    "budgets": {
        "max_turns": 40,                          # 每一項是數字或 None
        "max_tool_calls": None,
        "max_walltime_s": None,
    },
}
```

只有 `objective` 必填，其他用預設：`continue_when_ready`、`self_propose`、沒有額度限制。建立時把 `autonomy` 寫進 `spec`，之後改 `spec` 沒寫到它就維持原樣。KT 不理解目標或判斷標準，那是生物的事。每一輪提醒生物：這是同一件要持續做的事，不要另訂目標；進度要有根據，做完要拿出證據。

<a id="autonomy-驅動續跑並沒有-goalrunner"></a>

### 誰決定要不要做下一輪

- `continue_when_ready`（預設）：一輪結束後 KT 自己再給它下一輪。
- `manual`：叫一次做一輪，然後等。要用 `/goal resume` 或介面的**繼續**再叫，或等它依賴的事完成。

Drive 變成等待（`waiting`）就停。只有設了 `not_before` 或 `dependency_ids`，而且時間到或依賴完成，KT 才叫醒它；沒設就一直等。等的東西到了，負責的生物可以自己用 `drive_transition(status="active")` 讓它繼續。`manual` 的 Drive 做過那一輪後還要再 `/goal resume`。

`continue_when_ready` 不會跳過等待。要沒有這些條件也自己醒，用 [`registrations.goal.unconditional_wake`](../reference/configuration.md#drive-設定-drive-settingsyaml)。

<a id="所有權"></a>

## Drive 是誰的

看誰建的。擁有者能改和取消；負責做的生物能回報進度，也能讓停下的繼續。

| 怎麼建 | 擁有者 | 負責的生物 | 誰能完全管理 |
|---|---|---|---|
| 你打 `/goal set ...` | 你 | 目前聊天的生物 | 你和管理員；負責的生物可以回報、提出完成 |
| 網頁或 ktui 的表單 | 你 | 你選的生物 | 你和管理員；負責的生物可以回報、提出完成 |
| 生物呼叫 `drive_create(kind="goal")` | 那隻 | 那隻 | 那隻和管理員 |
| 特權生物用 `group_drive` 建 | 圖或指定對象 | 圖裡選定的 | 圖裡的特權生物和管理員 |
| 你的程式用 Python 或 API 建 | 呼叫時給的身分 | 呼叫時指定 | 擁有者，或依權限規則 |

把你的 Drive 交給一隻生物等於替整張圖做決定，所以 `/goal set` 和 `/goal assign` 要操作這個 KT 的人的權限，也留紀錄。其他指令只要 Drive 是你的就能用。

<a id="完成是權威的依策略而定"></a>

## 怎樣才算完成

完成都要先**提出**，`/goal complete` 也是。能不能定案看 `completion_policy`：

- **`self_propose`**：提出就算完成。生物覺得達成了可以自己結束。
- **`user_confirm`**：只有你說完成才算。生物提出後停下等你，網頁出現這個提議，按**接受**或**退回**；也可以打 `/goal complete`。退回後 Drive 變受阻，要有人讓它繼續。想自己把關用這個。
- **`verifier`**：提出一定要附證據，沒有不收。

KT 不判斷目標是否真的達成，只查提出的人能不能提、有沒有照規則。暫停中的 Drive 也能直接完成，不用先繼續，完成它也不會讓它重新開始或多跑一輪。`/goal complete` 沒寫 id 時，指這隻生物最新的那個進行中或暫停中的 Drive。

## 沒有進展時會越等越久

用 `continue_when_ready` 時一輪結束下一輪就開始。除了 Drive 的工具什麼都沒用、話又少於 1000 字，這一輪算沒進展。連兩輪如此後 KT 等一分鐘才開下一輪，再來兩分、四分，最多一小時。網頁看得到什麼時候繼續。

你傳訊息、計時器到了、或你改了、叫醒了這個 Drive，它馬上繼續。只要有一輪做了事就不用再等。

## 工作交出去了，Drive 會等

生物結束這一輪時，如果它開的生物還在忙，或它自己的背景工作還在跑，Drive 不再給下一輪。其中一個傳訊息給它、做完或失敗時 Drive 才繼續；最晚等到全部停下。別台電腦上的生物也一樣，離線的算還在忙。只在背景等人連線的伺服器不算。你隨時可以自己讓 Drive 繼續一輪。

這段時間每個清單用「正在工作」記號寫它在等什麼，不寫進行中：「正在等：scout 和 writer」、「正在等：1 個指令」，超過三個寫「scout、writer，另外 2 個」。狀態仍是 `active`。

<a id="預算會暫停絕不完成"></a>

## 額度用完是暫停，不是完成

`budgets` 限制 `continue_when_ready` 在停下來問你之前能做多少。只算 Drive 自己開的那幾輪和其中的工具呼叫與秒數。用完時：

- 不再有下一輪，寫明原因，例如 `turn budget exhausted (3/3)`；
- KT 請生物**提出暫停或受阻**；
- Drive **絕不**因為額度用完就算完成。

額度用完是「停下來問你」，不是做成了。

這樣停下的 Drive 不寫進行中：畫面寫**停住了**，附什麼用完了（「40 次已用了 40 次」）和最後一輪的最後一行。它一直等你，重啟後也一樣，直到你再給一些（已經填好同樣數量）或算它完成。生物說受阻或說做完的也一樣等你；你自己標受阻的不會。只因沒進展而越等越久的寫**休息中**，附什麼時候繼續。

負責的生物或它上面的生物到金額上限時 Drive 也停（[`cost_budget`](../reference/builtin-plugins.md#budget)）。之後不再有下一輪，寫「已達 $5.00 的金額上限，已用了 $5.10」。准了更多它就自己繼續：用這裡的按鈕、聊天的按鈕或生物設定都行。

程式用 `POST /api/sessions/{session_id}/drives/{drive_id}/go-on` 再給一些，用 `/finish` 結束（[所有 route](../reference/http-routes.md)）。

<a id="中斷會暫停-drive"></a>

## 按停止會暫停 Drive

生物正在做 Drive 的一輪時你按停止，Drive 就暫停，原因記 `user_interrupted`。它**不會**過一會兒又自己開始，排隊中的下一輪一起取消。

停掉的不是 Drive 的一輪（例如回你訊息那輪），或 Drive 休息中按停止，也一樣：那隻生物會自己做下去的 Drive 都暫停，停止後不再為 Drive 開新的一輪。

你下次傳訊息給那隻（或編輯、重新產生）時，Drive 在那一輪之後繼續，所以停掉一次回答不會讓它沒下文。想一直停著用 `/goal pause`；這樣暫停的要你自己 `/goal resume`。因為 Drive 開始的每一輪，聊天都標出來：哪個 Drive、為什麼。

<a id="復原是誠實的"></a>

## 做到一半被打斷

Drive 存在對話裡，做到一半可能遇到停止或當機。重啟後 KT [確認狀態](../concepts/multi-agent/drive.md)，還在進行的繼續，並告訴生物：

> 先前那一次可能已經做了一部分。重做之前，先看看現在是什麼狀態、對一下哪些已經做了；支援的話，用送達 ID 當冪等鍵。

KT 不叫生物直接重做。某步驟絕對不能做兩次（例如付款）時，工具要自己記得做過沒，可以用每次附的 `delivery_id` 分辨。同一輪[至少送一次，但可能不只一次](../concepts/multi-agent/drive.md)。

<a id="沒有-goalplugin-時"></a>

## 關掉外掛之後

沒有 `/goal`，但 `goal` 註冊項開著時仍然可以：

- 用 Python、API、命令列或網頁建 `goal`（或 `generic`）Drive；
- 讓生物自己呼叫 `drive_create(kind="goal")`；
- 讓生物用 `drive_*` 工具管理自己的 Drive；
- 在 **Drive** 頁看和管理。

`/goal` 只是比較順手的寫法。

## 延伸閱讀

- [Drive 的概念](../concepts/multi-agent/drive.md)：Drive 怎麼運作。
- [從 Python 使用 Drive](programmatic-drive.md)：工具和 API。
- [Drive 身分的修復](drive-identity-recovery.md)：停止對話時有什麼保證，以及怎麼保守地修好已經失聯的 Drive。
- 原始碼：`kohakuterrarium.terrarium.drive.goal` 的 `GoalDriveRegistration`，和 `kohakuterrarium.terrarium.drive.goal_plugin` 的 `GoalPlugin`。
- [設定檔參考](../reference/configuration.md)：在 `drive-settings.yaml` 打開或關掉註冊項。
