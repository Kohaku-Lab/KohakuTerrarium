---
title: 特权节点
summary: 可以变更整张图的生物；其他生物只能变更自己下面的团队。
tags:
  - concepts
  - multi-agent
  - privileged
  - root
---

# 特权节点

## 它是什么

[图](../glossary.md#graph--图)中的每一只生物都有
[组工具](../glossary.md#group-tools--组工具)，并带领图中自己下面的那一块：它生成的
生物，以及它们再派生的生物。**特权节点**（privileged node）带领整张图：不论是谁
建立的，它都可以变更图中的每一只生物与每一条频道，唯独另一个特权节点例外，
只有用户能移除、停止、暂停或强制终止特权节点。

从结构上说，它就只是另一只生物：同样的配置、同样的模块、同样的生命周期。
差别只在一个运行时标记 `creature.is_privileged`。

- **用户**加入的生物是特权：从网页、CLI、API，或在程序中调用
  `Terrarium.add_creature(...)`。
- **由另一只生物**生成的不是，而且有[生成额度](#团队可以长多大)。
- **配方**自己写明：`root:` 节点与标记 `privileged: true` 的成员是特权，其他成员
  是带默认额度的一般生物。

## 为什么它存在

两个需求共享同一个答案：

1. **能够编辑自己的图。** 多代理工作经常在执行中才发现真正需要的团队
   形状。每只生物塑造自己的那一块；这个标记标识哪些生物可以重塑整体。
2. **面向用户的接口。** 当人类在与图互动时，需要一个单一的对话对象。
   那个节点通常也想要同样的权力（看到正在发生什么、生成助手、重新
   接线频道），所以面向用户的节点和特权节点常常是同一只。

`root:` 配方关键字把第二种情况收为一行简写：宣告一个特权节点，并套上
标准的“面向用户 root”接线（一条 `report_to_root` 频道供所有人汇报、
root 监听图中其他每一条频道）。底层机制就是特权标记加上接线；“root”
只是惯例。

## 谁可以做什么

“自己的团队”指该生物本身与它下面的全部生物。

| 工具 | 一般生物 | 特权节点 |
|---|---|---|
| `group_status` | 看得到整个组；只读得到自己所在频道的消息 | 相同，且读得到全部消息 |
| `group_add_node` | 上限内还有空位时 | 一律可以 |
| `group_remove_node`、`group_control_node` | 自己下面的生物 | 每一只非特权的生物 |
| `group_channel` | 见下 | 每一条频道 |
| `send_channel` | 自己接线为可送往的频道 | 每一条频道，不需要接线 |
| `group_wire` | 从自己的团队，到自己的团队、自己的创建者或特权节点 | 任意 |
| `group_send` | 给自己的创建者、自己的团队或特权节点 | 任意 |

没有生物能对自己使用这些工具；会把图切成两半的变更，只有特权节点或用户可以做。

**频道。** 频道默认是开放的。任何生物都能带自己的团队加入开放频道；关闭的频道只有
创建者那一方与特权节点能加入成员。生物可以变更、关闭或删除自己团队建立的频道，
或只有自己团队在用的频道。自己团队建立的频道里有外人时，可以把他们移出，或直接
删除频道，他们会收到通知。它不能把外人拉进频道。配方中每只生物都有的收件频道
属于那只生物，并且是关闭的。

特权节点能在组的每一条频道上发送，包括关闭的频道，以及只有其他机器上的生物在用的
频道。接线决定谁听得到谁，这点不变：它只听得到自己监听的频道。

**工作做完时。** 生物知道是谁创建了自己，用 `group_send` 把结果交给它。创建者不必追问，
也不必在调用里等待：结束自己的回合就好，回答会开始下一个回合。以下情况也会告诉创建者：

- 生物的第一件任务结束了却没有回答，而且它下面没有生物还在工作，也没有谁还可能在频道上写给它；
  附上它自己对话里最后的文字。在频道上问了问题的生物会等还在工作的、在等用户的、或被重启
  中断的那些生物，KT 重启之后也继续等；对方的机器不在线时最多等一分钟；
- 它的回合失败或到了上限；直到有回合正常结束之前只说一次；
- KT 在第一件任务进行到一半时结束，而这只生物正等用户让它继续。这不会开始创建者的
  回合，创建者在自己的下一个回合读到。这只生物会显示为中断，并有“继续”，仍然要交出回答。

用户要求的或用户停下的回合不会通知。已有输出接线把这个回合送给创建者时，就不再另外通知；
生物在这个回合里于创建者听得到的频道上说了话，也一样。创建频道的生物自己就在频道上。

**移除。** 被移除生物的孩子与频道交给它的创建者。`subtree: true` 会把它下面的全部
一起移除。上面没有创建者时，它们不属于任何生物，由特权节点与用户管理。

## 团队可以长多大

上限是一只生物下面同时可以活着的生物数。下面的全都算：它的孩子，以及孩子再生成的。
所以孩子的团队一定是创建者团队的一部分，移除其中任何一只都会空出位置。

- 特权节点没有上限。
- 它派生的生物是第一代，下面可以有 **16** 只。之后每一代减半：8、4、2、1。第六代是
  0，没有 `group_add_node`。

`first`（16）与 `ratio`（0.5）由你决定：在设置页为整个 KT 设定，在一条线最上面那只
生物的配置中为那条线设定（[`spawn:`](../../reference/configuration.md#生成上限)），
或在图上那只生物为运行中的线设定。`first` 可以是 `unlimited`；`ratio` 为 1 表示不递减。
单只生物也可以有自己的数字 `limit`。

满了的生物在生成时会被告知，并可以向创建者或你要更多空间。图上会标出它，按一下就把
它的数字加倍。孩子自己的配置与 `group_add_node` 的 `spawn_limit` 参数只能降低它原本会
得到的。配方的 `max_creatures` 另外限制整张图。

创建者、第几代、上限、频道拥有者、关闭状态与 `max_creatures` 都随会话保存，
恢复、合并与分裂后仍然有效。

## 我们怎么定义它

让节点变成特权的三种方式：

### 1. `root:` 配方关键字

```yaml
terrarium:
  root:
    base_config: "@kt-biome/creatures/general"
    system_prompt_file: prompts/root.md     # 这个团队专用的提示词
    controller:
      reasoning_effort: high
  creatures:
    - name: coder
      base_config: "@kt-biome/creatures/swe"
```

配方加载器会建立该节点、把它标记为特权、开启（或重用）一条
`report_to_root` 频道、把图中其他每一只生物都接线为可送往该频道，并让该
节点监听图中其他每一条频道。和每个特权节点一样，它不需要接线就能在所有
频道上发送。它同时被挂载为面向用户的接口（TUI / CLI /
网页 tab）。对组工具来说，它和其他特权节点没有分别。

### 2. 在配方成员上内联 `privileged: true`

```yaml
terrarium:
  creatures:
    - name: planner
      base_config: "@kt-biome/creatures/general"
      privileged: true
```

适用于“我要一个不是面向用户的特权成员”的情况，例如，旁边坐着几位工人的
特权“主管”节点，独立于另一个面向用户的 root。

### 3. 自己加入生物

```python
from kohakuterrarium import Terrarium

async with Terrarium() as engine:
    sup = await engine.add_creature("@kt-biome/creatures/general")
    assert sup.is_privileged

    # 普通成员，和配方里一样：
    worker = await engine.add_creature(
        "@kt-biome/creatures/swe", graph=sup.graph_id, is_privileged=False
    )

    # 像 root 一样接线（report_to_root，并听每个频道）：
    await engine.assign_root(sup)
```

不写 `is_privileged` 就是特权，除非 `parent_creature_id` 指明了生成它的生物。

## 我们怎么实现它

- **特权标记：** `Creature.is_privileged` 是生物句柄的运行时属
  性，与底层 Agent 配置无关。
- **规则：** 每个组工具都问 `terrarium/tools/permission.py`；谁在谁下面来自
  `terrarium/graph/ownership.py`，生成上限来自 `terrarium/spawn/budget.py`。
- **工具注册：** `terrarium/tools/group.py:sync_group_tools` 给每只生物组工具，
  上限为 0 时收回 `group_add_node`。
- **配方 `root:`：** 配方加载器在节点建立后调用 `assign_root_to`。
  `terrarium/root.py:assign_root_to` 会确保 `report_to_root` 频道存
  在、把图中其他每一只生物接线为可送往该频道、让特权节点监听每一条已
  存在的频道，并把它标记为特权。
- **拓扑刷新：** 运行时提示订阅器会监听 `TOPOLOGY_CHANGED` 事件，并为每一只
  受影响的生物重新生成“图感知”区块：它的频道与接线、它带领谁的团队、那个团队
  还能长多大。成员清单由 `group_status` 列出。

## 因此你可以做什么

- **面向用户的指挥者。** 用户对特权节点说：“叫 SWE 修 auth bug，再叫
  reviewer 批准。”节点通过频道送消息，并监看 `report_to_root` 得知完
  成情况。
- **动态团队建构。** 生物调用 `group_add_node` 生成专家、
  `group_channel` 宣告频道、`group_wire` 加入输出接线、
  `group_control_node` / `group_remove_node` 收掉成员。
- **团队里的团队。** 主管生成专家，专家再生成自己的助手并为他们建立关闭的频道。
  主管仍然可以停止、重新接线或移除其中任何一只；旁边的团队不行。
- **每个图可以有多个特权节点。** 没有规定只能有一个。一个图可以同时有
  面向用户的 root 和特权主管，或多位主管分摊团队。
- **可观测性的枢纽。** root 风格的特权节点会自动监听每一条频道并接收
  `report_to_root` 的流量，这正是执行摘要插件、告警规则等工作的最
  佳位置。

## 不要被它框住

完全没有特权节点的图也合理，像是无头 pipeline、cron 驱动的协调、批量任务。
其中的成员一样可以长出并管理自己的团队。

## 另见

- [生态瓶](terrarium.md)：图与其特权节点所栖身的引擎。
- [动态图](dynamic-graph.md)：组工具如何变更拓扑、引擎如何反应。
- [多代理概览](README.md)：特权节点在整个模型中的位置。
- [reference/builtins.md 的 group_* 工具](../../reference/builtins.md)：
  每个工具的参数。
