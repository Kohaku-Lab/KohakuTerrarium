---
title: 驱力与 /goal
summary: 交给生物一个驱力：一件会跨越许多轮持续进行、直到达成目标的事。/goal 命令、谁可以修改驱力、何时算完成、预算，以及停止或崩溃之后会怎样。
tags:
  - guides
  - goal
  - drive
---

# 驱力与 /goal

驱力（Drive）是生物会跨越许多轮持续进行、直到达成目标的事。在任何生物的聊天里输入：

```text
/goal set autonomy=continue_when_ready 让这个文件夹的测试全部通过
```

没有 `autonomy=continue_when_ready` 时，它做一轮就等待 `/goal resume`。

`/goal` 不需要设置：在网页、桌面应用、ktui、`kt run` 与你自己的
`Terrarium` 里都是开启的。它是建在通用 [Drive](../concepts/multi-agent/drive.md)
运行时之上的组合：`GoalPlugin`（`kohakuterrarium.builtins.plugins.goal`）加上
这个命令，`GoalDriveRegistration`（`kohakuterrarium.terrarium.drive.goal`）加上
叫 `goal` 的 Drive 种类。`/goal` 所做的一切也都能通过
[programmatic 指南](programmatic-drive.md)里的 Drive 工具和 API 做到。

## 在哪里设置

| 要做的事 | 网页、桌面应用 | ktui | 命令行、文件 |
|---|---|---|---|
| 在这个 KT 允不允许有目标的驱力 | 设置 → **行为** → **高级** → **驱力** → `goal` | | `kt config drive set registration:goal off` |
| 拿掉一只生物的 `/goal` | 会话的 **设置** → **工具与插件** → **插件** → `goal` | `/plugin` → `goal` | 生物设置的 `plugins:` |
| 开始一个驱力 | 在聊天里输入 `/goal <objective>`，或 **驱力** → **新建驱力** | `/goal <objective>`，或在工作页（`alt+3`）按 `n` | |
| 暂停、修改或结束 | **驱力** | 工作 | `kt drive` |
| 让停住的驱力继续，或算它完成 | 聊天结尾、**等你决定** 和它自己页面上的卡片 | 工作 → **需要你** | |

## 两个独立开关

有目标的驱力靠 **两个分离的开关**，两个都是开启的。关掉一个不影响另一个。

