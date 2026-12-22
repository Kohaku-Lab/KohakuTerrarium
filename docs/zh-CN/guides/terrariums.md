---
title: 生态瓶 （Terrarium）
summary: 用频道、输出接线、特权节点、热插拔、观察模式做横向多代理协作。
tags:
 - guides
 - terrarium
 - multi-agent
---

# Terrarium

给想把多只Creature组起来合作的读者。

 **Terrarium** 是托管行程内所有运行中 Creature 的运行时引擎。一只独立的 Agent 就是引擎里的 1-creature 图；多创造物团队则是用频道连起来的连通图。引擎负责生命周期、共用频道、热插拔、输出接线、以及在图变化时跟著走的拓扑 + session 记账。它本身不执行 LLM、也没有推理回圈，LLM 与推理都活在它内部的 Creature 里。引擎**真正决定**的是结构：哪些 Creature 共享一个连通分量、哪个频道触发器在哪只 agent 上点火、每个回合结束的输出送往何处、哪个 session store 撑住哪个图。Creature 本身不知道自己在 Terrarium 里，它们只知道自己 listen 哪些频道名字、能送到哪些频道名字，而引擎让那些名字变成真的。

`terrarium.yaml` 设定档则成为一份 **recipe**：「加这些 Creature、宣告这些频道、接这些边」的序列，套用到引擎上。它不再是一种独立的实体。

相关概念：[Terrarium 概念](../concepts/multi-agent/terrarium.md)、[特权节点](../concepts/multi-agent/privileged-node.md)、[动态图](../concepts/multi-agent/dynamic-graph.md)、[频道](../concepts/modules/channel.md)。

