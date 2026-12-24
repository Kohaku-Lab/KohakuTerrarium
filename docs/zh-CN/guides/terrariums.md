---
title: 生态瓶（Terrarium）
summary: 用频道、输出接线、特权节点、热插拔、观察模式做横向多代理协作。
tags:
 - guides
 - terrarium
 - multi-agent
---

# Terrarium

给想把多只生物组起来合作的读者。

 **生态瓶** 是托管行程内所有运行中生物的运行时引擎。一只独立的 Agent 就是引擎里只有一只生物的图；多生物团队则是用频道连起来的连通图。引擎负责生命周期、共用频道、热插拔、输出接线、以及在图变化时跟著走的拓扑 + session 记账。它本身不执行 LLM、也没有推理回圈，LLM 与推理都活在它内部的生物里。引擎**真正决定**的是结构：哪些生物共享一个连通分量、哪个频道触发器在哪只 agent 上点火、每个回合结束的输出送往何处、哪个 session store 撑住哪个图。生物本身不知道自己在生态瓶里，它们只知道自己 listen 哪些频道名字、能送到哪些频道名字，而引擎让那些名字变成真的。

`terrarium.yaml` 配置文件是一份 **recipe**：「加这些生物、宣告这些频道、接这些边」的序列，套用到引擎上。

相关概念：[生态瓶概念](../concepts/multi-agent/terrarium.md)、[特权节点](../concepts/multi-agent/privileged-node.md)、[动态图](../concepts/multi-agent/dynamic-graph.md)、[频道](../concepts/modules/channel.md)。

