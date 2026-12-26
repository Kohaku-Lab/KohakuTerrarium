---
title: Drive 与 /goal
summary: 给生物一个 Drive，也就是一件要跨很多轮、做到目标达成为止的事。讲 /goal 命令、谁能改 Drive、什么时候算完成、额度，以及停下或崩溃之后会怎样。
tags:
  - guides
  - goal
  - drive
---

# Drive 与 /goal

Drive 是让生物跨很多轮一直做下去、直到目标达成的一件事。在任意一只生物的聊天里输入：

```text
/goal make every test in this folder pass
```

它就会自己一轮接一轮地做，直到它认为目标达成（[由谁决定](#什么时候算完成由策略说了算)）。按**停止**，它停到你下次发消息为止；用 `/goal pause`，它停到你让它继续为止。

`/goal` 不用做任何设置：网页、桌面应用、ktui、`kt run` 和你自己写的 `Terrarium` 里都能直接用。它是搭在通用的 [Drive](../concepts/multi-agent/drive.md) 运行时上面的一层：`GoalPlugin`（`kohakuterrarium.terrarium.drive.goal_plugin`）负责添加命令，`GoalDriveRegistration`（`kohakuterrarium.terrarium.drive.goal`）负责添加名叫 `goal` 的这种 Drive。`/goal` 能做的事，用 Drive 工具和[编程接口](programmatic-drive.md)也都能做。

## 在哪里设置

| 要做的事 | 网页、桌面应用 | ktui | 命令行、文件 |
|---|---|---|---|
| 让这个 KT 允许或不允许带目标的 Drive | 设置 → **行为** → **高级** → **Drive** → `goal`（页面上显示为“目标”） | | `kt config drive set registration:goal off` |
| 去掉某只生物的 `/goal` | 在它的聊天里输入 `/plugin disable goal` | 同左 | 它配置里的 `plugins:` |
| 开始一个 Drive | 在聊天里输入 `/goal <objective>`，或 **Drive** → **新建 Drive** | `/goal <objective>`，或在工作页（`alt+3`）按 `n` | |
| 暂停、修改或结束 | **Drive** | 工作 | `kt drive` |
| 让停下的 Drive 继续，或认定它做完了 | 聊天末尾它的卡片、**等你决定**里，以及它自己的页面上 | 工作 → **需要你** | |

<a id="两个独立开关"></a>

## 两个独立开关

带目标的 Drive 靠**两个独立开关**，两个都要开着。关掉其中一个，另一个不受影响。

| 开关 | 它是什么 | 在哪里切换 |
|---|---|---|
| `goal` **注册项** | 确定性的 `kind="goal"` 策略：schema、考虑自主性的就绪判断、投影、终态校验器。 | [Drive 设置](../reference/configuration.md#drive-设置-drive-settingsyaml)；Python 里就是不含它的 `Terrarium(drive_registrations=[...])`。 |
| `GoalPlugin` | 提供 `/goal` 命令的内置插件。 | 聊天里输入 `/plugin disable goal`，或在生物的 `plugins:` 里写 `enabled: false`。不在 `Terrarium` 里、单独运行的 `Agent` 默认不带它。 |

- **关掉注册项** → `drive_create(kind="goal")` 和 `/goal set` 直接失败，并给出清楚的提示；存储里已有的 Drive 记录仍然看得到。
- **关掉插件** → 所有命令列表里都没有 `/goal` 了；之前建的 Drive 在（仍然启用的）注册项下照常运行，用通用的 Drive 界面管理。

分成两个开关是有意的：运行时能执行什么策略（注册项），由运维者在设置里决定；要不要 `/goal` 这个操作方式（插件），按每只生物决定。一个管*这个节点能跑哪些种类*，另一个管*这只生物有没有这个斜杠命令*。

## 关掉它

对整个 KT 关闭，在设置里改，或改设置写入的那个文件：

```yaml
# ~/.kohakuterrarium/drive-settings.yaml
registrations:
  generic:
    enabled: true
  goal:
    enabled: false
```

只对一只生物关闭，改它的配置：

```yaml
plugins:
  - name: goal
    enabled: false
```

在 Python 里，指定引擎能运行哪些种类：

```python
from kohakuterrarium import Terrarium
from kohakuterrarium.terrarium.drive.registration.registration import GenericDriveRegistration

async with Terrarium(drive_registrations=[GenericDriveRegistration()]) as engine:
    creature = await engine.add_creature("@kt-biome/creatures/general")
```

<a id="goal-命令集"></a>

## `/goal` 的全部命令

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

`/goal` 永远以**已认证用户**的身份操作，绝不用插件或生物的身份。`TerrariumService` 和当前聚焦的生物，它从受信任的命令上下文里取。命令文字里写什么身份它都不认。它自己也不存任何状态：每次 `show` / `list` 读的都是 Drive 的实时状态。不带 id 的命令，作用于这只生物最近一个适用该命令的 Drive；要选别的就给 id。`/goal set` 一定新建一个 Drive，直接写一句话、不带动作也一样：`/goal make every test pass`。

`/goal set` 默认 `autonomy=continue_when_ready`：生物自己一直做，直到它认为目标达成。`autonomy=manual` 时，它现在做一轮，之后用 `/goal resume` 叫它做下一轮。`/goal list` 列出当前聚焦生物所在团队里所有还活着的带目标 Drive，连负责人一起列，所以交给别的生物的 Drive 也看得到。`/goal resume` 让暂停、等待或受阻的 Drive 重新跑起来，并给它一轮；对本来就在进行中的 manual Drive，就是单纯叫醒一次。带 id 时，已取消的 Drive 也能重新启动，原有内容都还在。已经有别的 Drive 活着时又新建一个，命令会把那些也报给你；每只生物同时进行的 Drive 数量由运行时限制，到上限时，命令会让你先暂停或取消一个。

这个命令只是个界面。它调用的 `TerrariumService` 方法，和 Python、HTTP、网页面板、通用 Drive 工具调用的是同一套，所以用 `/goal` 建的 Drive，跟用别的方式建的没有任何区别。

## GoalSpec

`goal` 是 Drive 的一种，并没有重新定义 Drive。它的 `spec` 长这样：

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

只有 `objective` 必填；其余的默认值是 `continue_when_ready`、`self_propose`，不设额度。创建 Drive 时 `autonomy` 会写进 spec，之后改 spec 时没写它，就保持原值。Drive 核心从不解析目标，也不评判标准，那是生物的事。生物每轮收到的投影会告诉它：这是一个*持续的承诺，不是让你另想一个新目标*；有实质进展时要带证据汇报；做完时要带着证据*提出*完成，而不是直接宣称完成。

<a id="autonomy-驱动续跑并没有-goalrunner"></a>

### 续跑由 autonomy 决定（没有 GoalRunner）

- `continue_when_ready`（默认）：每一轮结束后，注册项的就绪条件重新生效，通用的 Drive 调度器随即发出下一个普通的 Drive 事件。续跑就是调度器对就绪状态的反应，**没有**什么特殊的 Agent 循环。
- `manual`：每唤醒一次做一轮，然后等着；要有权限的一方再唤醒它（`/goal resume`、应用里的**继续**，或它依赖的事项就绪）。

明确转成 `waiting` 状态，Drive 就停下不做了。默认情况下，只有配置了 `not_before` 或 `dependency_ids` 且条件满足时，定时扫描才会唤醒它。没配这些条件，它就一直等着。等的结果到了之后，负责的生物可以带上当前 revision 调用 `drive_transition(status="active")`。这只是让它重新有资格运行；投递仍然按原有的 autonomy 和额度规则来。manual Drive 如果已经用掉了最初那次机会，还是要靠 `/goal resume` 之类的唤醒才会再投递。

单靠 `continue_when_ready` 不会越过 `waiting`。要让 Drive 在没有这类条件时也能自己醒来，用 [`registrations.goal.unconditional_wake`](../reference/configuration.md#drive-设置-drive-settingsyaml)。

暂停、受阻或取消的 Drive，你、负责它的生物、团队里在它上级的生物、特权生物都能让它重新跑起来，不管当初是谁停的。Drive 那一行会写明是谁、什么时候做的，每次变更都留在历史里，你随时可以再暂停。生物撤销了你的停止时，它的聊天里会出现一张卡片告诉你，KT 还会要求它说明原因。

<a id="所有权"></a>

## Drive 归谁

谁拥有一个 Drive（以及谁能完全管理它），取决于它是怎么创建的。拥有不等于负责：负责的生物去做这件事，并且可以让停下的 Drive 重新跑起来；拥有者掌控这条记录。

| 创建方式 | 默认拥有者 | 默认负责人 | 谁能完全管理 |
|---|---|---|---|
| 人输入 `/goal set ...` | 已认证用户 | 当前聚焦的生物 | 用户 / 管理员；负责人可以汇报和提出完成 |
| 网页 / TUI 的 Drive 表单 | 已认证用户 | 选中的生物 | 用户 / 管理员；负责人可以汇报和提出完成 |
| 生物调用 `drive_create(kind="goal")` | 那只生物 | 那只生物 | 那只生物 / 管理员 |
| 特权生物用 `group_drive` 创建 | 团队，或指定的对象 | 选中的团队成员 | 团队里的特权方 / 管理员 |
| 应用里的 Python / API | 传入的服务 / 用户身份 | 显式指定 | 拥有者 / 能力策略 |

用户拥有的 Drive 是指派给*另一方*（生物）的，所以 `/goal set` 和 `/goal assign` 属于团队级权限的操作。本地操作员控制台会为这两个动作提供一次明确的、有审计记录的权限提升；其他动作（`show` / `list` / `pause` / `resume` / `cancel` / `complete`）就以普通的用户拥有者身份执行，不需要提权。

<a id="完成是权威的依策略而定"></a>

## 什么时候算完成，由策略说了算

`/goal complete`（以及任何完成动作）都要先**提出**，再由 `goal` 注册项的 `completion_policy` 决定凭什么定案：

- **`self_propose`**：有权限的一方提出就直接接受。生物认为目标达成时，可以自己结束 Drive。
- **`user_confirm`**：你说了算。生物提出完成后，Drive 就停下来等：不再给它新的轮次，网页上显示这个提议，带**接受**和**退回**两个按钮。退回后 Drive 变成受阻，直到有人让它继续。`/goal complete` 同样能让它完成。
- **`verifier`**：提出时必须附上非空的证据；没有证据的完成会被拒绝。

生态瓶从不判断目标是不是真的达成了。它只执行这样的状态变更：提出的一方有权限，而且满足策略。

进行中或暂停中的 Drive 都可以走同一条提议路径完成。完成一个暂停的 Drive 不会让它复活，也不会给它排新的轮次；完成策略和权限检查照样生效。不带 ID 时，`/goal complete` 选当前聚焦生物上最新的那个进行中或暂停中的 Drive。

## 一直做不出东西的 Drive 会越等越久

用 `continue_when_ready` 时，上一轮结束下一轮就开始。一轮里除了 Drive 工具没用过任何工具，说的话又不到 1000 个字符，就算这一轮什么都没做成。连续两轮这样之后，Drive 先等一分钟再开下一轮，然后是两分钟、四分钟，依此类推，最多一小时。网页上能看到它什么时候继续。生物因为别的事开了一轮（比如你的消息或一个定时器），或者你改了、叫醒了这个 Drive，它立刻继续；只要下一轮做了点事，这段停顿就结束了。

## Drive 会等生物交出去的活

生物结束一轮时，如果它创建的帮手或它自己的后台任务还在干活，Drive 就不再给它下一轮。其中任意一个给它发消息、结束或失败时，Drive 继续；最迟到它们全都不干活为止。在别的机器上的生物也一样；机器离线的那只算作还在干活。只是在后台跑着、等别人连接的服务器，不会去等它。你随时可以自己给 Drive 一轮。

这期间，所有列表都不写“进行中”，而是用表示“有东西在干活”的记号，写出它在等什么：“正在等：scout 和 writer”、“正在等：1 个命令”，超过三个时是“正在等：scout、writer 和 另外 2 个”。状态本身仍然是 `active`。

<a id="预算会暂停绝不完成"></a>

## 额度用完是暂停，绝不算完成

Drive 的 `budgets` 限定 `continue_when_ready` 能自己跑多远，超过就得停下来问一声。轮数、工具调用次数和秒数，只算 Drive 自己发起的那些轮次。额度用完时：

- 就绪条件不再重新生效，并给出看得见的原因，例如 `turn budget exhausted (3/3)`；
- 引导生物**提出暂停或受阻**；
- Drive **绝不会**因为额度用完就被标成 `completed`。

额度用完的意思是“停下来问人”，不是成功了。这是整个 Drive 运行时的硬规则。

状态仍然是 `active`，但没有哪个页面会说这样的 Drive 在进行中：它显示**停住了**，并写明什么用完了（“已用 40 / 40 次”），还有它上一轮说的最后一行。它会一直等你，重启之后也一样，直到你再给它一些额度（默认填好同样的数量），或认定它做完了。被生物标为受阻、或生物报告做完了的 Drive，同样这样等你；你自己标成受阻的不会。只是因为没做出东西而在延长等待的，显示**休息中**，并写明几点继续。

生物自己或它上级生物的花费上限也会让 Drive 停下（[`cost_budget`](../reference/builtin-plugins.md#budget)）。上限还顶着的时候，它得不到新的轮次，并写明原因（“已达 $5.00 的金额上限，已用了 $5.10”）。一旦放宽了额度，它就自己继续：点那里的按钮、点聊天里的按钮，或改生物的设置都行。

程序可以用 `POST /api/sessions/{session_id}/drives/{drive_id}/go-on` 给它追加额度，用 `/finish` 结束它（[全部路由](../reference/http-routes.md)）。

<a id="中断会暂停-drive"></a>

## 打断它会暂停 Drive

停就是停。用户打断了某次 Drive 投递开启的一轮，运行时以 `user_interrupted` 为原因确认这次投递，并把 Drive 转为 `paused`，状态原因相同。所以 `continue_when_ready` 的 Drive 在下一次就绪扫描时**不会**重新启动；排在被打断那一轮后面的投递也照此了结，不会重试。你停掉的那一轮不是 Drive 发起的（比如回复你消息的那一轮），或者 Drive 正在休息时你按了停止，这只生物上所有会自己往下做的 Drive 也同样暂停：停止之后，生物不会为 Drive 开任何新轮次。

这种暂停持续到你回来为止。你给这只生物发下一条消息（或编辑、重新生成）时，Drive 恢复，在那一轮之后重新投递，所以停掉一条回复不会让 Drive 悄无声息地结束。想让它一直停着，就自己用 `/goal pause` 暂停：明确的暂停不会被你的下一条消息解除。`/goal resume`（或通过通用 Drive 界面唤醒）也能让它恢复。由 Drive 触发的轮次，每个界面都会在聊天记录里标出开头，写上 Drive id 和投递原因，所以不是用户输入引起的轮次绝不会无声无息。

<a id="恢复是诚实的"></a>

## 恢复时实话实说

Drive 是持久化的，所以生物可能做到一半被打断（停止、崩溃）。重启后，过了[恢复屏障](../concepts/multi-agent/drive.md#恢复屏障)，仍在进行中的 Drive 会以一个恢复事件回来，附带的提示说得很明确：

> 上一次尝试可能已经产生了副作用。重复操作之前，先查清当前状态，和已经做过的对上。支持幂等键的地方，用投递 ID 做键。

框架从不让生物盲目重做，也从不淡化这条警告。如果 Drive 的某一步有不能重复生效的外部影响，执行它的工具应该用自己的幂等键；投递上下文提供了 `delivery_id` 供此使用。投递是[至少一次，而不是恰好一次](../concepts/multi-agent/drive.md#投递至少一次逻辑去重)。

<a id="没有-goalplugin-时"></a>

## 没有 GoalPlugin 时

`/goal` 只是图方便，所以只启用了 `goal` 注册项、没启用插件的用户仍然可以：

- 用 Python / API / CLI / 网页创建 `goal`（或 `generic`）Drive；
- 让生物自己调用 `drive_create(kind="goal")`；
- 让生物用通用的 `drive_*` 工具管理它自己拥有的 Drive；
- 用通用的 Drive 界面查看和管理有权限的 Drive。

`/goal` 是叠在上面的可选语法和交互方式，不是能力的边界。

## 延伸阅读

- [把 Drive 还给它的生物](drive-identity-recovery.md)：停止对话时的保证，以及对已有孤立 Drive 的保守修复。
- [Drive 的概念](../concepts/multi-agent/drive.md)：`/goal` 所基于的运行时。
- [从 Python 使用 Drive](programmatic-drive.md)：`/goal` 底层调用的通用工具和服务 API。
- 内置实现：`kohakuterrarium.terrarium.drive.goal` 里的 `GoalDriveRegistration` 和 GoalSpec 辅助函数；`kohakuterrarium.terrarium.drive.goal_plugin` 里的 `GoalPlugin` 和 `/goal` 命令。
- [配置文件参考](../reference/configuration.md#drive-设置-drive-settingsyaml)：在 `drive-settings.yaml` 里启用注册项。
