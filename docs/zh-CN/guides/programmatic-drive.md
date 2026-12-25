---
title: 从 Python 使用 Drive
summary: 在 Python 里直接驱动 Drive 运行时：显式配置引擎、自助工具、提议并验证完成、旁挂的持久化文件，以及恢复，完全不依赖 Studio。
tags:
  - guides
  - drive
  - programmatic
---

# 从 Python 使用 Drive

适合直接从 Python 操作 [Drive 运行时](../concepts/multi-agent/drive.md)的人。这是底层路径，不经过 Studio：你用显式的 Drive 参数创建 `Terrarium`，再通过引擎的 `TerrariumService` 创建和管理 Drive。这里不会读 `~/.kohakuterrarium`，也不向 Studio 要任何东西。托管的几个界面（[`kt`](../reference/cli.md)、网页、TUI）都架在它*上面*，从 [Drive 设置](../reference/configuration.md#drive-设置-drive-settingsyaml)里解析出同样的显式参数。

只想了解概念，先读[概念 / Drive](../concepts/multi-agent/drive.md)。想要 `/goal`，它是在这一页全部内容之上组合出来的，见 [Drive 与 /goal](goal.md)。

<a id="引擎的运行时"></a>

## 打开和设置

每个 `Terrarium` 都有 Drive 运行时，带 `generic` 和 `goal` 两种。`drive_config` 调参数，`drive_registrations` 选种类：

```python
import asyncio

from kohakuterrarium import Terrarium
from kohakuterrarium.terrarium.drive.config import (
    DriveRuntimeConfig,
    default_registrations,
)


async def main():
    async with Terrarium(
        session_dir="runs/",                       # autosession: Drives persist
        drive_config=DriveRuntimeConfig(max_active_per_creature=2),
        drive_registrations=default_registrations(),  # generic and goal, as without it
    ) as engine:
        assert engine.drives is not None
        ...

asyncio.run(main())
```

- **`DriveRuntimeConfig(enabled=False)` 会把运行时整个去掉**：没有管理器、工具、提示词和分发器，`engine.drives` 是 `None`。
- 运行时开着时，**传空的 `drive_registrations=[]` 会报错。** 引擎从不扫描包：包里的种类要你自己传实例进来。
- 任何生物启动之前，先做注册冲突检查（`name` 重复或 `kind` 冲突都是硬错误）。
- 其他几个便捷构造方法也接收这三个参数：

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

配方对象不变，配方里从来没有 Drive 字段（见[配方只描述团队结构](terrariums.md#recipe-只管图结构)）。同一份配方套到两个引擎上，Drive 能力可以不同，差别来自引擎参数，不是配方。

调度、重试、payload 大小这些限制都在 `DriveRuntimeConfig` 里；每个字段和默认值见[配置参考](../reference/configuration.md#runtime-字段)。

<a id="创建与管理-drive"></a>

## 创建与管理

Drive 记录的创建和管理都走 `TerrariumService`。嵌入式调用方用 `LocalTerrariumService(engine)`。Studio 用的也是这个接口，所以你的代码和托管界面行为一致，抛的也是同一套带类型的错误。

每个修改操作都要带一个 **actor**，由你从自己可信的上下文里给；管理器在每次调用时重新检查权限，所以拿到 service 对象本身不等于有权限。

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
        scope_type="graph",                     # or "creature"
        scope_id=worker.graph_id,
        owner=operator,
        owner_scope="service",
        created_by=operator,
        spec={"instruction": "Monitor until the rollout is stable"},
        assignee_creature_id=worker.creature_id,
    ),
    graph_id=worker.graph_id,
    actor=operator,
    operator=True,          # audited graph-authority elevation (see below)
)
drive_id = view.record.drive_id
```

`create_drive`（以及每个修改操作）返回一个 **`DriveView`**：里面有 `record`、它的 `assignee_creature_id` / `assignment_state`、推导出来的 `availability` 和 `durability`，还有按 actor 算好的 `allowed_actions` 元组，界面可以照着它渲染按钮，不用猜权限。

<a id="actor所有权与-operator-标志"></a>

### actor、所有权和 operator 标志

- 调用方自己拥有、范围是**单只生物**的 Drive，不需要提权：任何生物都有这个基本能力（下面的自助工具也是如此）。
- 创建**整图**范围的 Drive、指派给别的生物、转移所有权，属于图级权限操作。普通的 `user:` actor 没有这个权限；可信的嵌入式调用方传 `operator=True`，管理器把它当作一次显式的、留审计记录的提权，绝不当作生物特权。
- 指派**不等于**拥有。被指派别人所有的 Drive 的生物，可以读它、报进度、在它停了时让它重新跑起来、*提议*完成，但不能改写、取消、改派或废弃它。

<a id="读更新转换"></a>

### 读取、更新、状态切换

```python
from kohakuterrarium.terrarium.drive.requests import DrivePatch

# read
view = await service.get_drive(drive_id, actor=operator)
views = await service.list_drives(
    actor=operator,
    statuses=frozenset({DriveStatus.ACTIVE, DriveStatus.WAITING}),
)

# CAS update — expected_revision must match or DriveConflictError is raised
view = await service.update_drive(
    drive_id,
    DrivePatch(priority=5),
    expected_revision=view.record.revision,
    actor=operator,
)

# non-terminal control transitions
await service.transition_drive(
    drive_id, DriveStatus.PAUSED,
    expected_revision=view.record.revision, actor=operator,
)
await service.wake_drive(drive_id, actor=operator)     # a turn now; also resumes / starts again

# append-only progress (no revision bump)
await service.report_drive_progress(
    drive_id, summary="rollout at 40%", evidence={"pct": 40}, actor=operator,
)
```

每个正式的修改操作都要带 `expected_revision`（乐观并发），也可以带 `idempotency_key`。revision 过时会抛 `DriveConflictError`；同一个幂等键配不同的 payload 会抛 `DriveIdempotencyConflictError`。`report_drive_progress` 是只追加的例外，不收 `expected_revision`。

<a id="propose--verify-完成"></a>

## 提议完成与验证

生物（或 operator）**不会**直接写入终态。完成和失败都要先发**提议**，这样注册项的校验器和必需的验证器先跑一遍：

```python
view = await service.get_drive(drive_id, actor=operator)   # waking changed the revision
result = await service.propose_drive_transition(
    drive_id, DriveStatus.COMPLETED,
    evidence={"tests": "green", "run": "ci#4821"},
    expected_revision=view.record.revision,
    actor=operator,
)

if isinstance(result, dict) and result.get("pending"):
    # a required verifier / two-party approval is pending
    final = await service.approve_drive_proposal(
        result["proposal_id"], actor=operator, operator=True,
    )
else:
    final = result          # a DriveView: the proposal was accepted outright
```

用什么验证方式由注册项决定。`generic` 直接接受有权限的提议。其他种类可以要求指定的验证器、指定类别的 actor 批准，或另一方的双人批准；必需的验证器缺失时**一律拒绝**，绝不放行。生态瓶从不判断目标是否真的达成，只把经过授权、通过验证的提议换来的状态切换应用上去。

<a id="自服务工具面向生物"></a>

## 自助工具（给生物用）

开启 Drive 的生态瓶会给它托管的**每只**生物注入五个通用 Drive 工具，特权生物再加一个。模型调用的就是这些工具；它们从工具上下文里解析出 actor，每次调用都检查所有者 / 范围 / ACL 和注册项是否可用，所以放在非特权生物上也安全（有这个工具不等于有权限）。

| 工具 | 谁有 | 做什么 |
|---|---|---|
| `drive_create` | 每只生物 | 创建一个**归你自己**的 Drive，范围和指派对象都是自己。 |
| `drive_status` | 每只生物 | 列出自己的和下属生物的 Drive，或用 `drive_id` 取一个。 |
| `drive_update` | 每只生物 | 以 CAS 方式更新自己拥有的 Drive。 |
| `drive_report` | 每只生物 | 给自己拥有或被指派的 Drive 追加进度和证据。 |
| `drive_transition` | 每只生物 | 改自己或下属生物的 Drive 状态；让被指派的 Drive 重新运行、等待或卡住；提议完成。 |
| `group_drive` | 仅特权生物 | 创建归整个图所有的 Drive；在图内指派 / 改派 / 取消指派、转移所有权、唤醒、废弃、修复，或重放死信。 |

`group_drive` 是[特权生物](../concepts/multi-agent/privileged-node.md)管理整个图的接口；特权生物创建的帮手拿不到它。运行时开着时，引擎还会注入一小段提示词（通用的 Drive 约定，加上每个*已启用*注册项的说明，按名字排序）；当前的 Drive 记录绝不倒进提示词，它们以事件形式送达，或用 `drive_status` 查。

<a id="你能倚靠和不能倚靠的投递"></a>

## 投递：什么能指望，什么不能

Drive 变成具体的活时，是一个普通的 `TriggerEvent`（`drive_ready` / `drive_resume` / `drive_recovery`），走生物的公开入口，像任何一轮一样结算。保证是**至少一次**，按投递 ID、revision、生命周期 epoch、指派 ID 和就绪代次做逻辑去重。

**不保证恰好一次。** 有副作用的工具如果绝不能重复执行，给它自己的幂等键；投递上下文里的 `delivery_id` 就是干这个的。一次尝试被打断后，生物会收到恢复事件，告诉它上次尝试的副作用*可能*已经执行了，重做之前先核对；绝不会让它盲目重放。见[投递](../concepts/multi-agent/drive.md#投递至少一次逻辑去重)。

<a id="持久化与-sidecar-文件"></a>

## 持久化与旁挂文件

持久性取决于图的配置，创建结果里用 `view.durability` 告诉你（`"persistent"` 或 `"ephemeral"`）：

| 配置 | 持久性 |
|---|---|
| `Terrarium(session_dir=...)` / 挂了对话记录 | **persistent**：进程重启后能恢复 |
| 没有对话记录，也没有 `drive_store` | **ephemeral**：生物停止后还在，引擎关闭就没了 |
| `Terrarium(drive_store=...)` | **persistent**，和对话记录无关 |

挂了对话记录时，Drive 仓库**不**写进 `.kohakutr` 文件，而是放在和记录配对的专用**旁挂**文件（sidecar）里：

```text
runs/run.kohakutr          <- conversation, events, memory (KohakuVault)
runs/run.kohakutr.drives   <- the Drive repository (its own SQLite database)
```

因此有两点要提前考虑：

- **持久的 Drive 跟着旁挂文件走。** 复制或移动记录文件又想带上 Drive，要把 `<name>.kohakutr.drives` 和 `<name>.kohakutr` 一起复制。单独的 `.kohakutr` 不带任何 Drive 状态。
- **给对话开分支，Drive 不会跟过去。** 分支只复制 `.kohakutr`，所以天生没有 Drive，避免两个分支改同一件任务。合并和拆分则通过行复制 hook 显式带上 Drive。

要求持久化但找不到持久化后端时，引擎构造时就失败（`DrivePersistenceRequiredError`），不会等到 Drive 已经跑起来了才出错。

<a id="resume-与校正"></a>

## 恢复与对账

`Terrarium.resume(...)` 接收和构造函数**相同**的显式 Drive 参数，从旁挂文件打开保存的 Drive 状态并对账。它从不重新套用“配方里的初始 Drive”，因为根本没这东西：配方从不创建 Drive。

```python
await engine.shutdown()        # one engine at a time has a session file open

engine = await Terrarium.resume(
    "runs/run.kohakutr",
    drive_config=DriveRuntimeConfig(enabled=True),
    drive_registrations=default_registrations(),
)
```

恢复时，生物过了[恢复屏障](../concepts/multi-agent/drive.md#恢复屏障)之前不投递任何 Drive：聊天记录、记忆、插件、对话状态已还原，Drive 仓库已挂上，拓扑已重放，生物已启动，启动触发器已处理完。之后管理器才核对指派，把仍然有效的 Drive 重新送进来：干净停止的用 `drive_resume`，跑到一半被打断的用 `drive_recovery`（带“副作用可能已执行”的提醒）。

恢复出的 Drive 所属注册项在这个引擎上没启用时，记录**不会**被删除或降级：它变成不投递，推导出的 availability 是 `registration_disabled` / `registration_unavailable` / `registration_incompatible`，仍可查看，一旦启用兼容的注册项就立刻对账。见[当注册项被禁用或不可用](../concepts/multi-agent/drive.md#当注册项被禁用或不可用)。

<a id="terrarium-不会做什么"></a>

<a id="terrarium-不做的事"></a>

## 生态瓶不做的事

- **不对 Drive 做推理。** 引擎只回答有确定答案的问题（revision 是不是最新的？被指派的生物在运行吗？`not_before` 过了没有？）。目标达成没有、计划好不好、生物下一步该做什么，它从不判断。
- **不会自己把 Drive 标成完成。** 预算和错误可以让 Drive 暂停或卡住，但没有任何东西会悄悄标完成。`completed` 要有经过授权、验证通过的提议。
- **不回滚副作用。** 取消 Drive 只阻止以后的投递，撤销不了之前某一轮已经做下的事。

## 另见

- [Drive 概念](../concepts/multi-agent/drive.md)：这套 API 背后的模型。
- [Drive 与 /goal](goal.md)：`/goal` 作为 Drive 之上的可选组合。
- [配置参考](../reference/configuration.md#drive-设置-drive-settingsyaml)：`DriveRuntimeConfig` 字段、`drive-settings.yaml`，以及 manifest 里的 `drive_registrations:` 位置。
- [生态瓶](terrariums.md)：承载 Drive 运行时的引擎。
- 内置的 Goal 组合（`kohakuterrarium.terrarium.drive.goal` + `kohakuterrarium.terrarium.drive.goal_plugin`）：一套完整的 Goal 注册项加插件，只用这一页的公开接口搭成。
