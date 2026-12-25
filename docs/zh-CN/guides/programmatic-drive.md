---
title: 从 Python 使用驱力
summary: 在 Python 程序里直接使用驱力（Drive）：打开它、创建和管理、提议完成、存在哪里、怎么恢复。不需要 Studio。
tags:
  - guides
  - drive
  - programmatic
---

# 从 Python 使用驱力

这一页给想在 Python 里直接使用[驱力](../concepts/multi-agent/drive.md)（Drive）的人。你自己创建一个 `Terrarium`，把驱力的设置当成参数传进去，再通过引擎的 `TerrariumService` 创建和管理。这里不会读 `~/.kohakuterrarium`，也用不到 Studio。[`kt`](../reference/cli.md)、网页和 TUI 下面用的是同一套东西，只是参数从[配置文件](../reference/configuration.md)来。

只想知道驱力是什么，先读[概念：驱力](../concepts/multi-agent/drive.md)。想用 `/goal`，看[驱力与 /goal](goal.md)，它就是用这一页的东西做成的。

<a id="引擎的运行时"></a>

## 打开和设置

每个 `Terrarium` 都能用驱力，一开始就有 `generic` 和 `goal` 两种。`drive_config` 调整设置，`drive_registrations` 决定有哪几种：

```python
import asyncio

from kohakuterrarium import Terrarium
from kohakuterrarium.terrarium.drive.config import (
    DriveRuntimeConfig,
    default_registrations,
)


async def main():
    async with Terrarium(
        session_dir="runs/",                       # 会话自动存档，驱力也会保存下来
        drive_config=DriveRuntimeConfig(max_active_per_creature=2),
        drive_registrations=default_registrations(),  # generic 与 goal，和不写时相同
    ) as engine:
        assert engine.drives is not None
        ...

asyncio.run(main())
```

- **`DriveRuntimeConfig(enabled=False)`** 会整个关掉：没有工具、没有提示词、不会发出任何东西，`engine.drives` 是 `None`。
- 开着的时候，**`drive_registrations=[]` 是错的**。引擎不会去找包里有什么：要用包带来的种类，就把它的实例传进来。
- 启动任何生物之前会先检查，`name` 重复或 `kind` 冲突都直接报错。
- 其他创建引擎的写法也都接受这三个参数：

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

配方里没有驱力的字段（见[配方只管图的结构](terrariums.md)）。同一份配方放进两个引擎，能用的驱力可能不同，因为那是引擎的参数决定的。

调度、重试和内容大小的限制都在 `DriveRuntimeConfig`，每个字段和默认值见[配置文件](../reference/configuration.md)。

<a id="创建与管理-drive"></a>

## 创建与管理

创建和管理都通过 `TerrariumService`。在自己的程序里，就是 `LocalTerrariumService(engine)`。Studio 用的也是它，所以行为和错误都一样。

每次变更都要说是谁做的，也就是 **actor**，由你的程序提供。每次调用都会检查它有没有权限，光是拿着 service 对象不代表什么都能做。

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
    operator=True,          # 以管理者的身份对整个图操作，会留下记录（见下面）
)
drive_id = view.record.drive_id
```

`create_drive` 和每一次变更都返回 **`DriveView`**。里面有 `record`、指派给谁（`assignee_creature_id`、`assignment_state`）、现在能不能用（`availability`）、会不会留下来（`durability`），以及这个 actor 能做的事（`allowed_actions`），做界面时照着它显示按钮就好。

<a id="actor所有权与-operator-标志"></a>

### actor、拥有者和 operator

- 驱力的范围是**一只生物**、而且属于调用的人时，不需要额外的权限。每只生物都做得到，下面的工具也是这样。
- 范围是**整个图**、指派给另一只生物，或把驱力交给别人，都需要图的权限。一般的 `user:` actor 没有。你的程序可以传 `operator=True` 来取得，每次都会留下记录；它不会让任何生物变成特权。
- 指派**不等于**拥有。驱力属于别人时，被指派的生物可以读它、回报进度、在它停下时让它继续、*提议*完成；不能修改、取消、改派或移除它。

<a id="读更新转换"></a>

### 读取、更新、改变状态

```python
from kohakuterrarium.terrarium.drive.requests import DrivePatch

