---
title: 從 Python 使用 Drive
summary: 在 Python 裡直接用 Drive：打開、建立和管理、提議完成、存在哪、怎麼恢復。不需要 Studio。
tags:
  - guides
  - drive
  - programmatic
---

# 從 Python 使用 Drive

這一頁給想在 Python 裡直接用 [Drive](../concepts/multi-agent/drive.md) 的人。你自己建 `Terrarium`、把 Drive 設定當參數傳進去，再透過引擎的 `TerrariumService` 建立和管理。這裡不讀 `~/.kohakuterrarium`，也用不到 Studio。[`kt`](../reference/cli.md)、網頁和 TUI 底下用同一套，只是參數從[設定檔](../reference/configuration.md)來。

只想知道 Drive 是什麼，先看[概念：Drive](../concepts/multi-agent/drive.md)。想用 `/goal` 看 [目標，以及自己會繼續做的工作](goal.md)，它就是用這一頁的東西做的。

<a id="引擎的執行期"></a>

## 打開和設定

每個 `Terrarium` 都能用 Drive，一開始有 `generic` 和 `goal` 兩種。`drive_config` 調設定，`drive_registrations` 決定有哪幾種：

```python
import asyncio

from kohakuterrarium import Terrarium
from kohakuterrarium.terrarium.drive.config import (
    DriveRuntimeConfig,
    default_registrations,
)


async def main():
    async with Terrarium(
        session_dir="runs/",                       # 對話自動存檔，Drive 也會存下來
        drive_config=DriveRuntimeConfig(max_active_per_creature=2),
        drive_registrations=default_registrations(),  # generic 與 goal，和不寫時相同
    ) as engine:
        assert engine.drives is not None
        ...

asyncio.run(main())
```

- **`DriveRuntimeConfig(enabled=False)`** 整個關掉：沒有工具、沒有提示詞、不送任何東西，`engine.drives` 是 `None`。
- 開著時 **`drive_registrations=[]` 是錯的**。引擎不會自己找套件裡有什麼：要用套件帶的種類，把它的實例傳進來。
- 啟動任何生物前先檢查，`name` 重複或 `kind` 衝突直接報錯。
- 其他建引擎的寫法也接受這三個參數：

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

配方沒有 Drive 欄位（見[配方只管圖的結構](terrariums.md)）。同一份配方放進兩個引擎，能用的 Drive 可能不同，因為那是引擎參數決定的。

排程、重試和內容大小的限制都在 `DriveRuntimeConfig`，每個欄位和預設值見[設定檔](../reference/configuration.md)。

<a id="建立與管理-drive"></a>

## 建立與管理

建立和管理都透過 `TerrariumService`。自己的程式裡就是 `LocalTerrariumService(engine)`。Studio 用的也是它，所以行為和錯誤一樣。

每次變更都要說是誰做的，也就是 **actor**，由你的程式給。每次呼叫都檢查權限，光拿著 service 物件不代表什麼都能做。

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

`create_drive` 和每次變更都回傳 **`DriveView`**：裡面有 `record`、指派給誰（`assignee_creature_id`、`assignment_state`）、現在能不能用（`availability`）、會不會留下（`durability`），以及這個 actor 能做什麼（`allowed_actions`），做介面時照它顯示按鈕就好。

<a id="actor所有權與-operator-旗標"></a>

### actor、擁有者和 operator

- Drive 範圍是**一隻生物**且屬於呼叫者時不需要額外權限。每隻生物都做得到，下面的工具也是。
- 範圍是**整個圖**、指派給別隻生物、或把 Drive 交給別人，都需要圖的權限。一般 `user:` actor 沒有。你的程式可以傳 `operator=True` 拿到，每次留紀錄；它不會讓任何生物變特權。
- 指派**不等於**擁有。Drive 屬於別人時，被指派的生物能讀、回報進度、停下時讓它繼續、*提議*完成；不能改、取消、改派或移除。

<a id="讀更新轉換"></a>

### 讀取、更新、改狀態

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

每次變更都要帶 `expected_revision`，也可以帶 `idempotency_key`。別人先改過時丟 `DriveConflictError`；同一個 `idempotency_key` 用在不同內容丟 `DriveIdempotencyConflictError`。只有 `report_drive_progress` 不要 `expected_revision`，因為它只往後加。

<a id="propose--verify-完成"></a>

## 提議完成，再驗證

生物和 operator 都**不能**直接把 Drive 標成完成或失敗，只能**提議**，該檢查的都過了才算：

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

要不要驗證由這種 Drive 決定。`generic` 直接接受有權限的提議。其他種類可以要求某個驗證器、某類 actor 同意，或由另一方同意。需要的驗證器不在時一律**拒絕**，不放行。引擎不判斷目標是否真的達成，只看提議有沒有權限、過不過驗證。

<a id="自服務工具面向生物"></a>

## 生物自己用的工具

打開 Drive 後，引擎裡**每隻**生物有五個工具，特權生物多一個。模型呼叫時 KT 知道是哪隻、每次檢查權限，所以給一般生物也沒問題。

