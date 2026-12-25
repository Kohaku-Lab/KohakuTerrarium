---
title: Drive 與 /goal
summary: 交給生物一件要做好幾輪、做到達成目標為止的事。/goal 指令怎麼用、誰能修改、什麼時候算完成、額度，以及中途停下之後怎麼辦。
tags:
  - guides
  - goal
  - drive
---

# Drive 與 /goal

Drive（Drive）是生物會一輪接一輪做下去、直到達成目標的事。在任何生物的聊天裡輸入：

```text
/goal 讓這個資料夾的測試全部通過
```

它會自己一輪接一輪做下去，直到達成目標。按**停止**會停到你下次傳訊息為止，`/goal pause` 會停到你讓它繼續為止。

`/goal` 不用先設定，在網頁、桌面應用程式、ktui、`kt run` 和你自己的 `Terrarium` 裡都能用。它是一個內建外掛（`GoalPlugin`），背後用的是一般的[Drive](../concepts/multi-agent/drive.md)，種類叫 `goal`。`/goal` 能做的事，用[工具和 API](programmatic-drive.md) 也都能做。

## 在哪裡設定

| 要做的事 | 網頁、桌面應用程式 | ktui | 命令列、檔案 |
|---|---|---|---|
| 在這個 KT 允不允許有目標的 Drive | 設定 → **行為** → **進階** → **Drive** → `goal` | | `kt config drive set registration:goal off` |
| 拿掉一隻生物的 `/goal` | 在它的聊天輸入 `/plugin disable goal` | 相同 | 生物設定的 `plugins:` |
| 開始一個 Drive | 在聊天裡輸入 `/goal <objective>`，或 **Drive** → **新增 Drive** | `/goal <objective>`，或在工作頁（`alt+3`）按 `n` | |
| 暫停、修改或結束 | **Drive** | 工作 | `kt drive` |
| 讓停住的 Drive 繼續，或算它完成 | 聊天結尾、**等你決定** 和它自己頁面上的卡片 | 工作 → **需要你** | |

<a id="兩個獨立開關"></a>

## 兩個開關

這種 Drive 有**兩個開關**，預設都打開，關掉一個不影響另一個。

