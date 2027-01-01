---
title: 特权生物
summary: 能改整个团队的生物；其他生物只能改自己下面那支队伍。
tags:
  - concepts
  - multi-agent
  - privileged
  - root
---

<a id="特权节点"></a>

# 特权生物

## 它是什么

[团队](../glossary.md#graph--团队)里的每只生物都有[团队工具](../glossary.md#group-tools--团队工具)，并带着团队里自己下面的那一支：它创建的帮手，和帮手再创建的。**特权生物**（privileged node）带的是整个团队。团队里任何生物和频道它都能改，不管是谁建的，唯一的例外是另一只特权生物：只有用户能移除、停止、暂停或强制结束特权生物。

结构上它就是一只普通生物：同样的配置、模块和生命周期。差别只是一个运行时标记 `creature.is_privileged`。

- **用户**加进来的生物有特权：从网页、命令行、API，或在程序里调 `Terrarium.add_creature(...)`。
- **别的生物**创建的帮手没有特权，并且有[帮手数量上限](#团队可以长多大)。
- **配方**自己写明：`root:` 节点和标了 `privileged: true` 的成员有特权，其余成员都是带默认上限的普通生物。

<a id="为什么它存在"></a>

<a id="为什么要有它"></a>

## 为什么需要它

两个需求指向同一个答案：

1. **团队能改自己。** 多 Agent 的活经常干到一半才知道需要什么样的团队。每只生物塑造自己那一块；这个标记指明哪些生物可以重塑整个团队。
2. **面向用户的入口。** 人和团队打交道时，需要一个固定的对话对象。那只生物通常也想要同样的权限（看得到发生了什么、能创建帮手、能改频道），所以面向用户的生物顺理成章也有特权。

配方里的 `root:` 关键字把第二种情况写成一行：声明一只特权生物，并套上标准的“面向用户的 root”接法（一条大家都往里汇报的 `report_to_root` 频道，root 收听团队里其他所有频道）。底层机制就是特权标记加这套接法；“root”只是约定。

## 谁可以做什么

“自己的团队”指这只生物自己和它下面的全部生物。

| 工具 | 普通生物 | 特权生物 |
|---|---|---|
| `group_status` | 看得到整个团队；只能读自己所在频道的消息 | 同左，且能读全部消息 |
| `group_add_node` | 名额没满时 | 随时 |
| `group_remove_node`、`group_control_node` | 自己下面的生物 | 所有没有特权的生物 |
| `group_channel` | 见下文 | 所有频道 |
| `send_channel` | 只能在自己可以发言的频道上 | 所有频道，不用事先连好 |
| `group_wire` | 从自己的团队，到自己的团队、创建自己的生物或特权生物 | 任意 |
| `group_send` | 发给创建自己的生物、自己的团队或特权生物 | 任意 |

谁都不能对自己用这些工具；会把团队切成两半的改动，只有特权生物或用户能做。

**频道。** 频道没关闭就是开放的。开放的频道，任何生物都能带着自己的团队加入；关闭的频道，只有创建者那一方和特权生物能往里加成员。自己团队建的频道，或只有自己团队在用的频道，生物可以改、关、删。自己团队建的频道里有外人时，它可以把外人移出，或者直接删掉频道，对方会收到通知。它永远不能把外人拉进频道。配方里每只生物自带的收件频道归那只生物，是关闭的。

特权生物能在团队的每条频道上发言，包括关闭的，和只有另一台机器上的生物在用的。谁听得见谁由频道的收听关系决定，特权改变不了：它只听得到自己收听的频道。

**干完活以后。** 生物知道是谁创建了自己，用 `group_send` 把结果交给对方。创建者不用追问，也不用在一次调用里干等：结束自己这一轮，对方的回复会开启下一轮。下面这些情况创建者也会被告知：

- 帮手的第一件任务结束了却没给回复，这时附上它自己聊天里最后一段文字。通知要等到它下面没有生物还在干活、也没有谁可能再通过频道写给它。在频道上提了问题的帮手，会等那些还在干活的、在等用户的、或被重启打断的生物，KT 重启后也继续等；对方机器离线时最多等一分钟；
- 它某一轮失败或撞到上限。在某一轮重新正常结束之前只说一次；
- KT 在第一件任务做到一半时退出，这只生物正等用户让它继续。这不会让创建者开启一轮：创建者在自己的下一轮里读到。这只生物显示为中断，带“继续”按钮，它仍然欠着一个回复。

用户要求跑的那一轮、或用户叫停的那一轮，不会通知。如果已经有输出转发把这一轮送给创建者，就不再发这条通知；这一轮里生物在创建者听得到的频道上说了话，也一样。建频道的生物自己就在频道上。

**移除。** 被移除生物的帮手和频道交给创建它的生物。`subtree: true` 把它下面的全部一起移除。上面没有创建者时，它们不属于任何生物：由特权生物和用户管理。

## 团队可以长多大

上限是一只生物下面同时活着的生物数量。下面的全都算：它的帮手，以及帮手再创建的。所以帮手的团队总是创建者团队的一部分，移除其中任何一只都能腾出名额。

- 特权生物没有上限。
- 它创建的帮手是第一代，下面最多 **16** 只。之后每代减半：8、4、2、1。第六代是 0，没有 `group_add_node`。

`first`（16）和 `ratio`（0.5）由你决定：整个 KT 的在设置里改，某一支队伍的在最上面那只生物的配置里写（[`spawn:`](../../reference/configuration.md#帮手数量上限)），正在运行的队伍在关系图里那只生物上改。`first` 可以是 `unlimited`；`ratio` 为 1 就是不递减。单只生物也可以单独给一个数 `limit`。

名额满了的生物再创建帮手时会被告知，它可以向创建者或向你要更多名额。关系图会在它上面标一个按钮，按一下数字翻倍。帮手自己的配置和 `group_add_node` 的 `spawn_limit` 参数，只能把它本来能拿到的数调低。

配方的 `max_creatures` 是作者为整个团队计划的数量，不会拦下任何生物。生物再创建一只而超出时，结果里会写明现在有几只、原计划几只；`group_status` 也会列出这两个数。

创建者、第几代、上限、频道归属、关闭状态和 `max_creatures` 都随对话保存，继续、合并、拆分之后仍然有效。

## 我们怎么定义它

让一只生物有特权，有三种办法：

### 1. `root:` 配方关键字

```yaml
terrarium:
  root:
    base_config: "@kt-biome/creatures/general"
    system_prompt_file: prompts/root.md     # team-specific delegation prompt
    controller:
      reasoning_effort: high
  creatures:
    - name: coder
      base_config: "@kt-biome/creatures/swe"
```

配方加载器建出这个节点，标为特权，打开（或复用）一条 `report_to_root` 频道，让其他每只生物都能往上面发言，让这个节点收听团队里其他所有频道。和所有特权生物一样，它不用事先连好就能在所有频道上发言。它还会被挂成面向用户的界面（TUI / CLI / 网页标签页）。对团队工具来说，它和别的特权生物没有区别。

<a id="2-在配方成员上内联-privileged-true"></a>

### 2. 在配方成员上直接写 `privileged: true`

```yaml
terrarium:
  creatures:
    - name: planner
      base_config: "@kt-biome/creatures/general"
      privileged: true
```

用在你想要一个有特权、但不面向用户的成员时。比如一只特权“主管”带着几只干活的生物，另外还有一只面向用户的 root。

### 3. 自己加入生物

```python
from kohakuterrarium import Terrarium

async with Terrarium() as engine:
    sup = await engine.add_creature("@kt-biome/creatures/general")
    assert sup.is_privileged

    # An ordinary member, as in a recipe:
    worker = await engine.add_creature(
        "@kt-biome/creatures/swe", graph=sup.graph_id, is_privileged=False
    )

    # Root-style wiring (report_to_root + listen on every channel):
    await engine.assign_root(sup)
```

不写 `is_privileged` 就是有特权，除非 `parent_creature_id` 指明了新生物是哪只生物创建的。

## 我们怎么实现它

- **特权标记：** `Creature.is_privileged`，生物句柄的运行时属性，不属于底层 Agent 配置。
- **规则：** 每个团队工具都问 `terrarium/tools/permission.py`；谁在谁下面来自 `terrarium/graph/ownership.py`，帮手上限来自 `terrarium/spawn/budget.py`。
- **工具注册：** `terrarium/tools/group.py:sync_group_tools` 给每只生物装上团队工具，上限为 0 的拿掉 `group_add_node`。
- **配方 `root:`：** 配方加载器在节点建好后调用 `assign_root_to`。`terrarium/root.py:assign_root_to` 保证 `report_to_root` 频道存在，让团队里其他每只生物都能往上面发言，让特权生物收听所有已有的频道，并把它标为特权。
- **拓扑刷新：** 运行时提示词的订阅者监听 `TOPOLOGY_CHANGED` 事件，给每只受影响的生物重新生成“团队感知”那一块：它的频道和转发、它带着谁的队伍、那支队伍还能长多大。成员由 `group_status` 列出。

<a id="因此你可以做什么"></a>

## 所以你能做什么

- **面向用户的指挥。** 用户对特权生物说“让 SWE 修掉认证 bug，再让审查员过一遍”。它通过频道发消息，盯着 `report_to_root` 等结果。
- **动态组队。** 生物调用 `group_add_node` 创建专家，用 `group_channel` 声明频道，用 `group_wire` 加输出转发，用 `group_control_node` / `group_remove_node` 让成员收工。
- **团队套团队。** 负责人创建一个专家，专家再创建自己的帮手，并给它们开一条关闭的频道。负责人仍然能停掉、重新连线或移除其中任何一只；平级的另一支队伍做不到。
- **一个团队可以有多只特权生物。** 没规定只能有一只。团队里可以有一只面向用户的 root 加一只特权主管，或几只主管分管队伍。
- **方便观察的位置。** root 式的特权生物自动收听所有频道、接收 `report_to_root` 的消息，摘要插件、告警规则之类放在它身上正合适。

<a id="不要被它框住"></a>

<a id="别被它框住"></a>

## 不要被它框住

完全没有特权生物的团队也很正常：比如无界面的流水线、cron 驱动的协作、批处理任务。里面的成员照样能长出并管理自己的队伍。

<a id="另见"></a>

## 延伸阅读

- [生态瓶](terrarium.md)：团队和特权生物所在的引擎。
- [动态图](dynamic-graph.md)：团队工具怎么改拓扑、引擎怎么反应。
- [多只生物](README.md)：特权生物在整个模型里的位置。
- [内置功能里的 group_* 工具](../../reference/builtins.md)：每个工具的参数。
