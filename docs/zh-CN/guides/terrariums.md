---
title: 生态瓶
summary: 横向多 Agent：频道、输出转发、特权生物、热插拔和旁观。
tags:
 - guides
 - terrarium
 - multi-agent
---

# 生态瓶

想让几只生物配合干活？看这一页。

**生态瓶**是一个运行时引擎，进程里所有在运行的生物都住在里面。单独一个 Agent 就是只有一只生物的团队；多只生物的团队是一张用频道连起来的连通图。生命周期、共享频道、热插拔、输出转发，以及团队结构变化后随之而来的拓扑和记录管理，都归引擎管。引擎不调用模型，也没有推理循环，模型都在里面的生物身上。引擎决定的是结构上的事：哪些生物在同一个连通分量里、哪个频道触发器对哪个 Agent 触发、每一轮结束的输出送到哪里、哪份记录文件对应哪个团队。生物不知道自己身处生态瓶：它们按频道名收听、按频道名发言，是引擎让这些名字真正起作用。

`terrarium.yaml` 是一份**配方**：依次写“添加这些生物、声明这些频道、接上这些连接”，引擎照着执行。

先了解概念：[生态瓶](../concepts/multi-agent/terrarium.md)、[特权生物](../concepts/multi-agent/privileged-node.md)、[动态图](../concepts/multi-agent/dynamic-graph.md)、[频道](../concepts/modules/channel.md)。

