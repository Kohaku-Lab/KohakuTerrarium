---
title: 生态瓶（Terrarium）
summary: 单只和多只生物团队的运行时引擎，讲频道、输出转发、热插拔、对话记录和可观测性。
tags:
  - concepts
  - multi-agent
  - terrarium
---

# 生态瓶（Terrarium）

## 它是什么

**生态瓶**（terrarium）是一个运行时引擎，进程里所有运行中的生物都住在里面。它自己不跑 LLM，也没有推理循环，LLM 和推理都在它托管的生物里。它真正管的是*结构*：哪些生物在同一个连通分量里、它们之间有哪些频道、每一轮结束的输出送到哪里、哪份记录存储对应哪张图，以及拓扑一变要跟着更新的各种记录。每个进程一个引擎，里面可以同时存在多张互不相连的图。

单独一个 Agent，在引擎里是一张**只有一只生物的图**。多生物团队是一张用频道连起来的**连通图**。你以前叫“terrarium”的配置文件，现在是一份**配方**：一串“加这些生物、声明这些频道、连这些边”的指令，由引擎执行。引擎一直都在，配方只是往里面填东西。

引擎做这些事：

1. **生物的增删查**：添加、移除、列出、查看。
2. **频道的增删改**：声明、连接生物、断开。
3. **输出转发**：把一轮结束事件送给指定目标。
4. **生命周期**：启动、停止、关停。
5. **拓扑维护**：连通性变了，自动拆分 / 合并图。
6. **对话记录合并 / 拆分**，和拓扑维护同步进行。
7. **可观测性**：一切能观察的事都走 `EngineEvent` 事件流。

它的职责就这些。没有一项涉及 LLM，全是引擎替里面的生物做的确定性结构工作。

### 心智模型：一个团队，一个 root

一开始（大多数用户之后也一直是）脑子里的画面是：一个团队，前面站着一只面向用户的 root 生物：

```
  +---------+       +---------------------------+
  |  User   |<----->|     Privileged node       |
  +---------+       |   (group tools, TUI)      |
                    +---------------------------+
                          |               ^
            sends tasks   |               |  observes
                          v               |
                    +---------------------------+
                    |     Terrarium engine      |
                    |  (topology, channels,     |
                    |   sessions, no LLM)       |
                    +-------+----------+--------+
                    |  swe  | reviewer |  ....  |
                    +-------+----------+--------+
```

这是**单张图的视角**：root 生物和它管的团队在一起，引擎在下面托着频道和拓扑。框架原生提供的就是这个，大多数配方写的也是这个。如果你只需要这些，看到这里就够了；本节剩下的内容是引擎内部细节，等单团队不够用了再看。

### 引擎全貌：承载所有图的运行时

引擎是整个进程的宿主，每个进程一个。里面可以同时有任意多张图（你的团队、随手开来聊两句的独立 Agent、一只没有同伴的监控生物），每张图各是一个连通分量。拓扑不是固定的：运行时可以在两张图之间拉一条频道，两张图就合并；也可以删掉频道，图可能又拆开。

```
              +-----------------------------------------+
              |              Terrarium engine           |
              |          (one per process, no LLM)      |
              +-----------------------------------------+
                |                  |                |
         graph A             graph B           graph C
   +-------------------+ +-------------+   +-------------+
   | root <- swe       | | scout       |   | watcher     |
   |    \-> reviewer   | | (solo)      |   | (no peers)  |
   |    \-> tester     | +-------------+   +-------------+
   +-------------------+

         |  ^
         |  |  connect(scout, swe, channel="leads")
         v  |  -> graphs A and B merge into one;
            |     environments union, attached
            |     session stores merge.
            |
         |  |  disconnect(reviewer, tester, ...)
         v  |  -> if removing the link fragments
            |     the graph, A splits; each side
            |     gets a copy of the parent session.
```

所有能观察到的事（文本块、工具活动、频道消息、拓扑变化）都从同一条事件总线（`EngineEvent` + `EventFilter`）出来。不管你有一张图还是十二张，订阅时只用一个过滤器。上面单张图的心智模型只是这个引擎的一种*投影*。

