---
title: 驱力与 /goal
summary: 交给生物一件要做好几轮、做到达成目标为止的事。/goal 命令怎么用、谁能修改、什么时候算完成、额度，以及中途停下之后怎么办。
tags:
  - guides
  - goal
  - drive
---

# 驱力与 /goal

驱力（Drive）是生物会一轮接一轮做下去、直到达成目标的事。在任何生物的聊天里输入：

```text
/goal 让这个文件夹的测试全部通过
```

它会自己一轮接一轮做下去，直到达成目标。按**停止**会停到你下次发消息为止，`/goal pause` 会停到你让它继续为止。

`/goal` 不用先设置，在网页、桌面应用、ktui、`kt run` 和你自己的 `Terrarium` 里都能用。它是一个内置插件（`GoalPlugin`），背后用的是一般的[驱力](../concepts/multi-agent/drive.md)，种类叫 `goal`。`/goal` 能做的事，用[工具和 API](programmatic-drive.md) 也都能做。

## 在哪里设置

| 要做的事 | 网页、桌面应用 | ktui | 命令行、文件 |
|---|---|---|---|
| 在这个 KT 允不允许有目标的驱力 | 设置 → **行为** → **高级** → **驱力** → `goal` | | `kt config drive set registration:goal off` |
| 拿掉一只生物的 `/goal` | 在它的聊天输入 `/plugin disable goal` | 相同 | 生物设置的 `plugins:` |
| 开始一个驱力 | 在聊天里输入 `/goal <objective>`，或 **驱力** → **新建驱力** | `/goal <objective>`，或在工作页（`alt+3`）按 `n` | |
| 暂停、修改或结束 | **驱力** | 工作 | `kt drive` |
| 让停住的驱力继续，或算它完成 | 聊天结尾、**等你决定** 和它自己页面上的卡片 | 工作 → **需要你** | |

<a id="两个独立开关"></a>

## 两个开关

这种驱力有**两个开关**，默认都打开，关掉一个不影响另一个。