# 读取
view = await service.get_drive(drive_id, actor=operator)
views = await service.list_drives(
    actor=operator,
    statuses=frozenset({DriveStatus.ACTIVE, DriveStatus.WAITING}),
)

# 更新：expected_revision 必须是最新的，否则抛出 DriveConflictError
view = await service.update_drive(
    drive_id,
    DrivePatch(priority=5),
    expected_revision=view.record.revision,
    actor=operator,
)

# 改变状态（还没结束的那些状态）
await service.transition_drive(
    drive_id, DriveStatus.PAUSED,
    expected_revision=view.record.revision, actor=operator,
)
await service.wake_drive(drive_id, actor=operator)     # 马上给它一轮；停下或结束的也会重新开始

# 进度只会往后加（revision 不变）
await service.report_drive_progress(
    drive_id, summary="rollout at 40%", evidence={"pct": 40}, actor=operator,
)
```

每次变更都要带 `expected_revision`，也可以带 `idempotency_key`。别人已经先改过时会抛出 `DriveConflictError`；同一个 `idempotency_key` 用在不同的内容上会抛出 `DriveIdempotencyConflictError`。只有 `report_drive_progress` 不需要 `expected_revision`，因为它只会往后加。

<a id="propose--verify-完成"></a>

## 提议完成，再验证

生物和 operator 都**不能**直接把驱力标成完成或失败。它们只能**提议**，等该检查的都检查过了才算：

```python
view = await service.get_drive(drive_id, actor=operator)   # 唤醒时 revision 变了
result = await service.propose_drive_transition(
    drive_id, DriveStatus.COMPLETED,
    evidence={"tests": "green", "run": "ci#4821"},
    expected_revision=view.record.revision,
    actor=operator,
)

if isinstance(result, dict) and result.get("pending"):
    # 还在等验证，或等另一方同意
    final = await service.approve_drive_proposal(
        result["proposal_id"], actor=operator, operator=True,
    )
else:
    final = result          # 一个 DriveView：提议直接被接受了