我们把Terrarium当作横向多代理协作的 **提案架构**：这些零件凑得起来 (接线 + 频道 + 热插拔 + 观察 + 向 root 回报 lifecycle)，kt-biome 的四个Terrarium 把它们完整跑过一轮。还在摸索的是惯用写法；看下面的 [如实定位](#如实定位) 与 [ROADMAP](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/ROADMAP.md)。

## 设置结构

```yaml
terrarium:
  name: swe-team
  root:
    base_config: "@kt-biome/creatures/general"
    system_prompt_file: prompts/root.md    # 该团队专属的派工 prompt，跟Terrarium放一起
  creatures:
    - name: swe
      base_config: "@kt-biome/creatures/swe"
      output_wiring: [reviewer]            # 决定性边：每次 swe 回合结束 → reviewer
      channels:
        listen:   [tasks, feedback]
        can_send: [status]
    - name: reviewer
      base_config: "@kt-biome/creatures/swe"
      system_prompt_file: prompts/reviewer.md   # reviewer 角色用 prompt 表达，不另开Creature
      channels:
        listen:   [status]
        can_send: [feedback, results, status]  # 条件式：通过 → results、退件 → feedback
  channels:
    tasks:    "团队拉取的工作项"
    feedback: "送回作者的审阅备注"
    results:  "已通过的草稿"
    status:   "广播的状态 ping"
```

- **`creatures`**：跟独立 Creature 一样的继承与覆盖规则。多出 `channels.listen` / `channels.can_send`，加上选用的 `output_wiring`。
- **`channels`**：用名字（与可选的一行描述）宣告。所有频道都是广播：每个监听者都收到每一次 send。引擎层不存在 queue / consume 模式。
- **`output_wiring`**：每只 Creature 的目标清单，回合结束时自动收到这只 Creature 的输出。见 [输出接线](#输出接线)。
- **`root`**：选用的面向用户节点，被指定为图中的特权节点；见下。kt-biome 不附通用 `root` Creature，每个 Terrarium 自带 `prompts/root.md`。

字段参考：[配置参考](../reference/configuration.md)。

### 生物的输入

recipe 里的生物使用自己配置声明的 `input`，不论是继承来的还是自己写的，因此
webhook 或聊天机器人可以启动整个团队。读终端的输入（`cli`、`tui` 或没有声明）
不启动：一个终端无法服务整个团队，由 `kt run` 决定谁接收你输入的文字（见
[CLI 参考](../reference/cli.md)的 `--mode`）。Studio 与 `kt serve` 启动的会话，
以及恢复的会话，不运行声明的输入，消息来自连接的客户端。

如果生物自带输入，而你只想把它当普通成员，就在 recipe 里去掉这个输入：

```yaml
creatures:
  - name: triage
    base_config: ./creatures/webhook_bot
    no_inherit: [input]
    input: { type: none }
```

## recipe 只管图结构

recipe 描述的是 **结构**：哪些 Creature 存在、哪些频道存在、接哪些边。
它从不携带运行时资源配置。特别是，recipe **不携带任何
[Drive](../concepts/multi-agent/drive.md) 字段**——没有运行时开关、没有
注册选择、没有种子 Drive 记录。所有既有 recipe 在零 Drive 感知下仍然
有效。

Drive 运行时配置是一个显式的 `Terrarium(...)` 构造函数参数，应用在 recipe
应用*之外*，而不是在它*之内*：

```python
from kohakuterrarium import Terrarium
from kohakuterrarium.terrarium.drive.config import (
    DriveRuntimeConfig,
    default_registrations,
)

# 引擎被配置上它的运行时能力；recipe 只添加 creature/频道/接线。
# 已经配置好的引擎把它的 Drive 能力注入到 recipe 创建的每只 creature。
async with Terrarium(
    session_dir="runs/",
    drive_config=DriveRuntimeConfig(enabled=True),
    drive_registrations=default_registrations(),
) as engine:
    await engine.apply_recipe("@kt-biome/terrariums/swe_team")
    # ... 之后在这里通过 service 显式创建 Drive 记录 ...
```

`from_recipe`、`resume` 与 `with_creature` 把这同样的显式 Drive 参数转发
给构造函数；recipe 对象不变。因此把一个 recipe 应用到两个配置不同的引擎上
可能得到不同的 Drive 能力。被托管的产品（web、TUI、`kt`）通过 Studio 从
[`drive-settings.yaml`](../reference/configuration.md)解析这些参数；低层
引擎从不读那个文件。见 [Programmatic Drive](programmatic-drive.md)。

## 自动建立的频道

执行期一定会建：

- 每只 Creature 一条以它名字命名的频道，让别人可以透过 `send_channel` DM 它。
- 设了 `root` 时，多一条 `report_to_root` 频道，并把图中其他每只 Creature 都接线为可送往该频道、只让 root 监听。

这些不用自己宣告。

## 频道怎么接起来

每只 Creature的每个 `listen:` 项目，执行期会注册一个 `ChannelTrigger`，消息到的时候叫醒控制器。System prompt 会收到一小段拓扑描述，告诉Creature自己 listen 哪些频道、可以送到哪些。

`send_message` 工具会自动加上去；Creature用 `channel` 与 `message` 参数调用它。默认 bracket 格式长这样：

```
[/send_message]
@@channel=review
@@message=...
[send_message/]
```

Creature如果用 `tool_format: xml` 或 `native`，调用的样子不一样、语意相同。见 [编写 Creature 指南的工具格式一节](creatures.md)。

## 跑Terrarium

```bash
kt run @kt-biome/terrariums/swe_team --mode tui
```

`kt run` 能接 Creature 的地方也能接 recipe：含 `terrarium.yaml` 的文件夹、recipe 文件本身，或包引用。

- `--mode tui|cli|ktui`：界面。要看到整个团队并与它对话就指定一个。不给 `--mode` 时，只有在终端里、且没有任何成员带触发器或启动提示，输入的文字才会交给 root；由 Discord bot 或计时器唤醒的团队不需要终端
- `--llm <profile>`：覆盖每只 Creature 的 LLM
- `--session <path>` / `--no-session`：持久化
- `--add <creature>` / `--channel <name>`：这次运行时给 recipe 的图多加成员与频道

`--mode tui` 会为每只 Creature 开一个标签页（先开 root，没有 root 就是第一只 Creature），也为每条频道开一个 `#channel` 标签页。频道标签页实时显示流量；你在那里输入的内容会以 `human` 的身份发送到该频道，没有 root 的团队就是这样拿到第一个任务。`/channels` 会列出当前 Creature 监听与可发送的频道。`--mode cli` 把 root（或第一只 Creature）挂到行内 CLI。

## 特权节点（`root:`）模式

Recipe 里的 `root:` 关键字会把图内的一只 Creature 提升为[特权节点](../concepts/glossary.md#privileged-node--特权节点)。它从图内管理团队，不是从外面：

- 自动 listen 它所在图中的每一条频道。
- 收 `report_to_root`，其他每只 Creature 都被接线为可送往该频道。
- 拿到[组工具](../concepts/glossary.md#group-tools--组工具) (`group_add_node`、`group_remove_node`、`group_start_node`、`group_stop_node`、`group_channel`、`group_wire`、`group_status`)。
- 自动收到一段产生的「图感知」prompt，列出当前的 Creature、频道、listen / send 接线、输出接线边；该段会在拓扑变化时刷新。
- Terrarium 跑 TUI/CLI 时，它就是面向用户的介面。

想要一个单一对话介面时用 root；纯背景合作的流程就不用。

```yaml
terrarium:
  root:
    base_config: "@kt-biome/creatures/general"
    system_prompt_file: prompts/root.md   # 该团队专属的派工 prompt
```

kt-biome 不附通用 `root` Creature。每个Terrarium自己拥有 `root:` 区块与对应的 `prompts/root.md`，prompt 可以直接点名真实的团员 (「写程式 → 送到 `driver`」)，因为它住在它 orchestrate 的团队旁边。框架会自动提供管理工具组与拓扑概况。

设计理由请看 [concepts/multi-agent/privileged-node](../concepts/multi-agent/privileged-node.md)。

## 执行期热插拔

从 root (通过工具) 或写程式直接对引擎操作：

```python
from kohakuterrarium import Terrarium

async with Terrarium() as engine:
    await engine.apply_recipe("@kt-biome/terrariums/swe_team")
    tester = await engine.add_creature(
        "@kt-biome/creatures/swe", creature_id="tester",
    )
    # tester 落在自己的 singleton graph；connect() 会把它合进来。
    swe = engine["swe"]
    result = await engine.connect(swe, tester, channel="review")
    # result.delta_kind == "merge"
```

跨图的 `connect()` 会合并两个图：environment 取联集，挂著的 session store 合并成一份（`parent_session_ids` 记下血缘），新的 listener 会被注入 `ChannelTrigger`。`disconnect()` 可能把图拆回两边、并把 parent session 复制到两侧。参考 [`examples/code/terrarium_hotplug.py`](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/examples/code/terrarium_hotplug.py)。

频道接线、组消息和 output wiring 等路由操作只会在调用者当前的逻辑图内解析目标。请优先使用精确的运行时 Creature ID；显示名或配置名只有在图内唯一时才会被接受，歧义、过期或属于其他图的目标都会被拒绝。这些操作不会隐式合并彼此断开的图；请先用精确端点调用 `connect()`。

同样的 mutation 也开放给图中的特权节点透过组工具呼叫：`group_add_node`、`group_remove_node`、`group_start_node`、`group_stop_node`、`group_channel`、`group_wire`。它们合在一起就是图内的「图编辑器」，让 LLM 驱动的 root 在执行中演化团队。

热插拔很适合临时补一个专员、又不用重启。既有频道会自动吸收新的 listener；新 Creature 会在它的 system prompt 看到自己的频道拓扑。

## 观察模式 (debug 用)

频道观察是对频道流量的非破坏性旁听：observer 读消息，但不会跟 queue 消费者竞争。写程序时可以订阅引擎的事件流，只留频道消息：

```python
from kohakuterrarium import EventFilter, EventKind

async for ev in engine.subscribe(EventFilter(kinds={EventKind.CHANNEL_MESSAGE})):
    print(f"[{ev.channel}] {ev.creature_id}: {ev.payload}")
```

Dashboard 以 attach policy 的形式提供同样的观察，不会消费底下的频道消息。

## 程序化Terrarium

```python
import asyncio
from kohakuterrarium import Terrarium

async def main():
    engine = await Terrarium.from_recipe("@kt-biome/terrariums/swe_team")
    try:
        # 用 id 找到引擎里某只 Creature
        async for chunk in engine["swe"].chat("Fix the auth bug."):
            print(chunk, end="", flush=True)
    finally:
        await engine.shutdown()

asyncio.run(main())
```

更多写法 (事件订阅、热插拔、独立 + recipe 共存) 看 [程序化使用指南](programmatic-usage.md)，以及 [`examples/code/`](https://github.com/Kohaku-Lab/KohakuTerrarium/tree/main/examples/code) 里可执行的脚本 (`terrarium_solo.py`、`terrarium_recipe.py`、`terrarium_hotplug.py`)。

新代码请用 `Terrarium`。

## 输出接线

频道依赖 Creature **记得 ** 调用 `send_message`。对于那种确定性的 pipeline 边（「每次 coder 写完，runner 就要跑它写的东西」），框架提供另一条路： ** 输出接线 (output wiring)**。

Creature 在 config 宣告自己回合结束的输出要送去哪。每个回合边界，框架会对每个目标的事件伫列发一个 `creature_output` `TriggerEvent`。不用 `send_message`、不用 `ChannelTrigger`、中间也没频道。

```yaml
# terrarium.yaml 的 creature 区块
- name: coder
  base_config: "@kt-biome/creatures/swe"
  output_wiring:
    - runner                              # 简写 = {to: runner, with_content: true}
    - { to: root, with_content: false }   # lifecycle ping (只带 metadata)
  channels:
    listen: [reverts, team_chat]
    can_send: [team_chat]
```

完整字段结构在 [reference / configuration 的 output wiring 一节](../reference/configuration.md#输出接线)。重点属性：

- **`to: <creature-name>`** 指同一个 Terrarium 里的另一只 Creature。
- **`to: root`** 是魔术字符串目标，解析为配方 `root:` 关键字指定的特权节点。做 lifecycle ping 很好用；即使 root 没在 listen 任何频道，也能看到这个事件。
- **`with_content: false`** 送过去的事件 `content` 是空的，纯粹是「回合结束了」的 metadata 讯号。
- **`prompt` / `prompt_format`** 客制接收端的 prompt-override 文字。

### 什么时候接线、什么时候用频道

以下情况用 **输出接线**：

- 这条边是决定性的：某只Creature的输出永远往下一站。
- 你要 lifecycle 观察，但又不想Creature自己记得调用 `send_message`。
- Pipeline 是线性的 (或是回圈型、但回圈回头仍然无条件)。

以下情况留在 **频道**：

- 这条边是条件式的。Reviewer 通过或退件；analyzer 保留或丢弃。接线不能分支，频道可以。
- 流量是广播 / status / team-chat：选择性、多人观察。
- 你要的是 group-chat 形状：多人可送、多人可听。

同一个 Terrarium 里两种机制可以自由搭配。kt-biome 的 `auto_research` 在线性边 (ideator → coder → runner → analyzer) 用接线，在 analyzer 的保留/丢弃决定与 team-chat status 用频道。

### 接收端看到接线事件时会怎样

事件会落进目标Creature的事件伫列，走跟其他触发器一样的 `_process_event` 路径。TUI 上接收端的 tab 会照一般回合的样子渲染 (prompt 注入、LLM 文字、工具)。注册在接收端的插件通过既有的 `on_event` hook 看得到这个事件，没有新的插件 API。

## 如实定位

两种合作机制已经能涵盖今天大多数团队：频道 (工具 + 触发器，自愿) 与输出接线 (框架层、自动)。kt-biome 的Terrarium 把两个都跑过：确定性 pipeline 边用接线，条件式分支与 team-chat 流量用频道。

还在摸索的是惯用写法。Observer 面板与 TUI 对接线事件的呈现，比对频道流量薄。条件式边还是得走频道，因为接线不能分支；要不要加个小小的 `when:` filter，我们想通过实际使用慢慢弄清楚，而不是先设计出来。内容模式 (`last_round` 与 `all_rounds` 与 summary) 之后或许对想把草稿推理一起带著走的 pipeline 有用；目前不确定。开放问题整组在 [ROADMAP](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/ROADMAP.md)。

当一个 parent 可以自己拆解的时候， **子代理** (单一Creature内的垂直派工) 更单纯：对大多数「我只是想要 context 隔离」的直觉来说，这才是比较简单的答案。只有当你真的想要不同Creature各自合作、而且希望这些Creature还能保持可以独立执行的 config 时，才伸手去碰Terrarium。

## 疑难排解

- **团队卡住、没人传消息**。 最常见原因：寄件方靠 `send_message`，但 LLM 忘记调用。两种解：
 - 对确定性 pipeline 边加 `output_wiring:`，框架不会忘。
 - 条件式边必须留在频道的话，就加强寄件方 prompt 对该频道的提醒。
 打开 `#channel` 标签页（`--mode tui`）或 web UI 的频道视图，即时看频道流量。
- **Creature 没有对频道消息做出反应**。 确认 `listen` 有这个频道名字、`ChannelTrigger` 有注册 (在它的标签页输入 `/channels` 会打印接线)。
- **Root 看不到 Creature 在做什么**。 两条路：把 `report_to_root` 加进该 Creature 的 `can_send` (走频道)；或把 `{to: root, with_content: false}` 加进它的 `output_wiring` (走框架层 lifecycle ping；就算 Creature 不调用 `send_message` 也会触发)。
- **接线目标没有收到内容**。 确认目标 Creature 在同一个 Terrarium、且正在跑。接线以 Creature 名称 (或魔术字符串 `root`) 解析；不存在或停掉的目标会被 log 下来然后跳过。
- **Creature 很多的时候启动很慢**。 每只 Creature 各自起自己的 LLM provider 与 trigger manager；启动时间大致随 Creature 数线性增加。

## 延伸阅读

- [Creatures 指南](creatures.md)：每一条Terrarium entry 都是一只 Creature。
- [组合代数开发指南](composition.md)：只需要小回圈、不需要整个Terrarium的时候，Python 端的替代方案。
- [程序化使用指南](programmatic-usage.md)：`Terrarium` 引擎。
- [概念 / Terrarium](../concepts/multi-agent/terrarium.md)：Terrarium为什么长这样。