单团队之外，它还给你：

- **一个进程多个对话**：服务器把很多用户的对话作为互相独立的图，并排放在一个运行时引擎里。
- **运行时跨图改连接**：在两个独立运行的任务之间拉一条频道就把它们接起来，对话历史自动合并。
- **统一的可观测性**：一个订阅过滤器覆盖全部。
- **生物照样感觉不到外面这一层**：生物还是不知道自己在引擎里，它只知道自己的 Agent、工具，和所在图注入给它的频道句柄。

<a id="为什么要有它"></a>

## 为什么需要它

生物能独立搬来搬去之后（一只生物自己就能跑，同一份配置单独用也行），就需要一种办法把它们组合起来，又不要求它们彼此认识。生态瓶就是这个办法。

不变量是：生物永远不知道自己在生态瓶里。它按频道名收听，按频道名发言，仅此而已。从生态瓶里拿出来，它照样作为独立生物运行。

## 我们怎么定义它

生态瓶配置：

```yaml
terrarium:
  name: my-team
  root:                         # optional; the member you talk to, privileged
    base_config: "@kt-biome/creatures/general"
    system_prompt_file: prompts/root.md   # team-specific delegation prompt
  creatures:
    - name: swe
      base_config: "@kt-biome/creatures/swe"
      output_wiring: [reviewer]           # deterministic edge → reviewer
      channels:
        listen:    [tasks, feedback]
        can_send:  [status]
    - name: reviewer
      base_config: "@kt-biome/creatures/swe"   # reviewer role via prompt, not a dedicated creature
      system_prompt_file: prompts/reviewer.md
      channels:
        listen:    [status]
        can_send:  [feedback, status]     # conditional: approve vs. revise stays on channels
  channels:
    tasks:    "work items the team pulls from"
    feedback: "review comments routed back to the writer"
    status:   "broadcast status pings"
```

所有频道都是广播：每个收听者收到每一条发言。运行时会给每只生物自动建一条频道（用它的名字命名，别人可以用 `send_channel` 私信它）；如果有 root，还会建一个 `report_to_root` 频道，其他所有生物都能往里发言。

## 我们怎么实现它

- `terrarium/engine/engine.py`：`Terrarium` 类，每个进程一个。持有拓扑状态、活着的生物、environment、挂上的记录存储和事件订阅者列表。支持异步上下文管理器（`async with Terrarium() as t:`），还有几个类方法工厂（`from_recipe`、`with_creature`、`resume`）。
- `terrarium/graph/topology.py`：纯数据的图模型（`TopologyState`、`GraphTopology`、`ChannelInfo`、`TopologyDelta`）。不引用任何活的 Agent，不用 asyncio 就能测。连通分量是在“生物 ↔ 频道”二部图上做 BFS 算出来的；每次修改返回一个 delta，说明结果是 `merge`、`split` 还是 `nothing`。引擎在它上面叠加运行状态。
- `terrarium/creature/host.py`：`Creature`，引擎给每只生物套的包装。把原来独立 Agent 和能感知频道的两套接口合成一个类型。
- `terrarium/recipe/loader.py`：遍历一份 `TerrariumConfig` 应用到引擎上：声明频道、给每只生物建直达频道、声明了 root 时建 `report_to_root`、连接收听/发言边、注入频道触发器、启动所有东西。
- `terrarium/channels/channels.py`：频道注入（生物加入一张图、图里有它收听的频道时，给它的 Agent 加一个 `ChannelTrigger`），以及 `connect_creatures` / `disconnect_creatures` 的实现。
- `terrarium/root.py`：`assign_root_to` 辅助函数。拿一只已经在图里的生物，让它当这张图的 root：声明（或复用）`report_to_root` 频道，把图里其他生物都接上去往里发言，让 root 收听所有现有频道，再把 `creature.is_privileged = True` 打开。纯粹是频道和连接；工具注册和用户 IO 挂载留在更高层。用代码命令式建图、又想要常规的“一个团队一个 root”拓扑、而不走配方文件时，就用它。
- `terrarium/session/coord.py`：对话记录的合并/拆分策略。图合并时，两份旧存储合成一份新的；图拆分时，父存储给每一侧复制一份。
- `terrarium/events.py`：`EngineEvent` 的分类，加上 `EventFilter`、`ConnectionResult`、`DisconnectionResult`。

