---
title: 驅力與 /goal
summary: 交給生物一個驅力：一件會跨越許多輪持續進行、直到達成目標的事。/goal 命令、誰可以修改驅力、何時算完成、預算，以及停止或當機之後會怎樣。
tags:
  - guides
  - goal
  - drive
---

# 驅力與 /goal

驅力（Drive）是生物會跨越許多輪持續進行、直到達成目標的事。在任何生物的聊天裡輸入：

```text
/goal set autonomy=continue_when_ready 讓這個資料夾的測試全部通過
```

沒有 `autonomy=continue_when_ready` 時，它做一輪就等待 `/goal resume`。

`/goal` 不需要設定：在網頁、桌面應用程式、ktui、`kt run` 與你自己的
`Terrarium` 裡都是開啟的。它是建在通用 [Drive](../concepts/multi-agent/drive.md)
執行期之上的組合：`GoalPlugin`（`kohakuterrarium.builtins.plugins.goal`）加上
這個命令，`GoalDriveRegistration`（`kohakuterrarium.terrarium.drive.goal`）加上
叫 `goal` 的 Drive 種類。`/goal` 所做的一切也都能透過
[programmatic 指南](programmatic-drive.md)裡的 Drive 工具和 API 做到。

## 在哪裡設定

| 要做的事 | 網頁、桌面應用程式 | ktui | 命令列、檔案 |
|---|---|---|---|
| 在這個 KT 允不允許有目標的驅力 | 設定 → **行為** → **進階** → **驅力** → `goal` | | `kt config drive set registration:goal off` |
| 拿掉一隻生物的 `/goal` | 工作階段的 **設定** → **工具與外掛** → **外掛** → `goal` | `/plugin` → `goal` | 生物設定的 `plugins:` |
| 開始一個驅力 | 在聊天裡輸入 `/goal <objective>`，或 **驅力** → **新增驅力** | `/goal <objective>`，或在工作頁（`alt+3`）按 `n` | |
| 暫停、修改或結束 | **驅力** | 工作 | `kt drive` |
| 讓停住的驅力繼續，或算它完成 | 聊天結尾、**等你決定** 和它自己頁面上的卡片 | 工作 → **需要你** | |

## 兩個獨立開關

有目標的驅力靠 **兩個分離的開關**，兩個都是開啟的。關掉一個不影響另一個。