我们把生态瓶看作横向多 Agent 的一个架构提案：几个部分能配合起来（输出转发、频道、热插拔、旁观，以及发给 root 的生命周期通知），kt-biome 的三个生态瓶也把它们从头到尾用了一遍。还在摸索的是惯用法，见下面的[现在做到哪一步了](#现在做到哪一步了)和 [ROADMAP](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/ROADMAP.md)。

<a id="让两只生物一起做"></a>

## 让两只生物一起干活

不用写任何文件。在一个运行中的对话里：

- **直接跟正在聊的生物说**：“找第二只生物来检查你的工作。” 它会添加一只，把任务交给它，再告诉你结果。也可以指定用哪一只。
- **自己加一只**：在对话里点 **生物** 旁边的 **+**。然后告诉其中一只，另一只是干什么的：它们能互相写消息。
- **让它们在一个房间里聊**：点 **频道** 旁边的 **+**，把两只都设为成员。一只在里面说的话另一只听得到，你也可以在里面说。

想反复用这样的团队开工，就在左栏里右键它的对话 → **保存这个团队…**：之后在 **新对话** → **一个团队** 里能选到它，Studio 里也有。或者照下面的写法写一份配方。两只生物大约花两倍的 Token：它们做的事不同时才值得，比如一只写、一只检查。

## 在哪里设置

| 要做什么 | 网页、桌面应用 | ktui | 命令行、文件 |
|---|---|---|---|
| 把团队写成配方 | | | 一个带 `terrarium.yaml` 的文件夹 |
| 启动团队 | **新对话** → **一个团队** | | `kt run <recipe>`、`kt ui <recipe>` |
| 给运行中的对话添加生物或频道 | 对话里 **生物** 或 **频道** 旁的 **+**；关系图 → **添加** | 关系图页（`alt+2`），或 `/spawn` | `kt run` 的 `--add`、`--channel` |
| 改谁听得到谁 | 频道的成员；关系图 | 关系图页 | 配方里的 `channels` 和 `output_wiring` |
| 设置团队能长多大 | 设置 → **行为**；单只生物在关系图里它的详情中 | `ctrl+k` → **帮手生物** | `kt config spawn` |

<a id="设置结构"></a>

## 配置长什么样

```yaml
terrarium:
  name: swe-team
  root:
    base_config: "@kt-biome/creatures/general"
    system_prompt_file: prompts/root.md    # team-specific delegation prompt, co-located with the terrarium
  creatures:
    - name: swe
      base_config: "@kt-biome/creatures/swe"
      output_wiring: [reviewer]            # deterministic edge: every swe turn → reviewer
      channels:
        listen:   [tasks, feedback]
        can_send: [status]
    - name: reviewer
      base_config: "@kt-biome/creatures/swe"
      system_prompt_file: prompts/reviewer.md   # reviewer role expressed as a prompt, not a dedicated creature
      channels:
        listen:   [status]
        can_send: [feedback, results, status]  # conditional: approve → results, revise → feedback
  channels:
    tasks:    "work items the team pulls from"
    feedback: "review notes routed back to the writer"
    results:  "approved drafts"
    status:   "broadcast status pings"
```

- **`creatures`**：继承和覆盖规则跟单独的生物一样。每只生物另外还有 `channels.listen` / `channels.can_send`，以及可选的 `output_wiring`。
- **`channels`**：按名字声明，可以带一句可选的说明。所有频道都是广播：每个收听者都收得到每一条。引擎这一层没有队列、也没有“取走即消费”的模式。
- **`output_wiring`**：每只生物一份目标列表，这只生物每轮结束的输出自动发给它们。见[输出转发](#输出转发)。
- **`root`**：可选，面向用户、被提升来管理团队的那只生物，见下文。kt-biome 不带单独的 `root` 生物，每个生态瓶自带自己的 `prompts/root.md`。

字段参考：[配置文件参考](../reference/configuration.md)。

### 生物的输入

配方里的生物用它配置里声明的 `input`（继承来的或自己写的都算），所以 webhook 或聊天机器人可以启动团队。读终端的输入（`cli`、`tui`，或没有声明）会被去掉：一个终端没法同时伺候整个团队，你打的字交给谁由 `kt run` 决定（见[命令行参考](../reference/cli.md)里的 `--mode`）。Studio 和 `kt serve` 启动的对话，以及继续的对话，不运行任何声明的输入，消息来自连上来的客户端。

想让一只自带输入的生物只当普通成员，就在配方里把输入拿掉：

```yaml
creatures:
  - name: triage
    base_config: ./creatures/webhook_bot
    no_inherit: [input]
    input: { type: none }
```

<a id="recipe-只管图结构"></a>

## 配方只描述团队结构

配方描述的是**结构**：有哪些生物、哪些频道、接了哪些连接。它从不携带运行时资源配置。尤其是，配方里**没有任何 [Drive](../concepts/multi-agent/drive.md) 字段**：没有运行时开关，没有注册项选择，也没有预置的 Drive 记录。现有的配方完全不知道 Drive，照样有效。

Drive 的运行时配置是 `Terrarium(...)` 构造函数的显式参数，套在“应用配方”这件事外面，不写在配方里面：

```python
from kohakuterrarium import Terrarium
from kohakuterrarium.terrarium.drive.config import (
    DriveRuntimeConfig,
    default_registrations,
)

# The engine is configured with its runtime capabilities; the recipe only
# adds creatures/channels/wiring. The already-configured engine injects its
# Drive capabilities into every creature the recipe creates.
async with Terrarium(
    session_dir="runs/",
    drive_config=DriveRuntimeConfig(enabled=True),
    drive_registrations=default_registrations(),
) as engine:
    await engine.apply_recipe("@kt-biome/terrariums/swe_team")
    # ... create Drive records explicitly here via the service ...
```

`from_recipe`、`resume` 和 `with_creature` 把同样的 Drive 参数原样传给构造函数，配方对象不变。所以同一份配方放到两个配置不同的引擎上，得到的 Drive 能力可能不一样。现成的产品（网页、TUI、`kt`）通过 Studio 从 [`drive-settings.yaml`](../reference/configuration.md#drive-设置-drive-settingsyaml) 解析这些参数；底层引擎从不读这个文件。见[从 Python 使用 Drive](programmatic-drive.md)。

<a id="自动建立的频道"></a>

## 自动创建的频道

运行时总会创建：

- 每只生物一个同名频道，别人可以用 `send_channel` 单独发消息给它。
- 设了 `root` 时，再加一个 `report_to_root` 频道：其他每只生物都能在里面发言，只有 root 收听。

这些不用你声明。

<a id="频道怎么接起来"></a>

## 频道是怎么接上的

对每只生物的每个 `listen:` 条目，运行时注册一个 `ChannelTrigger`，把每条消息带给这只生物（[谁马上读](#谁马上读)）。系统提示词里会多一小段拓扑说明，告诉生物它收听哪些频道、能往哪些频道发言；特权生物能发言的是团队里的每一个频道。

每只生物都有 `send_channel` 工具，参数是 `channel` 和 `message`；`reply_to` 用来回复某一条消息，并引用它的开头。为此每条消息都带着一个短 ID。

## 在频道里聊天

在网页上，频道就是一个聊天室。在对话左侧列表的 **频道** 下面点它。

- 你写的内容，每个在里面收听的生物都收得到。你的消息显示在右边。
- **@** 用来挑一个名字写进消息。那只生物马上读，其他生物也会收到这条消息。`all` 指所有生物。
- 消息上的 **回复** 会引用它。
- 聊天室旁边的成员列表显示谁在收听、谁能发言，也能在这里改。对话里的生物点一下就能加入，**新建生物…** 启动一只新的，移出操作可以撤销。
- 新成员会拿到还没处理完的早先消息：最近 200 条里，没人用 **回复** 回应过、也没有点名别人的那些。点到它名字的，它马上读；其余的最后 20 条随它下一轮一起送到。更早的消息它可以自己用 `group_channel` 读。
- 成员列表还能只停某一只生物：**停止 …** 结束它正在做的事，其他生物继续。
- 有生物在里面干活时，输入框旁边有个红色的停止按钮。它一次停掉全部，包括互相回话停不下来的团队。在那之前它们说过的话还在，会和你的下一条消息一起被读到。

读到哪里跟着对话一起保存：换一个页面、换手机，或隔天再来，都从 **新消息** 那条线开始。首页上这个对话那一行显示聊天室里最新的一条消息，以及有几条没读。

想找之前定下了什么，打开成员列表：上面是 **决定**，**在 #… 里找** 输入框可以按内容或发消息的人搜索。点一条就跳到它在聊天室里的位置。生物用 `send_channel` 里的 `decision` 给自己的消息打标记；你可以用 **标记为决定** 标任何一条消息，也能再取消。

在 ktui 里，频道是其中一个聊天：`alt+↑`、`alt+↓` 切过去，`/find` 列出它的决定、搜索它的消息。见[终端界面](ktui.md#同时用多只生物)。

<a id="谁立刻读"></a>

### 谁马上读

写 `@name`，那只生物马上读你的消息；`@all` 是所有生物。不点名时，由正在参与这场对话的生物回应；没有谁在对话里，就所有生物都读，而且每只都会被告知还有谁在读。要把活交给某一只，就点它的名：不点名的话，可能好几只一起上手。两条消息撞车时，每个读到的生物会得知：发送者发出时还没读到它上一条。生物之间不点名说的话，其他生物晚一点一起读。消息下面的 **稍后读** 列出这些生物：点某个名字，或点整行让它们全部现在就读。在 `kt ui` 里，选中一条消息按 `n`，或输入 `/now`，效果一样。

什么时候读，可以给频道设（在它的成员列表下面），可以给频道里的某一只生物单独设（**什么时候读…**），也可以给整个 KT 设（设置 → **行为**）。见[频道消息什么时候读](../reference/configuration.md#频道消息什么时候读)。

<a id="跑生态瓶"></a>

## 启动生态瓶

```bash
kt ui @kt-biome/terrariums/swe_team
```

[ktui](ktui.md) 显示整个团队：每只生物、每个频道都是一个聊天，用 `alt+↑`、`alt+↓` 依次切换。你在频道里写的内容以 `human` 的身份发出去：没有 root 的团队，第一个任务就这么交给它。关系图页（`alt+2`）显示谁在哪里发言、收听。在网页上启动团队，用 **新对话**。

凡是能填生物的地方，`kt ui` 和 `kt run` 都能填配方：带 `terrarium.yaml` 的文件夹、配方文件本身，或包引用。`kt run` 用于脚本和没人盯着的团队：

- `--mode ktui|tui|cli`：选界面。不给 `--mode` 时，你打的字交给 root，但只在终端里、并且没有任何成员带触发器或启动提示词时才这样；由 Discord 机器人或定时器唤醒的团队，没有终端也能运行。
- `--llm <profile>`：给每只生物换模型
- `--session <path>` / `--no-session`：保存记录，或不保存
- `--add <creature>` / `--channel <name>`：只在这次运行里，给配方的团队添加成员和频道

`/channels` 列出你正在聊的生物收听哪些频道、能往哪些发言。`--mode tui` 和 `--mode cli` 是较早的界面，见[较早的命令行界面（rich CLI）](cli-multi-creature.md)。

<a id="特权节点root模式"></a>

## 带领团队的特权生物（`root:`）

配方的 `root:` 关键字把团队里的一只生物提升为[特权生物](../concepts/glossary.md#privileged-node--特权生物)。它在团队内部管理团队，而不是从外面：

- 自动收听团队里的所有频道。
- 接收 `report_to_root` 频道，其他每只生物都接好了能在里面发言。
- 和每只特权生物一样，能在团队的任何频道发言，不用写 `can_send`。
- 能对整个团队使用[团队工具](../concepts/glossary.md#group-tools--团队工具)。其他成员有同样的工具，只能用在自己那支队伍上。
- 提示词里会自动多一段生成的团队现状：现在有哪些生物和频道、谁收听谁发言、输出转发给了谁；团队结构一变就更新。
- 在 TUI/CLI 模式下运行生态瓶时，面向用户的就是它。

想只跟一个对象对话，就用 root；无界面的协作流程可以不要。

```yaml
terrarium:
  root:
    base_config: "@kt-biome/creatures/general"
    system_prompt_file: prompts/root.md   # team-specific delegation prompt
```

kt-biome 不带通用的 `root` 生物。每个生态瓶自己写 `root:` 那一块，旁边放自己的 `prompts/root.md`：提示词和它指挥的团队放在一起，所以能直接点名团员（“写代码的事发给 `driver`”）。管理工具和团队现状由框架自动给。

设计理由见[概念：特权生物](../concepts/multi-agent/privileged-node.md)。

<a id="执行期热插拔"></a>

## 运行中增减生物

可以让 root 用工具做，也可以在代码里直接调引擎：

```python
from kohakuterrarium import Terrarium

async with Terrarium() as engine:
    await engine.apply_recipe("@kt-biome/terrariums/swe_team")
    tester = await engine.add_creature(
        "@kt-biome/creatures/swe", name="tester",
    )
    # tester lands in its own singleton graph; connect() merges it in.
    swe = engine["swe"]
    result = await engine.connect(swe, tester, channel="review")
    # result.delta_kind == "merge"
```

跨两个团队调用 `connect()`，会把两张图合并成一张：环境取并集，挂着的记录文件合成一份（`parent_session_ids` 记下来历），新的收听者被装上一个 `ChannelTrigger`。`disconnect()` 让一只生物不再听到另一只；频道上的其他收听者照样听得到。它可能把图重新拆成两半，两边各复制一份原来的记录。可运行的例子见 [`examples/code/terrarium_hotplug.py`](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/examples/code/terrarium_hotplug.py)。

合并后的对话沿用用户给其中一个起的名字。两个都没起名，或两个都起了名时，沿用你传给 `into` 的那只生物所在对话的名字；没传 `into`，就用更大的那个的名字，大小一样再用更早的那个。

接频道、群组消息、输出转发这类操作，只在调用者当前所在的逻辑团队里找目标。最好用运行时的生物 ID；显示名或配置名只有在这个团队里唯一时才接受；有歧义、已经过期、或属于别的团队的目标一律拒绝。这些操作从不顺手把不相连的团队合并起来：先用确切的两端调用 `connect()`。

团队里的生物也能做同样的改动，用团队工具：`group_add_node`、`group_remove_node`、`group_control_node`、`group_channel`、`group_wire`。普通生物用它们改自己那支队伍，特权生物改整个团队。团队能长多大有上限，见[特权生物](../concepts/multi-agent/privileged-node.md#团队可以长多大)。

新成员需要知道团队里某只生物已经知道的东西时，让那只生物[分化成两只](become-two.md)。

热插拔适合临时加一个专门干某件事的生物，不用重启。现有频道会认上新的收听者；新生物的系统提示词里带着它的频道拓扑。

<a id="观察模式-debug-用"></a>

## 调试时旁观

旁观一个频道不会拿走任何消息：每个收听者照样收得到每一条。代码里可以订阅引擎的事件流，过滤出频道消息：

```python
from kohakuterrarium import EventFilter, EventKind

async def watch(engine):
    async for ev in engine.subscribe(EventFilter(kinds={EventKind.CHANNEL_MESSAGE})):
        print(f"[{ev.channel}] {ev.creature_id}: {ev.payload}")
```

在网页和 ktui 里，打开频道本身就能实时看到消息。

<a id="程序化生态瓶"></a>

## 在代码里用生态瓶

```python
import asyncio
from kohakuterrarium import Terrarium

async def main():
    engine = await Terrarium.from_recipe("@kt-biome/terrariums/swe_team")
    try:
        # talk to a creature by id
        async for chunk in engine["swe"].chat("Fix the auth bug."):
            print(chunk, end="", flush=True)
    finally:
        await engine.shutdown()

asyncio.run(main())
```

更多用法（订阅事件、热插拔、单独的生物和配方并存）见[从 Python 使用](programmatic-usage.md)，以及 [`examples/code/`](https://github.com/Kohaku-Lab/KohakuTerrarium/tree/main/examples/code) 里能直接运行的脚本（`terrarium_recipe.py`、`terrarium_hotplug.py`）。

运行时引擎之上的管理工作（包、活跃对话的句柄、已保存记录的持久化、连接（attach）策略、编辑器流程），用 [`Studio`](studio.md)。

<a id="输出接线"></a>

## 输出转发

频道靠生物记得调用 `send_channel`。有些流水线上的连接是固定的（“coder 每次写完，runner 都该运行它写的东西”），框架为此提供另一种办法：**输出转发**（output wiring）。

生物在配置里写明每轮结束的输出该送到哪。每到一轮的边界，框架往每个目标的事件队列里放一个 `creature_output` `TriggerEvent`。不用 `send_channel`，没有 `ChannelTrigger`，中间不经过任何频道。

```yaml
# terrarium.yaml creature block
- name: coder
  base_config: "@kt-biome/creatures/swe"
  output_wiring:
    - runner                              # shorthand = {to: runner, with_content: true}
    - { to: root, with_content: false }   # lifecycle ping (metadata only)
  channels:
    listen: [reverts, team_chat]
    can_send: [team_chat]
```

条目的完整写法见[配置文件参考的输出转发一节](../reference/configuration.md#输出转发)。主要的属性：

- **`to: <creature-name>`** 指同一个生态瓶里的另一只生物。
- **`to: root`** 是一个特殊字符串，指向配方 `root:` 关键字指定的那只特权生物。适合发生命周期通知：即使 root 本来不在听任何频道，也看得到这个事件。
- **`with_content: false`** 送出的事件 `content` 为空，只带元数据，相当于一个“这一轮结束了”的信号。
- **`prompt` / `prompt_format`** 自定义接收方那边覆盖提示词的文字。

<a id="什么时候接线什么时候用频道"></a>

### 用转发还是用频道

这些情况用 **输出转发**：

- 连接是固定的：一只生物的输出总是进入下一步。
- 想看到生命周期，又不想要求生物自己调用 `send_channel` 配合。
- 流水线是一条直线（或者是棘轮式循环，回到起点依然是无条件的）。

这些情况留在 **频道**：

- 连接有条件。审阅者说通过还是修改，分析者说保留还是丢弃。转发不能分叉，频道可以。
- 内容是广播、进度、团队聊天：可有可无，很多生物在看。
- 想要群聊的形态：很多生物可以发言，谁都可以收听。

两种机制可以在同一个生态瓶里随意组合。[`auto_research`](examples.md) 用转发接棘轮那几步（ideator → coder → runner → analyzer），用频道做分析者“保留还是丢弃”的决定和团队聊天里的进度。

<a id="接收端看到接线事件时会怎样"></a>

### 收到转发时是什么样

事件进入目标生物的事件队列，走和其他触发器一样的路：忙着的接收方在手头这一步（一次模型回答连同它的工具调用）结束时收下，空闲的马上开一轮。TUI 里接收方的标签页照常显示随后这一轮（注入的提示词、模型输出的文字、工具）。接收方装的插件通过现成的 `on_event` hook 看到这个事件，没有新的插件 API。

<a id="接成一圈的生物"></a>

### 转发成一个圈

两只互相转发的生物，每次一轮结束都会叫醒对方。从第三圈起，事件会告诉接收方（也告诉你）这是一个圈、现在是第几圈。没事可做的生物不写任何回答就结束这一轮：什么都不会传下去，圈就停了。什么都没做、只把上一次的回答重复一遍，也一样。你的下一条消息让计数从头开始。

<a id="如实定位"></a>

## 现在做到哪一步了

今天的大多数团队，两种协作机制就够了：频道（工具加触发器，靠生物主动）和输出转发（框架层面，自动）。kt-biome 的生态瓶两样都用：固定的流水线连接用转发，条件分支和群聊用频道。

还在摸索的是惯用法。旁观面板和 TUI 里，转发事件的呈现比频道消息简单。条件分支还得靠频道，因为转发不能分叉；要不要加一个小小的 `when:` 过滤，我们想先用用看再说，不想凭空设计。内容模式（`last_round`、`all_rounds` 或摘要）对想把草稿推理一起带上的流水线可能有用，还不好说。所有待定问题见 [ROADMAP](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/ROADMAP.md)。

一个父级自己就能拆解任务时，优先用 **子代理**（一只生物内部的纵向委派）：大多数“我需要隔离上下文”的念头，用它解决更简单。确实需要不同的生物协作，并且希望每只生物作为独立配置还能单独拿去用时，再上生态瓶。

## 排查问题

- **团队卡住了，没有消息在走。** 最常见的原因：发送方指望 `send_channel`，模型却忘了调。两种修法：
  - 固定的流水线连接加 `output_wiring:`，框架不会忘。
  - 必须走频道的条件连接，在发送方的提示词里把“要往频道发言”写得更明确。在 ktui 或网页上打开这个频道，实时看消息。
- **生物对频道消息没反应。** 确认 `listen` 里有这个频道名，并且 `ChannelTrigger` 注册上了（在它的聊天里输入 `/channels`，会列出它收听哪些、能往哪些发言）。消息下面显示 **稍后读**，说明生物已经收到，会和后面的消息一起读；写 `@name` 让它马上读。
- **root 看不到其他生物在干什么。** 声明了 `root:` 就会自动接好 `report_to_root`，每只生物本来就能往里汇报。如果你是用代码创建的生物，确认它们在 root 的团队里（在别的团队里创建的，`connect()` 之前 root 看不见）。想要不依赖 `send_channel` 的生命周期通知，在 `output_wiring` 里加 `{to: root, with_content: false}`。
- **转发的目标什么都没收到。** 检查目标生物是否在同一个生态瓶里并且正在运行。转发按生物名（或特殊的 `root`）查找；不认识的或已停止的目标会记日志后跳过。
- **生物多时启动慢。** 每只生物都要启动自己的模型供应商和触发器管理器，启动时间大致随数量线性增长。

## 延伸阅读

- [做一只生物](creatures.md)：生态瓶里的每个条目都是一只生物。
- [组合代数](composition.md)：只需要一个小循环、不需要整个生态瓶时，用 Python 写的另一种办法。
- [从 Python 使用](programmatic-usage.md)：`Terrarium` 引擎。
- [概念：生态瓶](../concepts/multi-agent/terrarium.md)：生态瓶为什么长这样。
