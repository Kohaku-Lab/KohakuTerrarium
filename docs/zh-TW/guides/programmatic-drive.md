---
title: 從 Python 使用 Drive
summary: 在 Python 程式裡直接使用 Drive（Drive）：打開它、建立和管理、提議完成、存在哪裡、怎麼恢復。不需要 Studio。
tags:
  - guides
  - drive
  - programmatic
---

# 從 Python 使用 Drive

這一頁給想在 Python 裡直接使用[Drive](../concepts/multi-agent/drive.md)（Drive）的人。你自己建立一個 `Terrarium`，把 Drive 的設定當成參數傳進去，再透過引擎的 `TerrariumService` 建立和管理。這裡不會讀 `~/.kohakuterrarium`，也用不到 Studio。[`kt`](../reference/cli.md)、網頁和 TUI 底下用的是同一套東西，只是參數從[設定檔](../reference/configuration.md)來。

只想知道 Drive 是什麼，先讀[概念：Drive](../concepts/multi-agent/drive.md)。想用 `/goal`，看[Drive 與 /goal](goal.md)，它就是用這一頁的東西做成的。

<a id="引擎的執行期"></a>

## 打開和設定

每個 `Terrarium` 都能用 Drive，一開始就有 `generic` 和 `goal` 兩種。`drive_config` 調整設定，`drive_registrations` 決定有哪幾種：

```python
import asyncio

from kohakuterrarium import Terrarium
from kohakuterrarium.terrarium.drive.config import (
    DriveRuntimeConfig,
    default_registrations,
)


async def main():
    async with Terrarium(
        session_dir="runs/",                       # 工作階段自動存檔，驅力也會存下來
        drive_config=DriveRuntimeConfig(max_active_per_creature=2),
        drive_registrations=default_registrations(),  # generic 與 goal，和不寫時相同
    ) as engine:
        assert engine.drives is not None
        ...

asyncio.run(main())
```

- **`DriveRuntimeConfig(enabled=False)`** 會整個關掉：沒有工具、沒有提示詞、不會送出任何東西，`engine.drives` 是 `None`。
- 開著的時候，**`drive_registrations=[]` 是錯的**。引擎不會去找套件裡有什麼：要用套件帶來的種類，就把它的實例傳進來。
- 啟動任何生物之前會先檢查，`name` 重複或 `kind` 衝突都直接報錯。
- 其他建立引擎的寫法也都接受這三個參數：

```python
drives = {
    "drive_config": DriveRuntimeConfig(max_active_per_creature=2),
    "drive_registrations": default_registrations(),
}
engine = await Terrarium.from_recipe(
    "@kt-biome/terrariums/swe_team", session="runs/run.kohakutr", **drives
)
await engine.shutdown()

engine = await Terrarium.resume("runs/run.kohakutr", **drives)
```

配方裡沒有 Drive 的欄位（見[配方只管圖的結構](terrariums.md)）。同一份配方放進兩個引擎，能用的 Drive 可能不同，因為那是引擎的參數決定的。

排程、重試和內容大小的限制都在 `DriveRuntimeConfig`，每個欄位和預設值見[設定檔](../reference/configuration.md)。

<a id="建立與管理-drive"></a>

## 建立與管理

建立和管理都透過 `TerrariumService`。在自己的程式裡，就是 `LocalTerrariumService(engine)`。Studio 用的也是它，所以行為和錯誤都一樣。

每次變更都要說是誰做的，也就是 **actor**，由你的程式提供。每次呼叫都會檢查它有沒有權限，光是拿著 service 物件不代表什麼都能做。

```python
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.terrarium.drive.models import ActorRef, DriveStatus
from kohakuterrarium.terrarium.drive.requests import CreateDriveRequest

worker = await engine.add_creature("@kt-biome/creatures/swe", start=True)
service = LocalTerrariumService(engine)

operator = ActorRef("service", "deploy-bot")   # "<kind>:<identity>"

view = await service.create_drive(
    CreateDriveRequest(
        kind="generic",
        title="Watch the deployment",
        scope_type="graph",                     # 或 "creature"
        scope_id=worker.graph_id,
        owner=operator,
        owner_scope="service",
        created_by=operator,
        spec={"instruction": "Monitor until the rollout is stable"},
        assignee_creature_id=worker.creature_id,
    ),
    graph_id=worker.graph_id,
    actor=operator,
    operator=True,          # 以管理者的身分對整個圖操作，會留下紀錄（見下面）
)
drive_id = view.record.drive_id
```

`create_drive` 和每一次變更都回傳 **`DriveView`**。裡面有 `record`、指派給誰（`assignee_creature_id`、`assignment_state`）、現在能不能用（`availability`）、會不會留下來（`durability`），以及這個 actor 能做的事（`allowed_actions`），做介面時照著它顯示按鈕就好。