| 開關 | 它是什麼 | 在哪裡切換 |
|---|---|---|
| `goal` **註冊項** | 確定性的 `kind="goal"` 策略：schema、感知 autonomy 的就緒、投影、終態驗證器。 | [Drive 設定](../reference/configuration.md#drive-設定-drive-settingsyaml)；在 Python 裡是不含它的 `Terrarium(drive_registrations=[...])`。 |
| `GoalPlugin` | 內建外掛，貢獻 `/goal` 命令和一段說明這種驅力的簡短 prompt。 | 外掛面板（`/plugin`、工作階段的設定），或生物 `plugins:` 裡的 `enabled: false`。不在 `Terrarium` 裡的單獨 `Agent` 啟動時沒有它。 |

- **註冊項被停用** → `drive_create(kind="goal")` 和 `/goal set` 會帶著
  清晰的訊息 fail closed；store 裡已有的任何 Drive 記錄保持可檢視。
- **外掛被停用** → `/goal` 從每份命令清單裡消失；先前建立的 Drive
  在（仍啟用的）註冊項下繼續執行，可透過通用 Drive 介面管理。

這個分離是刻意的：執行期可執行的策略（註冊項）是一個 operator/設定的
決定，而 `/goal` 的 UX 是一個按生物的外掛決定。一個是*這個節點可以
執行哪些 kind*；另一個是*這隻生物是否提供斜線命令*。

## 關掉它

對這個 KT 的一切，在設定裡，或在設定所寫的檔案裡：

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

## `/goal` 命令集

```text
/goal set [autonomy=continue_when_ready] [policy=user_confirm] [criteria=a;b] <objective>
/goal show [id]
/goal list
/goal pause  [id]
/goal resume [id]
/goal cancel [id]
/goal complete [id]         # 使用者權威的完成
/goal assign <id> <creature>
```

`/goal` 總是以 **已認證使用者** 這個 actor 行動——絕不以外掛或生物
的身份——並從受信的命令上下文解析出 `TerrariumService` 和聚焦的生物。它
從不從命令文字接受一個 actor 字串，也不存自己的任何狀態：每次 `show` /
`list` 都讀取即時 Drive 狀態。`/goal set` 不帶顯式 id 時作用於該生物最近
一個活躍的 Drive；給一個 id 來消歧。

`/goal set` 預設 `autonomy=manual`：生物現在推進一個回合，之後由
`/goal resume` 喚醒下一個回合。傳 `autonomy=continue_when_ready` 得到一個
自行持續的 Drive。`/goal list` 列出聚焦生物所在圖裡的所有存活 Drive 並標出
各自的受派者，所以派給其他生物的 Drive 也看得見。`/goal resume` 讓一個
paused / waiting / blocked 的 Drive 繼續並給它一個回合；對一個活躍的 manual
Drive 它就只是喚醒。加上 id，它也能把一個已取消的 Drive 連同原有的一切重新
開始。在仍有其他存活 Drive 時設定新 Drive 會把那些 Drive 報告
出來；每隻生物的活躍 Drive 上限由執行期強制執行，到達上限時命令會提示你
先暫停或取消一個。

暫停、卡住或取消的 Drive，不論是誰停下的，都可以由你、受派的生物、團隊裡在它
上面的生物，以及特權生物讓它繼續。Drive 那一列會寫出是誰、在什麼時候做的，歷史
保留每一次變更，你也隨時可以再暫停它。若是生物讓你停下的 Drive 繼續，它的聊天裡
會有一張卡片告訴你，系統也會請它說明原因。

命令只是 UI。它呼叫 Python、HTTP、web 面板和通用 Drive 工具所呼叫的同一批
`TerrariumService` 方法，所以一個透過 `/goal` 建立的 Drive 和用任何其他
方式建立的都完全相同。

## GoalSpec

`goal` 是一個 Drive kind，不是對 Drive 的重新定義。它的 `spec` 是：

```python
{
    "objective": str,                       # 必填
    "success_criteria": list[str],
    "constraints": list[str],
    "completion_policy": "self_propose" | "user_confirm" | "verifier",
    "autonomy": "manual" | "continue_when_ready",
    "budgets": {
        "max_turns": int | None,
        "max_tool_calls": int | None,
        "max_walltime_s": int | None,
    },
}
```

只有 `objective` 是必填的；其他一切都保守地取預設（`manual` autonomy、
`self_propose` 完成、無預算）。Drive 核心從不解析目標或判斷標準——那是
生物的活。生物每回合收到的投影告訴它這是一份*持續的承諾，而不是讓它
發明一個新目標*，要帶證據報告實質進度，並帶證據*提議*完成而不是斷言它。

### autonomy 驅動續跑（並沒有 GoalRunner）

- `manual` —— Drive 每次喚醒被推進一次然後等待；一個被授權的 actor 必須
  再次喚醒它（`/goal resume`、介面上的「繼續」，或某個依賴變就緒）。
- `continue_when_ready` —— 每次回合落定後註冊項的就緒重新武裝，於是通用
  Drive 分發器發出下一個普通 Drive 事件。續跑是分發器對就緒的反應，
  **而不是** 一個特殊的代理迴圈。

Drive 變成 `waiting` 時就停下來。定期掃描只在設了 `not_before` 或 `dependency_ids` 而且條件
滿足時喚醒它；沒有這些條件時它會一直等。等的結果到了，受派者可以用目前的 revision 呼叫
`drive_transition(status="active")`，之後的投遞照既有的 autonomy 與預算規則。已經用掉第一次
機會的 manual Drive，還需要 `/goal resume` 這類喚醒才會有下一次投遞。

`continue_when_ready` 本身不會越過 `waiting`。
[`registrations.goal.unconditional_wake`](../reference/configuration.md#drive-設定-drive-settingsyaml)
可以讓 Drive 不需要條件也自動醒來。

## 所有權

誰擁有一個 Drive（以及誰可以完全管理它）取決於建立路徑。所有權不是指派：
受指派者推進工作，也能讓停下的 Drive 繼續；owner 控制記錄。

| 建立路徑 | 預設 owner | 預設受指派者 | 誰可以完全管理它 |
|---|---|---|---|
| 人類 `/goal set ...` | 已認證使用者 | 聚焦的生物 | 使用者 / 管理員；受指派者可報告 + 提議 |
| Web / TUI Drive 表單 | 已認證使用者 | 所選生物 | 使用者 / 管理員；受指派者可報告 + 提議 |
| 生物呼叫 `drive_create(kind="goal")` | 那隻生物 | 那隻生物 | 那隻生物 / 管理員 |
| 特權 `group_drive` 建立 | 圖或所選 actor | 所選圖成員 | 特權圖權限 / 管理員 |
| 應用 Python / API | 提供的 service / user actor | 顯式 | owner / 能力策略 |

因為一個使用者擁有的 Drive 被指派給*另一個* actor（那隻生物），
`/goal set` 和 `/goal assign` 是圖權限操作。本地 operator 主控台為這兩個
動詞提供一次顯式的、經稽核的 operator 提升；其他每個動詞（`show` /
`list` / `pause` / `resume` / `cancel` / `complete`）都以普通使用者 owner
身份執行，不需要提升。

## 完成是權威的，依策略而定

`/goal complete`（以及任何完成）走一個 **提議**，而 `goal` 註冊項的
`completion_policy` 決定什麼使它定案：

- **`self_propose`** —— 一個被授權的提議被直接接受。生物判斷目標達成
  時可以完成它自己的 Drive。
- **`user_confirm`** —— 由你決定。生物提議完成後，Drive 就等著：不再有新的
  回合，網頁上會出現這個提議，可以**接受**或**退回**。退回後 Drive 會停在
  blocked，直到有人讓它繼續。`/goal complete` 也能完成它。
- **`verifier`** —— 提議必須攜帶非空證據；一個無證據的完成被拒絕。

生態瓶從不判斷目標是否真的達成。它只套用一個被授權、滿足策略的提議
所贏得的轉換。

## 沒有進展的 Drive 會越等越久

用 `continue_when_ready` 時，一個回合結束，下一個就開始。一個回合除了 Drive 工具
沒有用任何工具，而且說的話少於 1000 個字元，就算沒有進展。連續兩個這樣的回合之後，
Drive 會等一分鐘才有下一個，然後是兩分鐘、四分鐘，最多一小時。網頁會顯示何時繼續。
生物有了別的回合（例如你的訊息或計時器），或你更改、喚醒這個 Drive 時，它會立刻繼續；
只要有一個回合做了事，等待就結束。

## 預算會暫停，絕不完成

一個 Drive 的 `budgets` 限定 `continue_when_ready` autonomy 在必須停下
報到之前跑多遠。回合、工具呼叫與秒數只算 Drive 自己開始的回合。當一個預算耗盡時：

- 就緒停止重新武裝，帶一個可觀察的原因，如 `turn budget exhausted (3/3)`；
- 生物被引導去 **提議一次 pause 或 block**；
- Drive **絕不** 因為某個預算跑光而被標為 `completed`。

預算耗盡是「停下來問」，不是成功。這是貫穿整個 Drive 執行期的硬規則。

它的狀態仍是 `active`，但沒有一頁會說它進行中：畫面寫 **停住了**，附上什麼用完了（「40 次已用了 40 次」）
與最後一輪說的最後一行。它會一直等你，重新啟動之後也一樣，直到你再給它一些（已經填好同樣的數量）或算它完成。
被生物標成卡住、或生物說做完了的驅力，也一樣等你；你自己標成卡住的不會。只是因為沒有進展而越等越久的，
寫 **休息中**，附上什麼時候繼續。

程式用 `POST /api/sessions/{session_id}/drives/{drive_id}/go-on` 再給它一些，用 `/finish` 結束它
（[所有路由](../reference/http-routes.md)）。

## 中斷會暫停 Drive

停就是停。當使用者中斷一個由 Drive 投遞啟動的回合時，執行期以
`user_interrupted` 為原因確認該投遞，並把 Drive 移到 `paused`，狀態原因
相同。因此一個 `continue_when_ready` Drive **不會** 在下一次就緒掃描時
重新武裝，而排在被中斷回合後面、尚未執行的投遞也以同樣方式落定而不是
重試。

這個暫停持續到你回來為止。你傳給該生物的下一則訊息（或一次編輯、重新
生成）會復原 Drive，並在該回合之後重新投遞，所以停掉一次回覆不會讓 Drive
悄悄終止。想讓它保持停止，請自己用 `/goal pause` 暫停：你的下一則訊息
不會結束顯式暫停。`/goal resume`（或通用 Drive 介面上的喚醒）同樣可以復原它。
每個介面都會在對話記錄裡標出由 Drive 觸發的回合的開始，帶上
Drive id 和投遞原因，所以一個並非由使用者輸入開始的回合從不會悄無聲息。

## 復原是誠實的

一個 Drive 是持久的，所以一隻生物可能在追求途中被打斷（一次停止、一次
崩潰）。重啟後，在通過 [還原屏障](../concepts/multi-agent/drive.md)
之後，仍然活躍的 Drive 會作為一個復原事件回來，其指導是明確的：

> 先前的一次嘗試可能已經執行了副作用。在重複任何副作用之前檢視當前的
> 世界。

框架從不告訴生物盲目重放，也從不軟化這個警告。如果一個 Drive 步驟有絕不能
重複施加的外部效果，做它的工具應當用它自己的冪等鍵——投遞上下文為此暴露了
`delivery_id`。投遞是
[至少一次，不是恰好一次](../concepts/multi-agent/drive.md)。

## 沒有 GoalPlugin 時

因為 `/goal` 只是一個便利，一個已啟用 `goal` 註冊項但沒啟用外掛的使用者
仍然可以：

- 透過 Python / API / CLI / web 建立一個 `goal`（或 `generic`）Drive；
- 讓生物自己呼叫 `drive_create(kind="goal")`；
- 讓生物透過通用 `drive_*` 工具管理它自己擁有的 Drive；
- 透過通用 Drive 介面檢視和管理被授權的 Drive。

`/goal` 是疊在上面的選用語法和 UX——不是能力邊界。

## 延伸閱讀

- [Drive 概念](../concepts/multi-agent/drive.md)：`/goal` 組合於其上的
  執行期。
- [Programmatic Drive](programmatic-drive.md)：`/goal` 在底層呼叫的通用
  工具和 service API。
- 內建實作：`kohakuterrarium.terrarium.drive.goal` 裡的
  `GoalDriveRegistration` 與 GoalSpec 輔助函式；
  `kohakuterrarium.builtins.plugins.goal` 裡的 `GoalPlugin` 與 `/goal` 命令。
- [設定參考](../reference/configuration.md)：在 `drive-settings.yaml` 裡
  啟用註冊項。