| 开关 | 管什么 | 在哪里切换 |
|---|---|---|
| `goal` **注册项** | 这个 KT 能不能运行有目标的驱力。 | [驱力设置](../reference/configuration.md#drive-设置-drive-settingsyaml)；在 Python 里是不含它的 `Terrarium(drive_registrations=[...])`。 |
| `GoalPlugin` | 这只生物有没有 `/goal` 命令。 | 在聊天输入 `/plugin disable goal`，或在生物的 `plugins:` 里写 `enabled: false`。不在 `Terrarium` 里、单独运行的 `Agent` 没有它。 |

- **关掉注册项**：不能再创建这种驱力，`drive_create(kind="goal")` 和 `/goal set` 会说明原因。已经有的还看得到。
- **关掉插件**：`/goal` 从命令行表里消失。先前创建的驱力会继续，可以在**驱力**页或用工具管理。

要整个 KT 都不运行这种驱力，关注册项；只是不想让某只生物有这个命令，关它的插件。

## 关掉它

对整个 KT，在设置里关，或写在配置文件里：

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

<a id="goal-命令集"></a>

## `/goal` 的所有命令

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

`/goal` 是用你的身份做事，不是插件或生物的身份。它自己不存任何东西，每次 `show` 和 `list` 看到的都是现在的状态。不写 id 时，指的是这只生物最近的那一个；要指定别的就写 id。`/goal set` 一定会创建新的；不写动作、直接写一句话也一样：`/goal 让测试全部通过`。

`/goal set` 默认是 `autonomy=continue_when_ready`：生物会自己一直做到达成目标。写 `autonomy=manual` 时，它现在做一轮，之后每次 `/goal resume` 再做一轮。`/goal list` 列出同一张图里所有还没结束的驱力，也写出交给了谁，所以交给其他生物的也看得到。`/goal resume` 让暂停、等待或受阻的驱力继续，并马上做一轮；加上 id，也能重新开始已取消的，原来的内容都还在。已经有其他驱力时，创建新的会顺便告诉你。每只生物能同时进行的数量有上限，到了时会请你先暂停或取消一个。

暂停、受阻或取消的驱力，不论是谁停下的，你、负责它的生物、团队里在它上面的生物，以及特权生物都能让它继续。那一列会写出是谁、什么时候做的，每次变更都留在历史里，你也随时可以再暂停。如果生物让你停下的驱力继续，聊天里会有一张卡片告诉你，KT 也会请它说明原因。

用 `/goal`、Python、HTTP、网页或工具创建的驱力都一样，没有差别。

## GoalSpec

`goal` 是驱力的一个种类。它的 `spec` 是：

```python
spec = {
    "objective": "Ship the release",              # 必填
    "success_criteria": ["CI is green"],
    "constraints": ["No new dependencies"],
    "completion_policy": "self_propose",          # 或 "user_confirm"、"verifier"
    "autonomy": "continue_when_ready",            # 或 "manual"
    "budgets": {
        "max_turns": 40,                          # 每一项是数字或 None
        "max_tool_calls": None,
        "max_walltime_s": None,
    },
}
```

只有 `objective` 必填，其他不写就用默认：`continue_when_ready`、`self_propose`、没有额度限制。创建时会把 `autonomy` 写进 `spec`，之后修改 `spec` 时没写到它，就维持原样。KT 不会去理解目标或判断标准，那是生物的事。每一轮都会提醒生物：这是同一件要持续做的事，不要自己另订目标；进度要有根据，做完时要拿出证据。

<a id="autonomy-驱动续跑并没有-goalrunner"></a>

### 谁决定要不要做下一轮

- `continue_when_ready`（默认）：一轮结束后，KT 会自己再交给它下一轮。
- `manual`：每叫一次做一轮，然后等着。要用 `/goal resume` 或界面上的**继续**再叫它，或等它依赖的事完成。

驱力变成等待（`waiting`）时就停下来。只有设置了 `not_before` 或 `dependency_ids`，而且时间到了或依赖的事完成了，KT 才会叫醒它；没有设置的话就一直等。等的东西到了时，负责的生物可以自己用 `drive_transition(status="active")` 让它继续。`manual` 的驱力如果已经做过那一轮，还要再用 `/goal resume` 叫一次。

`continue_when_ready` 不会跳过等待。要让驱力没有这些条件也自己醒来，用 [`registrations.goal.unconditional_wake`](../reference/configuration.md#drive-设置-drive-settingsyaml)。

<a id="所有权"></a>

## 驱力是谁的

看是谁创建的。拥有者可以修改和取消驱力；负责做的生物可以回报进度，也能让停下的驱力继续。

| 怎么创建 | 拥有者 | 负责的生物 | 谁能完全管理 |
|---|---|---|---|
| 你输入 `/goal set ...` | 你 | 现在聊天的生物 | 你和管理员；负责的生物可以回报，也可以提出完成 |
| 网页或 ktui 的表单 | 你 | 你选的生物 | 你和管理员；负责的生物可以回报，也可以提出完成 |
| 生物调用 `drive_create(kind="goal")` | 那只生物 | 那只生物 | 那只生物和管理员 |
| 特权生物用 `group_drive` 创建 | 图，或指定的对象 | 图里选定的生物 | 图里的特权生物和管理员 |
| 你的程序用 Python 或 API 创建 | 调用时给的身份 | 调用时指定 | 拥有者，或依权限规则 |

把你的驱力交给一只生物，等于替整张图做决定，所以 `/goal set` 和 `/goal assign` 需要操作这个 KT 的人的权限，而且会留下记录。其他命令只要驱力是你的就能用。

<a id="完成是权威的依策略而定"></a>

## 怎样才算完成

完成都要先**提出**，`/goal complete` 也一样。能不能定案，看 `completion_policy`：

- **`self_propose`**：提出就算完成。生物觉得目标达成时，可以自己结束。
- **`user_confirm`**：只有你说完成才算。生物提出完成后就停下来等你，网页上会出现这个提议，点**接受**或**退回**；也可以输入 `/goal complete`。退回后驱力会变成受阻，要有人让它继续。想自己把关就用这个。
- **`verifier`**：提出时一定要附证据，没有就不接受。

KT 不会判断目标是不是真的达成，只检查提出的人能不能提、有没有照规则。暂停中的驱力也可以直接完成，不必先继续。

## 没有进展时会越等越久

用 `continue_when_ready` 时，一轮结束，下一轮就开始。除了驱力的工具什么工具都没用，说的话又少于 1000 个字，这一轮就算没有进展。连续两轮这样之后，KT 会等一分钟才开始下一轮，再来是两分钟、四分钟，最多一小时。网页上看得到什么时候继续。

你发了消息、计时器到了，或你改了、叫醒了这个驱力，它就马上继续。只要有一轮做了事，就不用再等。

## 工作交出去了，驱力会等

生物结束这一轮时，如果它生成的生物还在工作，或它自己的后台任务还在跑，驱力就不会再给它下一轮。其中一个写消息给它、做完了或失败了，驱力才继续；最晚等到全部都停下来。在别的机器上的生物也一样，机器离线的算还在工作。在后台只等着别人连接的服务器不算。你随时可以自己让驱力继续一轮。

这段时间，每个列表都会用“正在工作”的记号写出它在等什么，而不是写进行中：“正在等：scout 和 writer”、“正在等：1 个命令”，超过三个时写“scout、writer，另外 2 个”。状态本身仍然是 `active`。

<a id="预算会暂停绝不完成"></a>

## 额度用完是暂停，不是完成

`budgets` 限制 `continue_when_ready` 在停下来问你之前能做多少。只算驱力自己开始的那几轮，以及其中的工具调用和秒数。用完时：

- 不再有下一轮，并写明原因，例如 `turn budget exhausted (3/3)`；
- KT 会请生物**提出暂停或受阻**；
- 驱力**绝不会**因为额度用完就算完成。

额度用完的意思是“停下来问你”，不是做成了。

这样停下的驱力不会写成进行中：画面写**停住了**，附上什么用完了（“40 次已用了 40 次”）与最后一轮说的最后一行。它会一直等你，重新启动之后也一样，直到你再给它一些（已经填好同样的数量）或算它完成。生物说受阻、或说做完了的驱力，也一样等你；你自己标成受阻的不会。只是因为没有进展而越等越久的，写**休息中**，附上什么时候继续。

负责的生物、或它上面的生物到了金额上限时，驱力也会停下（[`cost_budget`](../reference/builtin-plugins.md#budget)）。在那之前它不会再有下一轮，并写明“已达 $5.00 的金额上限，已用了 $5.10”。只要允许了更多，它就自己继续：用这里的按钮、聊天里的按钮，或生物的设置都可以。

程序用 `POST /api/sessions/{session_id}/drives/{drive_id}/go-on` 再给它一些，用 `/finish` 结束它（[所有路由](../reference/http-routes.md)）。

<a id="中断会暂停-drive"></a>

## 按停止会暂停驱力

生物正在做驱力的一轮时，你按了停止，驱力就会暂停，原因记为 `user_interrupted`。它**不会**过一会儿又自己开始，已经排队的下一轮也一起取消。

你停掉的不是驱力的一轮（例如它回答你消息的那一轮），或驱力正在休息时你按了停止，也一样：那只生物会自己做下去的驱力都会暂停，停止之后不会再为驱力开始新的一轮。

你下一次传消息给那只生物（或编辑、重新生成）时，驱力会在那一轮之后继续，所以停掉一次回答，不会让它从此没了下文。想让它一直停着，请用 `/goal pause`；这样暂停的，要你自己用 `/goal resume` 才会继续。每次因为驱力而开始的一轮，聊天里都会标出来，写明是哪个驱力、为什么。

<a id="恢复是诚实的"></a>

## 做到一半被打断

驱力存在会话里，做到一半可能会遇到停止或崩溃。重新启动后，KT [确认状态](../concepts/multi-agent/drive.md)之后，还在进行的驱力会继续，并告诉生物：

> 先前那一次可能已经做了一部分。再做一次之前，先看看现在是什么情况。

KT 不会叫生物直接重做一次。如果某个步骤绝对不能做两次（例如付款），那个工具要自己记得做过没有，可以用每次附上的 `delivery_id` 来分辨。同一轮[至少会送到一次，但可能不只一次](../concepts/multi-agent/drive.md)。

<a id="没有-goalplugin-时"></a>

## 关掉插件之后

没有 `/goal` 命令，但 `goal` 注册项还开着时，仍然可以：

- 用 Python、API、命令行或网页创建 `goal`（或 `generic`）驱力；
- 让生物自己调用 `drive_create(kind="goal")`；
- 让生物用 `drive_*` 工具管理自己的驱力；
- 在**驱力**页检视和管理。

`/goal` 只是比较方便的写法。

## 延伸阅读

- [驱力的概念](../concepts/multi-agent/drive.md)：驱力怎么运作。
- [从 Python 使用驱力](programmatic-drive.md)：工具和 API。
- 原始码：`kohakuterrarium.terrarium.drive.goal` 里的 `GoalDriveRegistration`，和 `kohakuterrarium.terrarium.drive.goal_plugin` 里的 `GoalPlugin`。
- [配置文件参考](../reference/configuration.md)：在 `drive-settings.yaml` 里打开或关掉注册项。