<a id="actor所有權與-operator-旗標"></a>

### actor、擁有者和 operator

- Drive 的範圍是**一隻生物**、而且屬於呼叫的人時，不需要額外的權限。每隻生物都做得到，下面的工具也是這樣。
- 範圍是**整個圖**、指派給另一隻生物，或把 Drive 交給別人，都需要圖的權限。一般的 `user:` actor 沒有。你的程式可以傳 `operator=True` 來取得，每次都會留下紀錄；它不會讓任何生物變成特權。
- 指派**不等於**擁有。Drive 屬於別人時，被指派的生物可以讀它、回報進度、在它停下時讓它繼續、*提議*完成；不能修改、取消、改派或移除它。

<a id="讀更新轉換"></a>

### 讀取、更新、改變狀態

```python
from kohakuterrarium.terrarium.drive.requests import DrivePatch

# 讀取
view = await service.get_drive(drive_id, actor=operator)
views = await service.list_drives(
    actor=operator,
    statuses=frozenset({DriveStatus.ACTIVE, DriveStatus.WAITING}),
)

# 更新：expected_revision 必須是最新的，否則丟出 DriveConflictError
view = await service.update_drive(
    drive_id,
    DrivePatch(priority=5),
    expected_revision=view.record.revision,
    actor=operator,
)

# 改變狀態（還沒結束的那些狀態）
await service.transition_drive(
    drive_id, DriveStatus.PAUSED,
    expected_revision=view.record.revision, actor=operator,
)
await service.wake_drive(drive_id, actor=operator)     # 馬上給它一輪；停下或結束的也會重新開始

# 進度只會往後加（revision 不變）
await service.report_drive_progress(
    drive_id, summary="rollout at 40%", evidence={"pct": 40}, actor=operator,
)
```

每次變更都要帶 `expected_revision`，也可以帶 `idempotency_key`。別人已經先改過時會丟出 `DriveConflictError`；同一個 `idempotency_key` 用在不同的內容上會丟出 `DriveIdempotencyConflictError`。只有 `report_drive_progress` 不需要 `expected_revision`，因為它只會往後加。

<a id="propose--verify-完成"></a>

## 提議完成，再驗證

生物和 operator 都**不能**直接把 Drive 標成完成或失敗。它們只能**提議**，等該檢查的都檢查過了才算：

```python
view = await service.get_drive(drive_id, actor=operator)   # 喚醒時 revision 變了
result = await service.propose_drive_transition(
    drive_id, DriveStatus.COMPLETED,
    evidence={"tests": "green", "run": "ci#4821"},
    expected_revision=view.record.revision,
    actor=operator,
)

if isinstance(result, dict) and result.get("pending"):
    # 還在等驗證，或等另一方同意
    final = await service.approve_drive_proposal(
        result["proposal_id"], actor=operator, operator=True,
    )
else:
    final = result          # 一個 DriveView：提議直接被接受了
```

要不要驗證，由這種 Drive 自己決定。`generic` 會直接接受有權限的提議。其他種類可以要求某個驗證器、某一類 actor 同意，或由另一方同意。需要的驗證器不在時，一律**拒絕**，不會放行。引擎不判斷目標是不是真的達成了，只看提議有沒有權限、有沒有通過驗證。

<a id="自服務工具面向生物"></a>

## 生物自己用的工具

打開 Drive 之後，引擎裡**每隻**生物都有五個工具，特權生物再多一個。模型呼叫它們時，KT 知道是哪隻生物，每次都檢查權限，所以給一般生物也沒有問題。

| 工具 | 誰有 | 做什麼 |
|---|---|---|
| `drive_create` | 每隻生物 | 建立一個**自己的**Drive，範圍是自己，也指派給自己。 |
| `drive_status` | 每隻生物 | 列出自己和底下生物的 Drive，或用 `drive_id` 看其中一個。 |
| `drive_update` | 每隻生物 | 修改自己的 Drive。 |
| `drive_report` | 每隻生物 | 在自己的、或指派給自己的 Drive 上回報進度和證據。 |
| `drive_transition` | 每隻生物 | 改變自己或底下生物的 Drive 的狀態；讓指派給自己的繼續、等待或標成卡住；提議完成。 |
| `group_drive` | 只有特權生物 | 建立屬於整個圖的 Drive；在圖裡指派、改派、取消指派、換擁有者、喚醒、移除、修復，或重送沒送成的。 |

`group_drive` 用來管理整個圖，只有[特權生物](../concepts/multi-agent/privileged-node.md)有；特權生物衍生出來的生物沒有。打開 Drive 時，系統提示詞會多一小段，說明 Drive 是什麼，以及每一種該怎麼用。目前有哪些 Drive 不寫在提示詞裡，生物從送來的事件和 `drive_status` 知道。

