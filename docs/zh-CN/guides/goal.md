---
title: 目标和自己往下干的活
summary: "给生物定一个目标，它就一轮接一轮地做到达成为止：/goal、额度、谁说了算做完、停下和继续。还有 /persistent、定时，以及什么时候用哪个。"
tags:
  - guides
  - goal
  - drive
---

# 目标和自己往下干的活

在任意一只生物的聊天里输入下面这行，它就自己一轮接一轮地做，直到它认为目标达成：

```text
/goal make every test in this folder pass
```

这期间你可以走开。它会等交了活的帮手，到了你设的额度就停，停下时说明原因。

## 什么时候用哪个

| 你想要 | 用什么 | 谁决定它什么时候接着做 |
|---|---|---|
| 一件有终点的活：“直到所有测试通过” | [`/goal`](#goal) | 每一轮结束就接着做，直到目标达成 |
| 没有明确终点、中间要等很久的活：“盯着这次训练” | [`/persistent`](#persistent) | 生物自己定下次什么时候醒 |
| 固定时间或有事发生时做同一件事：“每个工作日九点” | [叫醒生物的定时](creatures.md#定时提醒) | 时钟，或你的手机 |
| 有个东西照看你所有的对话和项目 | [Gems](gems.md) | 它每天自己醒来 |

## 在哪里设置

| 要做的事 | 网页、桌面应用 | ktui | 命令行、文件 |
|---|---|---|---|
| 让这个 KT 允许或不允许带目标的 Drive | 设置 → **行为** → **高级** → **Drive** → `goal` | | `kt config drive set registration:goal off` |
| 去掉某只生物的 `/goal` | 在它的聊天里输入 `/plugin disable goal` | 同左 | 它配置里的 `plugins:` |
| 开始一个 Drive | 在聊天里输入 `/goal <objective>`，或 **Drive** → **新建 Drive** | `/goal <objective>`，或在工作页（`alt+3`）按 `n` | |
| 暂停、修改或结束 | **Drive** | 工作 | `kt drive` |
| 让停下的 Drive 继续，或认定它做完了 | 聊天末尾它的卡片、**等你决定**里，以及它自己的页面上 | 工作 → **需要你** | |

## `/goal`

`/goal` 后面跟一句话就开始了，网页、桌面应用、ktui、`kt run` 和你自己写的 `Terrarium` 里都行，不用做任何设置。它建出来的东西叫 **Drive**：这件活的记录，带着目标、状态和历史，在对话的 **Drive** 面板里或 ktui 的工作页上查看和修改。

在这一行里，或者在 **新建 Drive** 表单里，还能多说几样：

- **凭什么算达成**，以及什么事绝不能发生：在表单里填，或在那句话前面写 `criteria=a;b`（分号隔开的单个词）。
- **额度**：轮数、工具调用次数和时间，在表单里填。钱另有 [`cost_budget`](../reference/builtin-plugins.md#budget)，它把整个团队算在内。
- **谁说了算做完**：生物自己（通常如此）、你，或一个要看证据的检查；见[下面](#谁说了算做完)。

**停止**让它停到你下次发消息；`/goal pause` 让它停到你让它继续。

## `/persistent`

`/persistent on` 给某一只生物打开一种模式：它一直盯着手上的任务，直到自己说做完了，并且自己定下次什么时候醒，比如“40 分钟后看一下 loss”。每次醒来，它会看到现在几点、这件任务做了多久、还有什么在运行，所以卡住的东西它能发现。时间和轮数都没有上限。

<img class="when-light" src="../pictures/goal-persistent-light.webp#gh-light-mode-only" alt="一只负责盯网站的生物看了一眼，然后自己定下下次查看的时间" width="412">
<img class="when-dark" src="../pictures/goal-persistent-dark.webp#gh-dark-mode-only" alt="一只负责盯网站的生物看了一眼，然后自己定下下次查看的时间" width="412">

- 有后台工作在跑而它没定唤醒时间时，每 30 分钟叫醒它一次。
- 一轮结束后没有任何可等的东西时，问它一次任务是不是做完了。
- 按停止，它停到你下次发消息。
- `/persistent` 查看安排了什么，`/persistent off` 结束这个模式。

细节见[插件参考](../reference/builtin-plugins.md#persistent)。

## 一直没做出东西时

用 `continue_when_ready` 时，上一轮结束下一轮就开始。一轮里除了 Drive 工具没用过任何工具，说的话又不到 1000 个字符，就算这一轮什么都没做成。连续两轮这样之后，Drive 先等一分钟再开下一轮，然后是两分钟、四分钟，依此类推，最多一小时。网页上能看到它什么时候继续。生物因为别的事开了一轮（比如你的消息或一个定时器），或者你改了、叫醒了这个 Drive，它立刻继续；只要下一轮做了点事，这段停顿就结束了。

## 等别人的时候

生物结束一轮时，如果它创建的帮手或它自己的后台任务还在干活，Drive 就不再给它下一轮。其中任意一个给它发消息、结束或失败时，Drive 继续；最迟到它们全都不干活为止。在别的机器上的生物也一样；机器离线的那只算作还在干活。只是在后台跑着、等别人连接的服务器，不会去等它。你随时可以自己给 Drive 一轮。

这期间，所有列表都不写“进行中”，而是用表示“有东西在干活”的记号，写出它在等什么：“正在等：scout、writer”“正在等：1 个命令”，超过三个时是“正在等：scout、writer、另外 2 个”。状态本身仍然是 `active`。

## 额度

额度算的是 Drive 自己发起的那些轮次里的轮数、工具调用次数和秒数。哪一项用完了，Drive 就停下来问你；有人把它标为完成，它才算做完。各个页面上它都显示**停住了**，写明什么用完了（“已用 40 / 40 次”），还有它上一轮说的最后一行。它会一直等你，重启之后也一样，直到你再给它一些额度（默认填好同样的数量），或认定它做完了。被生物标为卡住、或生物报告做完了的 Drive，同样这样等你；你自己标成卡住的不会。只是因为没做出东西而在延长等待的，显示**休息中**，并写明几点继续。

生物自己或它上级生物的花费上限也会让 Drive 停下（[`cost_budget`](../reference/builtin-plugins.md#budget)）。上限还顶着的时候，它得不到新的轮次，并写明原因（“已达 $5.00 的花费上限，已用了 $5.10”）。一旦放宽了上限，它就自己继续：点那里的按钮、点聊天里的按钮，或改生物的设置都行。

程序可以用 `POST /api/sessions/{session_id}/drives/{drive_id}/go-on` 给它追加额度，用 `/finish` 结束它（[全部路由](../reference/http-routes.md)）。

## 停止、暂停和继续

**停止**会暂停那只生物上所有会自己往下做的 Drive（状态 `paused`，原因 `user_interrupted`），不管你停掉的那一轮是 Drive 发起的、是在回答你，还是 Drive 正在休息。

这种暂停持续到你回来为止。你给这只生物发下一条消息（或编辑、重新生成）时，Drive 恢复，在那一轮之后重新投递，所以停掉一条回复不会让 Drive 悄无声息地结束。想让它一直停着，就自己用 `/goal pause` 暂停：明确的暂停不会被你的下一条消息解除。Drive 发起的每一轮，在聊天记录里都标出开头。

暂停、卡住或取消的 Drive，你、负责它的生物、团队里在它上级的生物、特权生物都能让它重新跑起来，不管当初是谁停的。Drive 那一行会写明是谁、什么时候做的，每次变更都留在历史里，你随时可以再暂停。生物撤销了你的停止时，它的聊天里会出现一张卡片告诉你，KT 还会要求它说明原因。

KT 重启后，进行中的 Drive 接着做。生物会被告知上一次尝试可能已经做了一些事，重复某一步之前要先看清现状。对外部有影响的工具（比如付款）应该把这一轮的 `delivery_id` 当作自己的幂等键，防止做两次：投递是[至少一次](../concepts/multi-agent/drive.md#投递至少一次逻辑去重)。

## 谁说了算做完

这一行里的 `policy=`，或 Drive 的 `completion_policy`，决定由谁来把它定为完成：

- **`self_propose`**（默认）：生物认为目标达成时，自己结束自己的 Drive。
- **`user_confirm`**：你说了算。生物提出完成后，Drive 停下来等：不再给它新的轮次，网页上显示这个提议，带**接受**和**退回**两个按钮。退回后 Drive 变成卡住，直到有人让它继续。`/goal complete` 同样能让它完成。
- **`verifier`**：生物提出时必须附上证据；没有证据会被退回。

进行中或暂停中的 Drive 都可以完成；暂停的 Drive 完成后也不会得到新的轮次。不带 id 时，`/goal complete` 选当前聚焦生物上最新的那个进行中或暂停中的 Drive。

## 全部命令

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

`/goal` 以你的名义操作。不带 id 的命令，作用于这只生物最近一个适用该命令的 Drive；要选别的就给 id。`/goal set` 一定新建一个 Drive，直接写一句话、不带动作也一样：`/goal make every test pass`。

`/goal set` 默认 `autonomy=continue_when_ready`：生物自己一直做，直到它认为目标达成。`autonomy=manual` 时，它现在做一轮，之后用 `/goal resume` 叫它做下一轮。`/goal list` 列出当前聚焦生物所在团队里所有还活着的带目标 Drive，连负责人一起列，所以交给别的生物的 Drive 也看得到。`/goal resume` 让暂停、等待或卡住的 Drive 重新跑起来，并给它一轮；对本来就在进行中的 manual Drive，就是单纯叫醒一次。带 id 时，已取消的 Drive 也能重新启动，原有内容都还在。已经有别的 Drive 活着时又新建一个，命令会把那些也报给你；每只生物同时进行的 Drive 数量由运行时限制，到上限时，命令会让你先暂停或取消一个。

在网页上、Python 里、通过 HTTP，或由生物用 `drive_create(kind="goal")` 建的 Drive，和用 `/goal` 建的是同一种东西。

## 目标的 spec

`goal` 是 [Drive](../concepts/multi-agent/drive.md) 的一种。在 Python 里和 HTTP 上，它的 `spec` 长这样：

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

只有 `objective` 必填；其余的默认值是 `continue_when_ready`、`self_propose`，不设额度。创建 Drive 时 `autonomy` 会写进 spec，之后改 spec 时没写它，就保持原值。每一轮生物都会读到目标、自己还在做它，以及有进展时要带着证据汇报。

### 自主程度

- `continue_when_ready`（默认）：每一轮结束后开下一轮。
- `manual`：每唤醒一次做一轮，然后等下一次（`/goal resume`、页面上的**继续**，或它依赖的事项就绪）。

明确转成 `waiting` 状态，Drive 就停下不做了。默认情况下，只有配置了 `not_before` 或 `dependency_ids` 且条件满足时，定时扫描才会唤醒它。没配这些条件，它就一直等着。等的结果到了之后，负责的生物可以带上当前 revision 调用 `drive_transition(status="active")`。这只是让它重新有资格运行；投递仍然按原有的 autonomy 和额度规则来。manual Drive 如果已经用掉了最初那次机会，还是要靠 `/goal resume` 之类的唤醒才会再投递。

单靠 `continue_when_ready` 不会越过 `waiting`。要让 Drive 在没有这类条件时也能自己醒来，用 [`registrations.goal.unconditional_wake`](../reference/configuration.md#drive-设置-drive-settingsyaml)。

## 它归谁

谁拥有一个 Drive（以及谁能完全管理它），取决于它是怎么创建的。拥有不等于负责：负责的生物去做这件事，并且可以让停下的 Drive 重新跑起来；拥有者掌控这条记录。

| 创建方式 | 默认拥有者 | 默认负责人 | 谁能完全管理 |
|---|---|---|---|
| 人输入 `/goal set ...` | 已认证用户 | 当前聚焦的生物 | 用户 / 管理员；负责人可以汇报和提出完成 |
| 网页 / TUI 的 Drive 表单 | 已认证用户 | 选中的生物 | 用户 / 管理员；负责人可以汇报和提出完成 |
| 生物调用 `drive_create(kind="goal")` | 那只生物 | 那只生物 | 那只生物 / 管理员 |
| 特权生物用 `group_drive` 创建 | 团队，或指定的对象 | 选中的团队成员 | 团队里的特权方 / 管理员 |
| 应用里的 Python / API | 传入的服务 / 用户身份 | 显式指定 | 拥有者 / 能力策略 |

## 关掉它

有两个分开的开关，两个默认都是开的：

| 开关 | 管什么 | 在哪里切换 |
|---|---|---|
| `goal` 这个种类 | 这个 KT 到底运不运行带目标的 Drive | 设置 → **行为**、`kt config drive`，或 [`drive-settings.yaml`](../reference/configuration.md#drive-设置-drive-settingsyaml)；Python 里是 `Terrarium(drive_registrations=[...])` |
| `goal` 插件 | 某只生物有没有 `/goal` 命令 | 在它的聊天里输入 `/plugin disable goal`，或在它配置的 `plugins:` 下写 `enabled: false`。不在 `Terrarium` 里的 `Agent` 启动时不带它。 |

关掉种类后，`/goal` 和 `drive_create(kind="goal")` 会直接告诉你，已有的 Drive 仍然看得到。关掉插件后，Drive 照常运行，通过面板、`kt drive` 和 `drive_*` 工具操作。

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

## 延伸阅读

- [把 Drive 还给它的生物](drive-identity-recovery.md)：Drive 保留什么，以及对已有孤立 Drive 的保守修复。
- [Drive 的概念](../concepts/multi-agent/drive.md)：每一种 Drive 是什么。
- [从 Python 使用 Drive](programmatic-drive.md)：在 Python 里用 Drive，以及生物为此有哪些工具。
- 代码里：`kohakuterrarium.terrarium.drive.goal` 里的 `GoalDriveRegistration`，`kohakuterrarium.terrarium.drive.goal_plugin` 里的 `GoalPlugin`。
- [配置文件参考](../reference/configuration.md#drive-设置-drive-settingsyaml)：在 `drive-settings.yaml` 里启用注册项。