| 开关 | 它是什么 | 在哪里切换 |
|---|---|---|
| `goal` **注册项** | 确定性的 `kind="goal"` 策略：schema、感知 autonomy 的就绪、投影、终态验证器。 | [Drive 设置](../reference/configuration.md#drive-设置-drive-settingsyaml)；在 Python 里是不含它的 `Terrarium(drive_registrations=[...])`。 |
| `GoalPlugin` | 内置插件，贡献 `/goal` 命令和一段说明这种驱力的简短 prompt。 | 插件面板（`/plugin`、会话的设置），或生物 `plugins:` 里的 `enabled: false`。不在 `Terrarium` 里的单独 `Agent` 启动时没有它。 |

- **注册项被禁用** → `drive_create(kind="goal")` 和 `/goal set` 会带着
  清晰的消息 fail closed；store 里已有的任何 Drive 记录保持可检视。
- **插件被禁用** → `/goal` 从每份命令清单里消失；先前创建的 Drive
  在（仍启用的）注册项下继续运行，可通过通用 Drive 界面管理。

这个分离是刻意的：运行时可执行的策略（注册项）是一个 operator/设置的
决定，而 `/goal` 的 UX 是一个按生物的插件决定。一个是*这个节点可以
运行哪些 kind*；另一个是*这只生物是否提供斜杠命令*。

## 关掉它

对这个 KT 的一切，在设置里，或在设置所写的文件里：

```yaml
# ~/.kohakuterrarium/drive-settings.yaml
registrations:
  generic:
    enabled: true
  goal:
    enabled: false
```

对一只生物，在它的配置里：

```yaml
plugins:
  - name: goal
    enabled: false
```

在 Python 里，列出引擎可以运行的种类：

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
/goal complete [id]         # 用户权威的完成
/goal assign <id> <creature>
```

`/goal` 总是以 **已认证用户** 这个 actor 行动——绝不以插件或生物
的身份——并从受信的命令上下文解析出 `TerrariumService` 和聚焦的
生物。它从不从命令文本接受一个 actor 字符串，也不存自己的任何状态：
每次 `show` / `list` 都读取实时 Drive 状态。`/goal set` 不带显式 id 时
作用于该生物最近一个活跃的 Drive；给一个 id 来消歧。

`/goal set` 默认 `autonomy=manual`：生物现在推进一个回合，之后由
`/goal resume` 唤醒下一个回合。传 `autonomy=continue_when_ready` 得到一个
自行持续的 Drive。`/goal list` 列出聚焦生物所在图里的所有存活 Drive
并标出各自的受派者，所以派给其他生物的 Drive 也看得见。
`/goal resume` 让一个 paused / waiting / blocked 的 Drive 继续并给它一个回合；
对一个活跃的 manual Drive 它就只是唤醒。加上 id，它也能把一个已取消的 Drive
连同原有的一切重新开始。在仍有其他存活 Drive 时设置新 Drive
会把那些 Drive 报告出来；每只生物的活跃 Drive 上限由运行时强制执行，
到达上限时命令会提示你先暂停或取消一个。

暂停、卡住或取消的 Drive，不论是谁停下的，都可以由你、受派的生物、团队里在
它上面的生物，以及特权生物让它继续。Drive 那一行会写出是谁、在什么
时候做的，历史保留每一次变更，你也随时可以再暂停它。若是生物让你停下的
Drive 继续，它的聊天里会有一张卡片告诉你，系统也会请它说明原因。

命令只是 UI。它调用 Python、HTTP、web 面板和通用 Drive 工具所调用的同一批
`TerrariumService` 方法，所以一个通过 `/goal` 创建的 Drive 和用任何其他
方式创建的都完全相同。

## GoalSpec

`goal` 是一个 Drive kind，不是对 Drive 的重新定义。它的 `spec` 是：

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

只有 `objective` 是必填的；其他一切都保守地取默认（`manual` autonomy、
`self_propose` 完成、无预算）。Drive 核心从不解析目标或判断标准——那是
生物的活。生物每回合收到的投影告诉它这是一份*持续的承诺，而不是
让它发明一个新目标*，要带证据报告实质进度，并带证据*提议*完成而不是断言
它。

### autonomy 驱动续跑（并没有 GoalRunner）

- `manual` —— Drive 每次唤醒被推进一次然后等待；一个被授权的 actor 必须
  再次唤醒它（`/goal resume`、界面上的「继续」，或某个依赖变就绪）。
- `continue_when_ready` —— 每次回合落定后注册项的就绪重新武装，于是通用
  Drive 分发器发出下一个普通 Drive 事件。续跑是分发器对就绪的反应，
  **而不是** 一个特殊的 agent 循环。

Drive 变成 `waiting` 时就停下来。定期扫描只在设了 `not_before` 或 `dependency_ids` 而且条件
满足时唤醒它；没有这些条件时它会一直等。等的结果到了，受派者可以用当前的 revision 调用
`drive_transition(status="active")`，之后的投递照既有的 autonomy 与预算规则。已经用掉第一次
机会的 manual Drive，还需要 `/goal resume` 这类唤醒才会有下一次投递。

`continue_when_ready` 本身不会越过 `waiting`。
[`registrations.goal.unconditional_wake`](../reference/configuration.md#drive-设置-drive-settingsyaml)
可以让 Drive 不需要条件也自动醒来。

## 所有权

谁拥有一个 Drive（以及谁可以完全管理它）取决于创建路径。所有权不是指派：
受指派者推进工作，也能让停下的 Drive 继续；owner 控制记录。

| 创建路径 | 默认 owner | 默认受指派者 | 谁可以完全管理它 |
|---|---|---|---|
| 人类 `/goal set ...` | 已认证用户 | 聚焦的生物 | 用户 / 管理员；受指派者可报告 + 提议 |
| Web / TUI Drive 表单 | 已认证用户 | 所选生物 | 用户 / 管理员；受指派者可报告 + 提议 |
| 生物调用 `drive_create(kind="goal")` | 那只生物 | 那只生物 | 那只生物 / 管理员 |
| 特权 `group_drive` 创建 | 图或所选 actor | 所选图成员 | 特权图权限 / 管理员 |
| 应用 Python / API | 提供的 service / user actor | 显式 | owner / 能力策略 |

因为一个用户拥有的 Drive 被指派给*另一个* actor（那只生物），
`/goal set` 和 `/goal assign` 是图权限操作。本地 operator 控制台为这两个
动词提供一次显式的、经审计的 operator 提升；其他每个动词（`show` /
`list` / `pause` / `resume` / `cancel` / `complete`）都以普通用户 owner
身份运行，不需要提升。

## 完成是权威的，依策略而定

`/goal complete`（以及任何完成）走一个 **提议**，而 `goal` 注册项的
`completion_policy` 决定什么使它定案：

- **`self_propose`** —— 一个被授权的提议被直接接受。生物判断目标达成
  时可以完成它自己的 Drive。
- **`user_confirm`** —— 由你决定。生物提议完成后，Drive 就等着：不再有新的
  回合，网页上会出现这个提议，可以**接受**或**退回**。退回后 Drive 会停在
  blocked，直到有人让它继续。`/goal complete` 也能完成它。
- **`verifier`** —— 提议必须携带非空证据；一个无证据的完成被拒绝。

Terrarium 从不判断目标是否真的达成。它只应用一个被授权、满足策略的提议
所赢得的转换。

## 没有进展的 Drive 会越等越久

用 `continue_when_ready` 时，一个回合结束，下一个就开始。一个回合除了 Drive 工具
没有用任何工具，而且说的话少于 1000 个字符，就算没有进展。连续两个这样的回合之后，
Drive 会等一分钟才有下一个，然后是两分钟、四分钟，最多一小时。网页会显示何时继续。
生物有了别的回合（例如你的消息或计时器），或你更改、唤醒这个 Drive 时，它会立刻继续；
只要有一个回合做了事，等待就结束。

## 预算会暂停，绝不完成

一个 Drive 的 `budgets` 限定 `continue_when_ready` autonomy 在必须停下
报到之前跑多远。回合、工具调用与秒数只算 Drive 自己开始的回合。当一个预算耗尽时：

- 就绪停止重新武装，带一个可观察的原因，如 `turn budget exhausted (3/3)`；
- 生物被引导去 **提议一次 pause 或 block**；
- Drive **绝不** 因为某个预算跑光而被标为 `completed`。

预算耗尽是「停下来问」，不是成功。这是贯穿整个 Drive 运行时的硬规则。

它的状态仍是 `active`，但没有一页会说它进行中：画面写 **停住了**，附上什么用完了（「40 次已用了 40 次」）
与最后一轮说的最后一行。它会一直等你，重新启动之后也一样，直到你再给它一些（已经填好同样的数量）或算它完成。
被生物标成卡住、或生物说做完了的驱力，也一样等你；你自己标成卡住的不会。只是因为没有进展而越等越久的，
写 **休息中**，附上什么时候继续。

程序用 `POST /api/sessions/{session_id}/drives/{drive_id}/go-on` 再给它一些，用 `/finish` 结束它
（[所有路由](../reference/http-routes.md)）。

## 中断会暂停 Drive

停就是停。当用户中断一个由 Drive 投递启动的回合时，运行时以
`user_interrupted` 为原因确认该投递，并把 Drive 移到 `paused`，状态原因
相同。因此一个 `continue_when_ready` Drive **不会** 在下一次就绪扫描时
重新武装，而排在被中断回合后面、尚未执行的投递也以同样方式落定而不是
重试。

这个暂停持续到你回来为止。你发给该生物的下一条消息（或一次编辑、重新
生成）会恢复 Drive，并在该回合之后重新投递，所以停掉一次回复不会让 Drive
悄悄终止。想让它保持停止，请自己用 `/goal pause` 暂停：你的下一条消息
不会结束显式暂停。`/goal resume`（或通用 Drive 界面上的唤醒）同样可以恢复它。
每个界面都会在对话记录里标出由 Drive 触发的回合的开始，带上
Drive id 和投递原因，所以一个并非由用户输入开始的回合从不会悄无声息。

## 恢复是诚实的

一个 Drive 是持久的，所以一只生物可能在追求途中被打断（一次停止、
一次崩溃）。重启后，在通过 [恢复屏障](../concepts/multi-agent/drive.md)
之后，仍然活跃的 Drive 会作为一个恢复事件回来，其指导是明确的：

> 先前的一次尝试可能已经执行了副作用。在重复任何副作用之前检视当前的
> 世界。

框架从不告诉生物盲目重放，也从不软化这个警告。如果一个 Drive 步骤有
绝不能重复施加的外部效果，做它的工具应当用它自己的幂等键——投递上下文为此
暴露了 `delivery_id`。投递是
[至少一次，不是恰好一次](../concepts/multi-agent/drive.md)。

## 没有 GoalPlugin 时

因为 `/goal` 只是一个便利，一个已启用 `goal` 注册项但没启用插件的用户
仍然可以：

- 通过 Python / API / CLI / web 创建一个 `goal`（或 `generic`）Drive；
- 让生物自己调用 `drive_create(kind="goal")`；
- 让生物通过通用 `drive_*` 工具管理它自己拥有的 Drive；
- 通过通用 Drive 界面检视和管理被授权的 Drive。

`/goal` 是叠在上面的选用语法和 UX——不是能力边界。

## 延伸阅读

- [Drive 概念](../concepts/multi-agent/drive.md)：`/goal` 组合于其上的
  运行时。
- [Programmatic Drive](programmatic-drive.md)：`/goal` 在底层调用的通用
  工具和 service API。
- 内置实现：`kohakuterrarium.terrarium.drive.goal` 里的
  `GoalDriveRegistration` 与 GoalSpec 辅助函数；
  `kohakuterrarium.builtins.plugins.goal` 里的 `GoalPlugin` 与 `/goal` 命令。
- [配置参考](../reference/configuration.md)：在 `drive-settings.yaml` 里
  启用注册项。