<a id="你能倚靠和不能倚靠的投遞"></a>

## 什麼時候送到，會不會重複

Drive 要生物做事時，會送出一般的 `TriggerEvent`（`drive_ready`、`drive_resume`、`drive_recovery`），就像使用者說了一句話，生物做完一輪。每件事**至少送到一次**；同一件事重複送到時，KT 會認出來。

**但是不保證只做一次。** 有些工具絕對不能重複執行，這時請自己加上防重複的鍵，事件裡的 `delivery_id` 就是給你這樣用的。做到一半被打斷時，生物之後會收到一個事件，告訴它上一次*可能*已經做了一部分，先確認再繼續，不會叫它盲目重做。見[概念：Drive](../concepts/multi-agent/drive.md)。

<a id="持久化與-sidecar-檔案"></a>

## 存在哪裡

會不會留下來，要看圖的設定。建立之後看 `view.durability`，是 `"persistent"` 或 `"ephemeral"`：

| 設定 | 會不會留下來 |
|---|---|
| `Terrarium(session_dir=...)`，或接上了對話 | **persistent**：程式重新啟動後還在 |
| 沒有對話，也沒有 `drive_store` | **ephemeral**：生物停止後還在，引擎關閉就沒了 |
| `Terrarium(drive_store=...)` | **persistent**，和對話的對話分開存 |

有對話時，Drive**不**寫在 `.kohakutr` 檔案裡，而是寫在旁邊的另一個檔案：

```text
runs/run.kohakutr          <- 對話、事件、記憶
runs/run.kohakutr.drives   <- 驅力
```

所以有兩件事要知道：

- **搬對話時，兩個檔案要一起搬。** 只複製 `<name>.kohakutr`，Drive 就不會跟著過去；`<name>.kohakutr.drives` 也要複製。
- **對話的分支沒有 Drive。** 分支只複製 `.kohakutr`，這樣兩個分支就不會搶著做同一件事。圖合併或分開時，Drive 會跟著走。

你要求留下來、但沒有地方可以存時，建立引擎就會失敗（`DrivePersistenceRequiredError`），不會等到 Drive 已經在跑了才出錯。

<a id="resume-與校正"></a>

## 恢復

`Terrarium.resume(...)` 接受和建立時**一樣的**Drive 參數，打開存下的 Drive，再和現在的圖對一遍。配方不會建立 Drive，所以恢復時也不會多出新的。

```python
await engine.shutdown()        # 一個檔案同時只能由一個引擎開著

engine = await Terrarium.resume(
    "runs/run.kohakutr",
    drive_config=DriveRuntimeConfig(enabled=True),
    drive_registrations=default_registrations(),
)
```

恢復時，要等[生物完全準備好](../concepts/multi-agent/drive.md)才會送出 Drive 的事件：對話、記憶、外掛和對話都還原了，圖也接好了，生物啟動了，啟動時的觸發器也做完了。這之後才核對指派、繼續送：上次好好停下的用 `drive_resume`，做到一半被打斷的用 `drive_recovery`，並提醒它可能已經做了一部分。

這個引擎沒有打開某一種 Drive 時，存下的**不會**刪掉。它只是暫時不送，`availability` 會寫 `registration_disabled`、`registration_unavailable` 或 `registration_incompatible`，仍然看得到；打開相容的那一種之後就會繼續。見[概念：Drive](../concepts/multi-agent/drive.md)。

<a id="生態瓶不會做什麼"></a>

## 引擎不會做的事

- **不替生物想。** 引擎只回答有確定答案的問題：這是不是最新的 revision？被指派的生物在執行嗎？`not_before` 過了嗎？目標有沒有達成、計畫好不好、下一步做什麼，它都不判斷。
- **不會自己把 Drive 標成完成。** 額度用完或出錯時，它可能暫停或卡住；要變成 `completed`，一定要有權限、通過驗證的提議。
- **不會還原已經做過的事。** 取消 Drive 只是以後不再送，先前幾輪做的事還在。

## 延伸閱讀

- [概念：Drive](../concepts/multi-agent/drive.md)：背後的想法。
- [Drive 與 /goal](goal.md)：用 Drive 做成的 `/goal`。
- [設定檔](../reference/configuration.md)：`DriveRuntimeConfig` 的欄位、`drive-settings.yaml`，以及套件 manifest 的 `drive_registrations:`。
- [生態瓶](terrariums.md)：執行這一切的引擎。
- `kohakuterrarium.terrarium.drive.goal` 和 `kohakuterrarium.terrarium.drive.goal_plugin`：`/goal` 的程式碼，完全用這一頁的介面寫成，可以拿來參考。