顶层的再导出是稳定的：`from kohakuterrarium import Terrarium, Creature, EngineEvent, EventFilter`。引擎之上面向用户的管理事务，用 [`Studio`](../studio.md)。

<a id="于是你能做什么"></a>

## 所以你能做什么

- **分工明确的专家团队。** 两只 `swe` 生物通过 `tasks` / `review` / `feedback` 这套频道拓扑协作，reviewer 角色靠提示词指定。
- **面向用户的特权生物。** 见[特权生物](privileged-node.md)。用户只和一个 Agent 说话，由它来编排整个团队。
- **用输出转发做确定性的流水线边。** 在生物配置里声明：它一轮结束的输出自动流向下一阶段，不指望 LLM 记得调用 `send_channel`。
- **热插拔专家。** 对话进行中直接加新生物，不用重启，现有频道会接上它。可以在 `Terrarium` 上用代码调用，图里的生物也可以通过[团队工具](../glossary.md#group-tools--团队工具)（`group_add_node`、`group_channel`、`group_wire`、…）来做。
- **不打扰地旁观。** 用 `EventFilter` 订阅引擎事件流；频道消息和拓扑、生命周期、工具事件一起流过来，不会和任何消费者抢。

## 输出转发和频道一起用

**条件性、可有可无的消息**，原来的答案还是频道，现在也依然正确：一个批准*或*打回的评审者、一条谁都能看的状态广播、一条群聊旁路。这些都靠生物自己调用 `send_channel`。

输出转发（output wiring）是框架层面的另一条路：生物在配置里声明 `output_wiring`，一轮结束时，运行时直接把一个 `creature_output` TriggerEvent 放进目标的事件队列。没有频道，没有工具调用：这个事件走的路和其他触发器一样。

**确定性的流水线边**（“下一步永远是 runner”）用输出转发。输出转发表达不了的条件、广播、旁观场景，留给频道。两者在同一个生态瓶里配合得很好，kt-biome 的 `deep_research` 和 `swe_team` 就是这么做的。

配置写法和混用模式见[生态瓶指南](../../guides/terrariums.md#输出转发)。

## 实话实说，现在做到哪

我们把生态瓶看作横向多 Agent 的一个**提议中的架构**，还没有完全定型。这些零件今天已经能一起工作（输出转发 + 频道 + 热插拔 + 旁观 + 给 root 的生命周期通知），kt-biome 的生态瓶也从头到尾跑通了它们。还在摸索的是惯用法：什么时候该用输出转发、什么时候该用频道；怎么不手写频道管线就表达条件分支；怎么让界面里转发活动和频道消息一样清楚。

工作流确实需要多只生物、又希望生物保持可移植时，用它。任务天然在一只生物内部就能拆开时，用子代理（纵向）；大多数“我需要上下文隔离”的直觉，用纵向更简单。两种都是正路，框架不替你挑。

我们在探索的完整改进清单（界面里展示转发事件、条件转发、内容模式、转发的热插拔）见 [ROADMAP](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/ROADMAP.md)。

<a id="别被它框住"></a>

## 不要被它框住

没有 root 的生态瓶是正当的（无人值守的协作任务）。没有其他生物的 root，就是一个带特殊工具的独立 Agent。一只生物在不同的运行里可以属于零个、一个或多个生态瓶；生态瓶不会“污染”生物。

<a id="另见"></a>

## 延伸阅读

- [多只生物](README.md)：纵向和横向。
- [特权生物](privileged-node.md)：每张图里带团队工具的那只生物；配方里的 `root:` 关键字把一只生物提升为特权生物。
- [动态图](dynamic-graph.md)：自动合并/拆分，以及图内的团队工具接口。
- [团队与对话记录](../impl-notes/graph-and-sessions.md)：合并和拆分时的记录是怎么维护的。
- [频道](../modules/channel.md)：组成生态瓶的基本件。
- [ROADMAP](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/ROADMAP.md)：生态瓶往哪里走。