| 開關 | 管什麼 | 在哪裡切換 |
|---|---|---|
| `goal` **註冊項** | 這個 KT 能不能執行有目標的 Drive。 | [Drive 設定](../reference/configuration.md#drive-設定-drive-settingsyaml)；在 Python 裡是不含它的 `Terrarium(drive_registrations=[...])`。 |
| `GoalPlugin` | 這隻生物有沒有 `/goal` 指令。 | 在聊天輸入 `/plugin disable goal`，或在生物的 `plugins:` 裡寫 `enabled: false`。不在 `Terrarium` 裡、單獨執行的 `Agent` 沒有它。 |

- **關掉註冊項**：不能再建立這種 Drive，`drive_create(kind="goal")` 和 `/goal set` 會說明原因。已經有的還看得到。
- **關掉外掛**：`/goal` 從指令清單裡消失。先前建立的 Drive 會繼續，可以在**Drive**頁或用工具管理。

要整個 KT 都不執行這種 Drive，關註冊項；只是不想讓某隻生物有這個指令，關它的外掛。

## 關掉它

對整個 KT，在設定裡關，或寫在設定檔裡：

```yaml
# ~/.kohakuterrarium/drive-settings.yaml
registrations:
  generic:
    enabled: true
  goal:
    enabled: false
```

對一隻生物，在它的設定裡：

```yaml
plugins:
  - name: goal
    enabled: false
```

在 Python 裡，列出引擎可以執行的種類：

```python
from kohakuterrarium import Terrarium
from kohakuterrarium.terrarium.drive.registration.registration import GenericDriveRegistration

async with Terrarium(drive_registrations=[GenericDriveRegistration()]) as engine:
    creature = await engine.add_creature("@kt-biome/creatures/general")
```

<a id="goal-命令集"></a>

## `/goal` 的所有指令

```text
/goal [set] [autonomy=manual] [policy=user_confirm] [criteria=a;b] <objective>
/goal show [id]
/goal list
/goal pause  [id]
/goal resume [id]
/goal cancel [id]
/goal complete [id]         # 由你宣告完成
/goal assign <id> <creature>
```

`/goal` 是用你的身分做事，不是外掛或生物的身分。它自己不存任何東西，每次 `show` 和 `list` 看到的都是現在的狀態。不寫 id 時，指的是這隻生物最近的那一個；要指定別的就寫 id。`/goal set` 一定會建立新的；不寫動作、直接寫一句話也一樣：`/goal 讓測試全部通過`。

`/goal set` 預設是 `autonomy=continue_when_ready`：生物會自己一直做到達成目標。寫 `autonomy=manual` 時，它現在做一輪，之後每次 `/goal resume` 再做一輪。`/goal list` 列出同一張圖裡所有還沒結束的 Drive，也寫出交給了誰，所以交給其他生物的也看得到。`/goal resume` 讓暫停、等待或受阻的 Drive 繼續，並馬上做一輪；加上 id，也能重新開始已取消的，原來的內容都還在。已經有其他 Drive 時，建立新的會順便告訴你。每隻生物能同時進行的數量有上限，到了時會請你先暫停或取消一個。

暫停、受阻或取消的 Drive，不論是誰停下的，你、負責它的生物、團隊裡在它上面的生物，以及特權生物都能讓它繼續。那一列會寫出是誰、什麼時候做的，每次變更都留在歷史裡，你也隨時可以再暫停。如果生物讓你停下的 Drive 繼續，聊天裡會有一張卡片告訴你，KT 也會請它說明原因。

用 `/goal`、Python、HTTP、網頁或工具建立的 Drive 都一樣，沒有差別。

## GoalSpec

`goal` 是 Drive 的一個種類。它的 `spec` 是：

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

只有 `objective` 必填，其他不寫就用預設：`continue_when_ready`、`self_propose`、沒有額度限制。建立時會把 `autonomy` 寫進 `spec`，之後修改 `spec` 時沒寫到它，就維持原樣。KT 不會去理解目標或判斷標準，那是生物的事。每一輪都會提醒生物：這是同一件要持續做的事，不要自己另訂目標；進度要有根據，做完時要拿出證據。

<a id="autonomy-驅動續跑並沒有-goalrunner"></a>

### 誰決定要不要做下一輪

- `continue_when_ready`（預設）：一輪結束後，KT 會自己再交給它下一輪。
- `manual`：每叫一次做一輪，然後等著。要用 `/goal resume` 或介面上的**繼續**再叫它，或等它依賴的事完成。

Drive 變成等待（`waiting`）時就停下來。只有設定了 `not_before` 或 `dependency_ids`，而且時間到了或依賴的事完成了，KT 才會叫醒它；沒有設定的話就一直等。等的東西到了時，負責的生物可以自己用 `drive_transition(status="active")` 讓它繼續。`manual` 的 Drive 如果已經做過那一輪，還要再用 `/goal resume` 叫一次。

`continue_when_ready` 不會跳過等待。要讓 Drive 沒有這些條件也自己醒來，用 [`registrations.goal.unconditional_wake`](../reference/configuration.md#drive-設定-drive-settingsyaml)。

<a id="所有權"></a>

## Drive 是誰的

看是誰建立的。擁有者可以修改和取消 Drive；負責做的生物可以回報進度，也能讓停下的 Drive 繼續。

| 怎麼建立 | 擁有者 | 負責的生物 | 誰能完全管理 |
|---|---|---|---|
| 你輸入 `/goal set ...` | 你 | 現在聊天的生物 | 你和管理員；負責的生物可以回報，也可以提出完成 |
| 網頁或 ktui 的表單 | 你 | 你選的生物 | 你和管理員；負責的生物可以回報，也可以提出完成 |
| 生物呼叫 `drive_create(kind="goal")` | 那隻生物 | 那隻生物 | 那隻生物和管理員 |
| 特權生物用 `group_drive` 建立 | 圖，或指定的對象 | 圖裡選定的生物 | 圖裡的特權生物和管理員 |
| 你的程式用 Python 或 API 建立 | 呼叫時給的身分 | 呼叫時指定 | 擁有者，或依權限規則 |

把你的 Drive 交給一隻生物，等於替整張圖做決定，所以 `/goal set` 和 `/goal assign` 需要操作這個 KT 的人的權限，而且會留下紀錄。其他指令只要 Drive 是你的就能用。

<a id="完成是權威的依策略而定"></a>

## 怎樣才算完成

完成都要先**提出**，`/goal complete` 也一樣。能不能定案，看 `completion_policy`：

- **`self_propose`**：提出就算完成。生物覺得目標達成時，可以自己結束。
- **`user_confirm`**：只有你說完成才算。生物提出完成後就停下來等你，網頁上會出現這個提議，按**接受**或**退回**；也可以輸入 `/goal complete`。退回後 Drive 會變成受阻，要有人讓它繼續。想自己把關就用這個。
- **`verifier`**：提出時一定要附證據，沒有就不接受。

KT 不會判斷目標是不是真的達成，只檢查提出的人能不能提、有沒有照規則。暫停中的 Drive 也可以直接完成，不必先繼續。

## 沒有進展時會越等越久

用 `continue_when_ready` 時，一輪結束，下一輪就開始。除了 Drive 的工具什麼工具都沒用，說的話又少於 1000 個字，這一輪就算沒有進展。連續兩輪這樣之後，KT 會等一分鐘才開始下一輪，再來是兩分鐘、四分鐘，最多一小時。網頁上看得到什麼時候繼續。

你傳了訊息、計時器到了，或你改了、叫醒了這個 Drive，它就馬上繼續。只要有一輪做了事，就不用再等。

## 工作交出去了，Drive 會等

生物結束這一輪時，如果牠生成的生物還在工作，或牠自己的背景工作還在跑，Drive 就不會再給牠下一輪。其中一個寫訊息給牠、做完了或失敗了，Drive 才繼續；最晚等到全部都停下來。在別的電腦上的生物也一樣，電腦離線的算還在工作。在背景只等著別人連線的伺服器不算。你隨時可以自己讓 Drive 繼續一輪。

這段時間，每個列表都會用「正在工作」的記號寫出它在等什麼，而不是寫進行中：「正在等：scout 和 writer」、「正在等：1 個指令」，超過三個時寫「scout、writer，另外 2 個」。狀態本身仍然是 `active`。

<a id="預算會暫停絕不完成"></a>

## 額度用完是暫停，不是完成

`budgets` 限制 `continue_when_ready` 在停下來問你之前能做多少。只算 Drive 自己開始的那幾輪，以及其中的工具呼叫和秒數。用完時：

- 不再有下一輪，並寫明原因，例如 `turn budget exhausted (3/3)`；
- KT 會請生物**提出暫停或受阻**；
- Drive**絕不會**因為額度用完就算完成。

額度用完的意思是「停下來問你」，不是做成了。

這樣停下的 Drive 不會寫成進行中：畫面寫**停住了**，附上什麼用完了（「40 次已用了 40 次」）與最後一輪說的最後一行。它會一直等你，重新啟動之後也一樣，直到你再給它一些（已經填好同樣的數量）或算它完成。生物說受阻、或說做完了的 Drive，也一樣等你；你自己標成受阻的不會。只是因為沒有進展而越等越久的，寫**休息中**，附上什麼時候繼續。

負責的生物、或牠上面的生物到了金額上限時，Drive 也會停下（[`cost_budget`](../reference/builtin-plugins.md#budget)）。在那之前它不會再有下一輪，並寫明「已達 $5.00 的金額上限，已用了 $5.10」。只要准許了更多，它就自己繼續：用這裡的按鈕、聊天裡的按鈕，或生物的設定都可以。

程式用 `POST /api/sessions/{session_id}/drives/{drive_id}/go-on` 再給它一些，用 `/finish` 結束它（[所有 route](../reference/http-routes.md)）。

<a id="中斷會暫停-drive"></a>

## 按停止會暫停 Drive

生物正在做 Drive 的一輪時，你按了停止，Drive 就會暫停，原因記為 `user_interrupted`。它**不會**過一會兒又自己開始，已經排隊的下一輪也一起取消。

你停掉的不是 Drive 的一輪（例如它回答你訊息的那一輪），或 Drive 正在休息時你按了停止，也一樣：那隻生物會自己做下去的 Drive 都會暫停，停止之後不會再為 Drive 開始新的一輪。

你下一次傳訊息給那隻生物（或編輯、重新產生）時，Drive 會在那一輪之後繼續，所以停掉一次回答，不會讓它從此沒了下文。想讓它一直停著，請用 `/goal pause`；這樣暫停的，要你自己用 `/goal resume` 才會繼續。每次因為 Drive 而開始的一輪，聊天裡都會標出來，寫明是哪個 Drive、為什麼。

<a id="復原是誠實的"></a>

## 做到一半被打斷

Drive 存在對話裡，做到一半可能會遇到停止或當機。重新啟動後，KT [確認狀態](../concepts/multi-agent/drive.md)之後，還在進行的 Drive 會繼續，並告訴生物：

> 先前那一次可能已經做了一部分。再做一次之前，先看看現在是什麼情況。

KT 不會叫生物直接重做一次。如果某個步驟絕對不能做兩次（例如付款），那個工具要自己記得做過沒有，可以用每次附上的 `delivery_id` 來分辨。同一輪[至少會送到一次，但可能不只一次](../concepts/multi-agent/drive.md)。

<a id="沒有-goalplugin-時"></a>

## 關掉外掛之後

沒有 `/goal` 指令，但 `goal` 註冊項還開著時，仍然可以：

- 用 Python、API、命令列或網頁建立 `goal`（或 `generic`）Drive；
- 讓生物自己呼叫 `drive_create(kind="goal")`；
- 讓生物用 `drive_*` 工具管理自己的 Drive；
- 在**Drive**頁檢視和管理。

`/goal` 只是比較方便的寫法。

## 延伸閱讀

- [Drive 的概念](../concepts/multi-agent/drive.md)：Drive 怎麼運作。
- [從 Python 使用 Drive](programmatic-drive.md)：工具和 API。
- 原始碼：`kohakuterrarium.terrarium.drive.goal` 裡的 `GoalDriveRegistration`，和 `kohakuterrarium.terrarium.drive.goal_plugin` 裡的 `GoalPlugin`。
- [設定檔參考](../reference/configuration.md)：在 `drive-settings.yaml` 裡打開或關掉註冊項。