```

要不要验证，由这种驱力自己决定。`generic` 会直接接受有权限的提议。其他种类可以要求某个验证器、某一类 actor 同意，或由另一方同意。需要的验证器不在时，一律**拒绝**，不会放行。引擎不判断目标是不是真的达成了，只看提议有没有权限、有没有通过验证。

<a id="自服务工具面向生物"></a>

## 生物自己用的工具

打开驱力之后，引擎里**每只**生物都有五个工具，特权生物再多一个。模型调用它们时，KT 知道是哪只生物，每次都检查权限，所以给一般生物也没有问题。

| 工具 | 谁有 | 做什么 |
|---|---|---|
| `drive_create` | 每只生物 | 创建一个**自己的**驱力，范围是自己，也指派给自己。 |
| `drive_status` | 每只生物 | 列出自己和下面生物的驱力，或用 `drive_id` 看其中一个。 |
| `drive_update` | 每只生物 | 修改自己的驱力。 |
| `drive_report` | 每只生物 | 在自己的、或指派给自己的驱力上回报进度和证据。 |
| `drive_transition` | 每只生物 | 改变自己或下面生物的驱力的状态；让指派给自己的继续、等待或标成卡住；提议完成。 |
| `group_drive` | 只有特权生物 | 创建属于整个图的驱力；在图里指派、改派、取消指派、换拥有者、唤醒、移除、修复，或重送没送成的。 |

`group_drive` 用来管理整个图，只有[特权生物](../concepts/multi-agent/privileged-node.md)有；特权生物派生出来的生物没有。打开驱力时，系统提示词会多一小段，说明驱力是什么，以及每一种该怎么用。目前有哪些驱力不写在提示词里，生物从送来的事件和 `drive_status` 知道。

<a id="你能倚靠和不能倚靠的投递"></a>

## 什么时候送到，会不会重复

驱力要生物做事时，会发出一般的 `TriggerEvent`（`drive_ready`、`drive_resume`、`drive_recovery`），就像用户说了一句话，生物做完一轮。每件事**至少送到一次**；同一件事重复送到时，KT 会认出来。

**但是不保证只做一次。** 有些工具绝对不能重复运行，这时请自己加上防重复的键，事件里的 `delivery_id` 就是给你这样用的。做到一半被打断时，生物之后会收到一个事件，告诉它上一次*可能*已经做了一部分，先确认再继续，不会叫它盲目重做。见[概念：驱力](../concepts/multi-agent/drive.md)。

<a id="持久化与-sidecar-文件"></a>

## 存在哪里

会不会留下来，要看图的设置。创建之后看 `view.durability`，是 `"persistent"` 或 `"ephemeral"`：

| 设置 | 会不会留下来 |
|---|---|
| `Terrarium(session_dir=...)`，或接上了会话 | **persistent**：程序重新启动后还在 |
| 没有会话，也没有 `drive_store` | **ephemeral**：生物停止后还在，引擎关闭就没了 |
| `Terrarium(drive_store=...)` | **persistent**，和对话的会话分开存 |

有会话时，驱力**不**写在 `.kohakutr` 文件里，而是写在旁边的另一个文件：

```text
runs/run.kohakutr          <- 对话、事件、记忆
runs/run.kohakutr.drives   <- 驱力
```

所以有两件事要知道：

- **搬会话时，两个文件要一起搬。** 只复制 `<name>.kohakutr`，驱力就不会跟着过去；`<name>.kohakutr.drives` 也要复制。
- **会话的分支没有驱力。** 分支只复制 `.kohakutr`，这样两个分支就不会抢着做同一件事。图合并或分开时，驱力会跟着走。

你要求留下来、但没有地方可以存时，创建引擎就会失败（`DrivePersistenceRequiredError`），不会等到驱力已经在跑了才出错。

<a id="resume-与校正"></a>

## 恢复

`Terrarium.resume(...)` 接受和创建时**一样的**驱力参数，打开存下的驱力，再和现在的图对一遍。配方不会创建驱力，所以恢复时也不会多出新的。

```python
await engine.shutdown()        # 一个文件同时只能由一个引擎开着

engine = await Terrarium.resume(
    "runs/run.kohakutr",
    drive_config=DriveRuntimeConfig(enabled=True),
    drive_registrations=default_registrations(),
)
```

恢复时，要等[生物完全准备好](../concepts/multi-agent/drive.md)才会发出驱力的事件：对话、记忆、插件和会话都还原了，图也接好了，生物启动了，启动时的触发器也做完了。这之后才核对指派、继续送：上次好好停下的用 `drive_resume`，做到一半被打断的用 `drive_recovery`，并提醒它可能已经做了一部分。

这个引擎没有打开某一种驱力时，存下的**不会**删掉。它只是暂时不送，`availability` 会写 `registration_disabled`、`registration_unavailable` 或 `registration_incompatible`，仍然看得到；打开兼容的那一种之后就会继续。见[概念：驱力](../concepts/multi-agent/drive.md)。

<a id="terrarium-不会做什么"></a>

## 引擎不会做的事

- **不替生物想。** 引擎只回答有确定答案的问题：这是不是最新的 revision？被指派的生物在运行吗？`not_before` 过了吗？目标有没有达成、计划好不好、下一步做什么，它都不判断。
- **不会自己把驱力标成完成。** 额度用完或出错时，它可能暂停或卡住；要变成 `completed`，一定要有权限、通过验证的提议。
- **不会还原已经做过的事。** 取消驱力只是以后不再送，先前几轮做的事还在。

## 延伸阅读

- [概念：驱力](../concepts/multi-agent/drive.md)：背后的想法。
- [驱力与 /goal](goal.md)：用驱力做成的 `/goal`。
- [配置文件](../reference/configuration.md)：`DriveRuntimeConfig` 的字段、`drive-settings.yaml`，以及包 manifest 的 `drive_registrations:`。
- [生态瓶](terrariums.md)：运行这一切的引擎。
- `kohakuterrarium.terrarium.drive.goal` 和 `kohakuterrarium.terrarium.drive.goal_plugin`：`/goal` 的代码，完全用这一页的界面写成，可以拿来参考。