| 工具 | 誰有 | 做什麼 |
|---|---|---|
| `drive_create` | 每隻生物 | 建一個**自己的** Drive，範圍是自己、指派給自己。 |
| `drive_status` | 每隻生物 | 列自己和它開出來的生物的 Drive，或用 `drive_id` 看一個。 |
| `drive_update` | 每隻生物 | 改自己的 Drive。 |
| `drive_report` | 每隻生物 | 在自己的或指派給自己的 Drive 上回報進度和證據。 |
| `drive_transition` | 每隻生物 | 改自己或它開出來的生物的 Drive 狀態；讓指派給自己的繼續、等待或標卡住；提議完成。 |
| `group_drive` | 只有特權生物 | 建整個圖的 Drive；在圖裡指派、改派、取消指派、換擁有者、喚醒、移除、修復，或重送沒送到的。 |

`group_drive` 管整個圖，只有[特權生物](../concepts/multi-agent/privileged-node.md)有；特權生物開出來的生物沒有。打開 Drive 後系統提示詞多一小段，說明 Drive 是什麼、每一種怎麼用。目前有哪些 Drive 不寫在提示詞，生物從送來的事件和 `drive_status` 知道。

<a id="你能倚靠和不能倚靠的投遞"></a>

## 什麼時候送到、會不會重複

Drive 要生物做事時送一般的 `TriggerEvent`（`drive_ready`、`drive_resume`、`drive_recovery`），像使用者講了一句話，生物做一輪。每件事**至少送一次**；重複送到時 KT 認得出來。

**但不保證只做一次。** 有些工具絕對不能重跑，請自己加防重複的鍵，事件裡的 `delivery_id` 就是給你用的。做到一半被打斷時，生物之後會收到事件，告訴它上次*可能*做了一部分，先確認再繼續，不叫它盲目重做。見[概念：Drive](../concepts/multi-agent/drive.md)。

<a id="持久化與-sidecar-檔案"></a>

## 存在哪裡

會不會留下看圖的設定。建立後看 `view.durability`，是 `"persistent"` 或 `"ephemeral"`：

| 設定 | 會不會留下來 |
|---|---|
| `Terrarium(session_dir=...)`，或接上了對話 | **persistent**：程式重啟後還在 |
| 沒有對話、也沒 `drive_store` | **ephemeral**：生物停後還在，引擎關掉就沒了 |
| `Terrarium(drive_store=...)` | **persistent**，和對話分開存 |

有對話時，Drive **不**寫在 `.kohakutr` 裡，而是寫在旁邊另一個檔案：

```text
runs/run.kohakutr          <- 對話、事件、記憶
runs/run.kohakutr.drives   <- Drive
```

所以有兩件事要知道：

- **搬紀錄時兩個檔案一起搬。** 只複製 `<name>.kohakutr`，Drive 不會跟過去；`<name>.kohakutr.drives` 也要複製。
- **對話的分支沒有 Drive。** 分支只複製 `.kohakutr`，兩個分支才不會搶著做同一件事。圖合併或分開時 Drive 會跟著走。

你要求留下、卻沒地方存時，建引擎就失敗（`DrivePersistenceRequiredError`），不會等 Drive 跑起來才出錯。

<a id="resume-與校正"></a>

## 恢復

`Terrarium.resume(...)` 接受跟建立時**一樣的** Drive 參數，打開存下的 Drive，再和目前的圖對一遍。配方不建 Drive，所以恢復時不會多出新的。

```python
await engine.shutdown()        # 一個檔案同時只能由一個引擎開著

engine = await Terrarium.resume(
    "runs/run.kohakutr",
    drive_config=DriveRuntimeConfig(enabled=True),
    drive_registrations=default_registrations(),
)
```

恢復時要等[生物完全準備好](../concepts/multi-agent/drive.md)才送 Drive 事件：對話、記憶、外掛和對話紀錄都還原、圖接好、生物啟動、啟動時的觸發器也跑完。之後才核對指派、繼續送：上次正常停的用 `drive_resume`，做到一半被打斷的用 `drive_recovery`，並提醒它可能做了一部分。

引擎沒開某一種 Drive 時，存下的**不會**刪。只是暫時不送，`availability` 寫 `registration_disabled`、`registration_unavailable` 或 `registration_incompatible`，仍然看得到；打開相容的那種後繼續。見[概念：Drive](../concepts/multi-agent/drive.md)。

<a id="生態瓶不會做什麼"></a>

## 引擎不做的事

- **不替生物想。** 引擎只答有確定答案的問題：是不是最新 revision？被指派的生物在跑嗎？`not_before` 過了嗎？目標達成沒、計畫好不好、下一步做什麼，它都不判斷。
- **不會自己把 Drive 標完成。** 額度用完或出錯時可能暫停或卡住；要變 `completed` 一定要有權限、過驗證的提議。
- **不會還原做過的事。** 取消 Drive 只是之後不再送，先前幾輪做的還在。

## 延伸閱讀

- [概念：Drive](../concepts/multi-agent/drive.md)：背後的想法。
- [目標，以及自己會繼續做的工作](goal.md)：用 Drive 做的 `/goal`。
- [設定檔](../reference/configuration.md)：`DriveRuntimeConfig` 欄位、`drive-settings.yaml`，以及套件 manifest 的 `drive_registrations:`。
- [生態瓶](terrariums.md)：跑這一切的引擎。
- `kohakuterrarium.terrarium.drive.goal` 和 `kohakuterrarium.terrarium.drive.goal_plugin`：`/goal` 的程式碼，完全用這一頁的介面寫，可當參考。