我们把生态瓶当作横向多代理协作的 **提案架构**：这些零件凑得起来 (接线 + 频道 + 热插拔 + 观察 + 向 root 回报 lifecycle)，kt-biome 的三个生态瓶把它们完整跑过一轮。还在摸索的是惯用写法；看下面的 [如实定位](#如实定位) 与 [ROADMAP](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/ROADMAP.md)。

## 在哪里设置

| 要做的事 | 网页、桌面应用 | ktui | 命令行、文件 |
|---|---|---|---|
| 把一个团队写成配方 | | | 含有 `terrarium.yaml` 的文件夹 |
| 启动 | **新会话** → **由配方** | | `kt run <recipe>`、`kt-ui <recipe>` |
| 在运行中的会话加入生物或频道 | 会话里 **生物** 或 **频道** 旁的 **+**；关系图 → **添加** | 关系图页（`alt+2`），或 `/spawn` | `kt run` 的 `--add`、`--channel` |
| 改变谁听得到谁 | 频道的成员；关系图 | 关系图页 | 配方里的 `channels` 与 `output_wiring` |
| 设置团队能长多大 | 设置 → **生物运行**；单只生物则在关系图里它的详细信息 | `ctrl+k` → **生成的生物** | `kt config spawn` |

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

- **`creatures`**：跟独立生物一样的继承与覆盖规则。多出 `channels.listen` / `channels.can_send`，加上选用的 `output_wiring`。
- **`channels`**：用名字（与可选的一行描述）宣告。所有频道都是广播：每个监听者都收到每一次 send。引擎层不存在 queue / consume 模式。
- **`output_wiring`**：每只生物的目标清单，回合结束时自动收到这只生物的输出。见 [输出接线](#输出接线)。
- **`root`**：选用的面向用户节点，被指定为图中的特权节点；见下。kt-biome 不附通用 `root` 生物，每个生态瓶自带 `prompts/root.md`。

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

recipe 描述的是 **结构**：哪些生物存在、哪些频道存在、接哪些边。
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

- 每只生物一条以它名字命名的频道，让别人可以透过 `send_channel` DM 它。
- 设了 `root` 时，多一条 `report_to_root` 频道，并把图中其他每只生物都接线为可送往该频道、只让 root 监听。

这些不用自己宣告。

## 频道怎么接起来

每只生物的每个 `listen:` 项目，执行期会注册一个 `ChannelTrigger`，消息到的时候叫醒控制器。System prompt 会收到一小段拓扑描述，告诉生物自己 listen 哪些频道、可以送到哪些；对特权生物来说，后者是图中的每一条频道。

每只生物都有 `send_channel` 工具，参数是 `channel` 与 `message`；`reply_to` 用来回答某一条消息，并引用它的开头。每条消息都带着一个短的 id。

## 在频道里说话

在网页上，频道就是一间聊天室。在会话左边的列表里，从 **频道** 底下选它。

- 你写的话，每只在听的生物都会收到。你的消息在右边。
- **@** 用来选一个名字写进消息。它只是文字，其他生物也会读到这条消息。
- 消息上的 **回复** 会引用那条消息。
- 聊天室旁边的成员列表显示谁在听、谁会写，也可以在那里修改。会话里的生物点击就能加入，**新的生物…** 会启动另一只，移出之后可以撤销。
- 新成员不会收到之前的消息，但可以自己用 `group_channel` 读。

在 ktui 里，频道是其中一个对话，用 `alt+↑` 与 `alt+↓` 切换过去。

## 跑生态瓶

```bash
kt-ui @kt-biome/terrariums/swe_team
```

[ktui](ktui.md) 显示整个团队：每只生物、每条频道都是一个对话，用 `alt+↑` 与 `alt+↓` 切换。你在频道里写的内容会以 `human` 的身份发送到该频道，没有 root 的团队就是这样拿到第一个任务。关系图页（`alt+2`）显示谁在哪里发送和收听。在网页上，用**新会话**启动团队。

`kt-ui` 与 `kt run` 能接生物的地方也能接 recipe：含 `terrarium.yaml` 的文件夹、recipe 文件本身，或包引用。`kt run` 适合脚本，以及没有人看着的团队：

- `--mode ktui|tui|cli`：界面。不给 `--mode` 时，只有在终端里、且没有任何成员带触发器或启动提示，输入的文字才会交给 root；由 Discord bot 或计时器唤醒的团队不需要终端
- `--llm <profile>`：覆盖每只生物的 LLM
- `--session <path>` / `--no-session`：持久化
- `--add <creature>` / `--channel <name>`：这次运行时给 recipe 的图多加成员与频道

`/channels` 会列出正在对话的生物收听与可发送的频道。`--mode tui` 与 `--mode cli` 是较早的前端，见[CLI 多生物](cli-multi-creature.md)。

## 特权节点（`root:`）模式

Recipe 里的 `root:` 关键字会把图内的一只生物提升为[特权节点](../concepts/glossary.md#privileged-node--特权节点)。它从图内管理团队，不是从外面：

- 自动 listen 它所在图中的每一条频道。
- 收 `report_to_root`，其他每只生物都被接线为可送往该频道。
- 能在图中的每一条频道上发送，和每只特权生物一样，不需要 `can_send`。
- 在整张图上使用[组工具](../concepts/glossary.md#group-tools--组工具)。其他成员有同样的工具，用在自己的团队上。
- 自动收到一段产生的「图感知」prompt，列出当前的生物、频道、listen / send 接线、输出接线边；该段会在拓扑变化时刷新。
- 生态瓶跑 TUI/CLI 时，它就是面向用户的介面。

想要一个单一对话介面时用 root；纯背景合作的流程就不用。

```yaml
terrarium:
  root:
    base_config: "@kt-biome/creatures/general"
    system_prompt_file: prompts/root.md   # 该团队专属的派工 prompt
```

kt-biome 不附通用 `root` 生物。每个生态瓶自己拥有 `root:` 区块与对应的 `prompts/root.md`，prompt 可以直接点名真实的团员 (「写程式 → 送到 `driver`」)，因为它住在它 orchestrate 的团队旁边。框架会自动提供管理工具组与拓扑概况。

设计理由请看 [concepts/multi-agent/privileged-node](../concepts/multi-agent/privileged-node.md)。

## 执行期热插拔

从 root (通过工具) 或写程式直接对引擎操作：

```python
from kohakuterrarium import Terrarium

async with Terrarium() as engine:
    await engine.apply_recipe("@kt-biome/terrariums/swe_team")
    tester = await engine.add_creature(
        "@kt-biome/creatures/swe", name="tester",
    )
    # tester 落在自己的 singleton graph；connect() 会把它合进来。
    swe = engine["swe"]
    result = await engine.connect(swe, tester, channel="review")
    # result.delta_kind == "merge"
```

跨图的 `connect()` 会合并两个图：environment 取联集，挂著的 session store 合并成一份（`parent_session_ids` 记下血缘），新的 listener 会被注入 `ChannelTrigger`。`disconnect()` 可能把图拆回两边、并把 parent session 复制到两侧。参考 [`examples/code/terrarium_hotplug.py`](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/examples/code/terrarium_hotplug.py)。

合并后的会话保留用户取的名称。两边都没有或都有时，沿用 `into` 所指生物的会话名称；没有给 `into` 时，沿用生物较多的那个，再看哪个较早开始。

频道接线、组消息和 output wiring 等路由操作只会在调用者当前的逻辑图内解析目标。请优先使用精确的运行时生物 ID；显示名或配置名只有在图内唯一时才会被接受，歧义、过期或属于其他图的目标都会被拒绝。这些操作不会隐式合并彼此断开的图；请先用精确端点调用 `connect()`。

同样的 mutation 也开放给图中的生物透过组工具呼叫：`group_add_node`、`group_remove_node`、`group_control_node`、`group_channel`、`group_wire`。生物用它们演化自己的团队，特权节点则演化整张图。团队能长多大有上限，见[特权节点](../concepts/multi-agent/privileged-node.md#团队可以长多大)。

热插拔很适合临时补一个专员、又不用重启。既有频道会自动吸收新的 listener；新生物会在它的 system prompt 看到自己的频道拓扑。

## 观察模式 (debug 用)

观察频道不会拿走任何消息：每个 listener 仍会收到全部。写程序时可以订阅引擎的事件流，只留频道消息：

```python
from kohakuterrarium import EventFilter, EventKind

async for ev in engine.subscribe(EventFilter(kinds={EventKind.CHANNEL_MESSAGE})):
    print(f"[{ev.channel}] {ev.creature_id}: {ev.payload}")
```

在网页和 ktui 里，打开频道就能实时看到流量。

## 程序化生态瓶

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

更多写法 (事件订阅、热插拔、独立 + recipe 共存) 看 [程序化使用指南](programmatic-usage.md)，以及 [`examples/code/`](https://github.com/Kohaku-Lab/KohakuTerrarium/tree/main/examples/code) 里可执行的脚本 (`terrarium_recipe.py`、`terrarium_hotplug.py`)。

新代码请用 `Terrarium`。

## 输出接线

频道依赖生物 **记得** 调用 `send_channel`。对于那种确定性的 pipeline 边（「每次 coder 写完，runner 就要跑它写的东西」），框架提供另一条路： **输出接线 (output wiring)**。

生物在 config 宣告自己回合结束的输出要送去哪。每个回合边界，框架会对每个目标的事件伫列发一个 `creature_output` `TriggerEvent`。不用 `send_channel`、不用 `ChannelTrigger`、中间也没频道。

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

- **`to: <creature-name>`** 指同一个生态瓶里的另一只生物。
- **`to: root`** 是魔术字符串目标，解析为配方 `root:` 关键字指定的特权节点。做 lifecycle ping 很好用；即使 root 没在 listen 任何频道，也能看到这个事件。
- **`with_content: false`** 送过去的事件 `content` 是空的，纯粹是「回合结束了」的 metadata 讯号。
- **`prompt` / `prompt_format`** 客制接收端的 prompt-override 文字。

### 什么时候接线、什么时候用频道

以下情况用 **输出接线**：

- 这条边是决定性的：某只生物的输出永远往下一站。
- 你要 lifecycle 观察，但又不想生物自己记得调用 `send_channel`。
- Pipeline 是线性的 (或是回圈型、但回圈回头仍然无条件)。

以下情况留在 **频道**：

- 这条边是条件式的。Reviewer 通过或退件；analyzer 保留或丢弃。接线不能分支，频道可以。
- 流量是广播 / status / team-chat：选择性、多人观察。
- 你要的是 group-chat 形状：多人可送、多人可听。

同一个生态瓶里两种机制可以自由搭配。[`auto_research`](examples.md) 在线性边 (ideator → coder → runner → analyzer) 用接线，在 analyzer 的保留/丢弃决定与 team-chat status 用频道。

### 接收端看到接线事件时会怎样

事件会落进目标生物的事件伫列，走跟其他触发器一样的路径：忙碌的接收端在下一个工具轮次边界取走它，空闲的接收端会开启一个回合。TUI 上接收端的 tab 会照一般回合的样子渲染 (prompt 注入、LLM 文字、工具)。注册在接收端的插件通过既有的 `on_event` hook 看得到这个事件，没有新的插件 API。

### 接成一圈的生物

两只互相接线的生物，每个回合结束都会叫醒对方。从第三轮开始，事件会告诉接收端（也告诉你）这是一个圈，
以及现在是第几轮。没有事要做的生物不写回答就结束回合：这个回合不会传下去，圈就此结束。
什么都没做、只重复上一个回答时也一样。你的下一条消息会重新开始计数。

## 如实定位

两种合作机制已经能涵盖今天大多数团队：频道 (工具 + 触发器，自愿) 与输出接线 (框架层、自动)。kt-biome 的生态瓶把两个都跑过：确定性 pipeline 边用接线，条件式分支与 team-chat 流量用频道。

还在摸索的是惯用写法。Observer 面板与 TUI 对接线事件的呈现，比对频道流量薄。条件式边还是得走频道，因为接线不能分支；要不要加个小小的 `when:` filter，我们想通过实际使用慢慢弄清楚，而不是先设计出来。内容模式 (`last_round` 与 `all_rounds` 与 summary) 之后或许对想把草稿推理一起带著走的 pipeline 有用；目前不确定。开放问题整组在 [ROADMAP](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/ROADMAP.md)。

当一个 parent 可以自己拆解的时候， **子代理** (单一生物内的垂直派工) 更单纯：对大多数「我只是想要 context 隔离」的直觉来说，这才是比较简单的答案。只有当你真的想要不同生物各自合作、而且希望这些生物还能保持可以独立执行的 config 时，才伸手去碰生态瓶。

## 疑难排解

- **团队卡住、没人传消息**。 最常见原因：寄件方靠 `send_channel`，但 LLM 忘记调用。两种解：
 - 对确定性 pipeline 边加 `output_wiring:`，框架不会忘。
 - 条件式边必须留在频道的话，就加强寄件方 prompt 对该频道的提醒。
 在 ktui 或网页上打开那条频道，实时看流量。
- **生物没有对频道消息做出反应**。 确认 `listen` 有这个频道名字、`ChannelTrigger` 有注册 (在它的对话输入 `/channels` 会打印接线)。
- **Root 看不到生物在做什么**。 声明 `root:` 时会自动接好 `report_to_root` 频道，所以每只生物都已经能往那里回报。用程序生成的生物要确认在 root 的图里 (在别张图创建的，`connect()` 之前看不到)。不靠 `send_channel` 的 lifecycle ping，就把 `{to: root, with_content: false}` 加进 `output_wiring`。
- **接线目标没有收到内容**。 确认目标生物在同一个生态瓶、且正在跑。接线以生物名称 (或魔术字符串 `root`) 解析；不存在或停掉的目标会被 log 下来然后跳过。
- **生物很多的时候启动很慢**。 每只生物各自起自己的 LLM provider 与 trigger manager；启动时间大致随生物数线性增加。

## 延伸阅读

- [生物指南](creatures.md)：每一条生态瓶 entry 都是一只生物。
- [组合代数开发指南](composition.md)：只需要小回圈、不需要整个生态瓶的时候，Python 端的替代方案。
- [程序化使用指南](programmatic-usage.md)：`Terrarium` 引擎。
- [概念 / 生态瓶](../concepts/multi-agent/terrarium.md)：生态瓶为什么长这样。
