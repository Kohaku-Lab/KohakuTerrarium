---
title: 生态瓶
summary: 让好几只生物一起工作：用频道说话、把每一轮的输出接给下一只、让一只带领团队、运行中加人或换人。
tags:
 - guides
 - terrarium
 - multi-agent
---

# 生态瓶

这一页给想让好几只生物一起工作的人。

**生态瓶**是运行所有生物的引擎。只有一只生物时，它是一张只有一个点的图；一个团队则是用频道连起来的图。谁连着谁、频道里的话送给谁、每一轮的输出送到哪里、生物什么时候开始和结束、会话存在哪里，都由引擎管。引擎自己没有模型，也不思考，思考的是里面的生物。生物不需要知道自己在生态瓶里：它只知道自己听哪些频道、能在哪些频道说话。

`terrarium.yaml` 是一份**配方**，写着要有哪些生物、哪些频道、怎么连。引擎照着它把团队建起来。

先读概念：[生态瓶](../concepts/multi-agent/terrarium.md)、[特权生物](../concepts/multi-agent/privileged-node.md)、[会变动的图](../concepts/multi-agent/dynamic-graph.md)、[频道](../concepts/modules/channel.md)。

需要的零件都有了：频道、输出接线、运行中加人、从旁观察、向 root 回报，kt-biome 的三个生态瓶全部用上了。还在摸索的是怎么用最好，见下面的[现在到哪里了](#现在到哪里了)和 [ROADMAP](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/ROADMAP.md)。

## 让两只生物一起做

不需要写文件。在运行中的会话里：

- **直接跟正在聊的生物说**：“找第二只生物来检查你的工作。”它会加一只、把事情交代给它，再告诉你结果。你也可以指定要用哪一只。
- **自己加一只**：按 **生物** 旁的 **+**。再告诉其中一只另一只是来做什么的，它们可以写消息给对方。
- **让它们在同一个频道里说话**：按 **频道** 旁的 **+**，把两只都加进去。一只说的话另一只听得到，你也可以在里面说话。

想再次用这个团队开始，就在左栏的会话上点右键 → **保存这个团队…**：之后它会出现在 **新会话** → **一个团队**，
也在 Studio 里。也可以像下面那样写一份配方。两只大约用掉一只的两倍 Token：
分工不同时才值得，例如一只写、一只检查。

## 在哪里设置

| 要做的事 | 网页、桌面应用 | ktui | 命令行、文件 |
|---|---|---|---|
| 把一个团队写成配方 | | | 含有 `terrarium.yaml` 的文件夹 |
| 启动 | **新会话** → **一个团队** | | `kt run <recipe>`、`kt-ui <recipe>` |
| 在运行中的会话加入生物或频道 | 会话里 **生物** 或 **频道** 旁的 **+**；关系图 → **添加** | 关系图页（`alt+2`），或 `/spawn` | `kt run` 的 `--add`、`--channel` |
| 改变谁听得到谁 | 频道的成员；关系图 | 关系图页 | 配方里的 `channels` 与 `output_wiring` |
| 设置团队能长多大 | 设置 → **行为**；单只生物则在关系图里它的详细信息 | `ctrl+k` → **派生的生物** | `kt config spawn` |

## 设置结构

```yaml
terrarium:
  name: swe-team
  root:
    base_config: "@kt-biome/creatures/general"
    system_prompt_file: prompts/root.md    # 这个团队自己的分工说明，和生态瓶放在一起
  creatures:
    - name: swe
      base_config: "@kt-biome/creatures/swe"
      output_wiring: [reviewer]            # 一定会走的路：swe 每做完一轮 → reviewer
      channels:
        listen:   [tasks, feedback]
        can_send: [status]
    - name: reviewer
      base_config: "@kt-biome/creatures/swe"
      system_prompt_file: prompts/reviewer.md   # 审阅者的工作写在提示词里
      channels:
        listen:   [status]
        can_send: [feedback, results, status]  # 看情况：通过 → results，退回 → feedback
  channels:
    tasks:    "团队拉取的工作项"
    feedback: "送回作者的审阅备注"
    results:  "已通过的草稿"
    status:   "大家都看得到的进度"
```

- **`creatures`**：写法和单独的生物一样，一样可以继承。多了 `channels.listen`、`channels.can_send` 和选填的 `output_wiring`。
- **`channels`**：频道的名字，后面可以写一句说明。每个频道里的话，在听的生物全都会收到。
- **`output_wiring`**：这只生物每做完一轮，输出就自动送给这些对象。见[输出接线](#输出接线)。
- **`root`**：选填，和用户说话的那一只，它是特权生物，见下面。kt-biome 没有通用的 `root`，每个生态瓶有自己的 `prompts/root.md`。

字段参考：[配置参考](../reference/configuration.md)。

### 生物的输入

配方里的生物会用自己设置里的 `input`，所以 webhook 或聊天机器人可以叫醒整个团队。从终端读字的输入（`cli`、`tui`，或没有写）不会启动，因为一个终端没办法同时给整个团队用；你打的字给谁，由 `kt run` 决定（见 [命令行参考](../reference/cli.md)的 `--mode`）。在 Studio 或 `kt serve` 启动的会话，以及恢复的会话，不会运行这些输入，消息从连上的画面来。

生物自己带了输入，而你只想让它当团队的一员时，在配方里拿掉：

```yaml
creatures:
  - name: triage
    base_config: ./creatures/webhook_bot
    no_inherit: [input]
    input: { type: none }
```

<a id="recipe-只管图结构"></a>

## 配方只管图的结构

配方只写有哪些生物、哪些频道、怎么连，不写引擎的设置。所以配方里**没有任何[驱力](../concepts/multi-agent/drive.md)的字段**：不能打开或关掉它，不能选种类，也不能先创建几个。旧的配方照样能用。

驱力的设置是创建 `Terrarium(...)` 时的参数，和配方分开：

```python
from kohakuterrarium import Terrarium
from kohakuterrarium.terrarium.drive.config import (
    DriveRuntimeConfig,
    default_registrations,
)

# 驱力的设置给引擎；配方只加入生物、频道和接线。
# 引擎里的每只生物都会得到这些能力，配方创建的也是。
async with Terrarium(
    session_dir="runs/",
    drive_config=DriveRuntimeConfig(enabled=True),
    drive_registrations=default_registrations(),
) as engine:
    await engine.apply_recipe("@kt-biome/terrariums/swe_team")
    # ... 之后在这里用 service 创建驱力 ...
```

`from_recipe`、`resume` 和 `with_creature` 也接受同样的参数。同一份配方放进两个设置不同的引擎，能用的驱力可能不同。网页、TUI 和 `kt` 会从 [`drive-settings.yaml`](../reference/configuration.md)读这些设置，直接使用引擎时则不会。见[从 Python 使用驱力](programmatic-drive.md)。

<a id="自动建立的频道"></a>

## 自动多出来的频道

KT 一定会创建：

- 每只生物一条和它同名的频道，别人可以用 `send_channel` 单独找它。
- 有 `root` 时，再加一条 `report_to_root`：每只生物都能在那里说话，只有 root 在听。

这些不用自己写。

<a id="频道怎么接起来"></a>

## 频道怎么运作

生物在 `listen` 里的每个频道，KT 都会装上一个 `ChannelTrigger`，把每条消息带给它（[谁立刻读](#谁立刻读)）。系统提示词里会有一小段，写着它听哪些频道、能在哪些频道说话；特权生物能在图里所有频道说话。

每只生物都有 `send_channel` 工具，参数是 `channel` 与 `message`；`reply_to` 用来回答某一条消息，并引用它的开头。每条消息都带着一个短的 id。

## 在频道里说话

在网页上，频道就是一间聊天室。在会话左边的列表里，从 **频道** 底下选它。

- 你写的话，每只在听的生物都会收到。你的消息在右边。
- **@** 用来选一个名字写进消息。那只生物会立刻读，其他生物也会收到这条消息。`all` 是所有生物。
- 消息上的 **回复** 会引用那条消息。
- 聊天室旁边的成员列表显示谁在听、谁会写，也可以在那里修改。会话里的生物点击就能加入，**新建生物…** 会启动另一只，移出之后可以撤销。
- 新成员会收到之前还没有人回应的消息：最近 200 条里，没有人用**回复**回答、也没有点名别人的那些。点到它名字的，它立刻读；
  其余的取最后 20 条，和它的下一个回合一起读。更早的全部消息，它可以自己用 `group_channel` 读。
- 成员列表也可以只停下一只生物：**停下 …** 会结束它正在做的事，其他生物继续。
- 有生物在工作时，输入框旁边会有红色的停止键。它会一次停下全部生物，团队一直互相回话时也停得下来。它们在那之前互相说的话不会不见，等你下一条消息来时会一起读。

读到哪里会跟着会话一起保存：换一个页面、换成手机，或过几天再来，都从**新消息**那条线开始。首页上会话那一行会显示聊天室里最新的一条消息，以及有几条还没读。

想知道决定了什么，就打开成员列表：上面有**决定**，**在 #… 里找** 则可以用内容或写的人找消息，选一条就会跳到它在聊天室里的位置。生物可以在 `send_channel` 用 `decision` 标记自己的消息；你可以用**标记为决定**标记任何一条，也可以再取消。

在 ktui 里，频道是其中一个对话，用 `alt+↑` 与 `alt+↓` 切换过去；`/find` 会列出它的决定，也能找消息。见 [ktui](ktui.md)。

<a id="跑生态瓶"></a>

### 谁立刻读

写 `@名字`，那只生物就立刻读你的消息；`@all` 是所有生物。没有点名时，由正在对话的生物回答；
没有谁在对话，就全都读，每一只也会知道还有谁在读。要把事情交给某一只，就点它的名；不点名，
可能好几只同时动手。两条消息交错时，读的一方会知道对方写的时候还没读到自己的上一条。生物之间没点名的话，其他生物稍后一起读。消息下方的**稍后再读**列出它们：
按名字，或按整行让所有生物，现在就读。在 `kt ui` 里，选了消息按 `n`，或输入 `/now`，也一样。

什么时候读，频道的在成员那里设；单独一只生物的，在那里的**什么时候读...**；整个 KT 的在
设置 → **行为**。见[频道消息什么时候读](../reference/configuration.md#频道消息什么时候读)。

## 启动生态瓶

```bash
kt-ui @kt-biome/terrariums/swe_team
```

[ktui](ktui.md) 可以看到整个团队：每只生物、每条频道都是一个对话，用 `alt+↑` 与 `alt+↓` 切换。你在频道里写的话会以 `human` 的身份发出，没有 root 的团队就这样拿到第一件工作。关系图页（`alt+2`）可以看到谁听谁的。在网页上，用**新会话**启动团队。

`kt-ui` 和 `kt run` 后面可以写生物的地方，也都可以写配方：放着 `terrarium.yaml` 的文件夹、配方文件，或包里的配方。`kt run` 适合写在脚本里，或没有人看着的团队：

- `--mode ktui|tui|cli`：界面。不给 `--mode` 时，在终端里打的字会交给 root；如果有成员带触发器或启动提示（例如由聊天机器人或计时器叫醒的团队），就不需要终端
- `--llm <profile>`：每只生物都改用这个模型
- `--session <path>` / `--no-session`：存在哪里，或不存
- `--add <creature>` / `--channel <name>`：这一次多加几只生物或几条频道

`/channels` 会列出正在对话的生物听哪些频道、能在哪些频道说话。`--mode tui` 和 `--mode cli` 是比较旧的界面，见[在终端里用好几只生物](cli-multi-creature.md)。

<a id="特权节点root模式"></a>

## 带领团队的生物（`root:`）

配方里的 `root:` 会让一只生物成为[特权生物](../concepts/glossary.md#privileged-node--特权节点)。它也在团队里，但是：

- 听图里所有的频道。
- 收到 `report_to_root` 里的话，其他生物都能在那里回报。
- 能在图里所有频道说话，不必写 `can_send`。特权生物都是这样。
- 能用[组工具](../concepts/glossary.md#group-tools--组工具)管理整张图。其他成员有同样的工具，只能用在自己的团队上。
- 提示词里会有一段团队的现况：有哪些生物和频道、谁听谁说、输出接到哪里。团队有变化时会更新。
- 和用户说话的就是它。

想只和一只生物说话、由它分派工作时用 root；只在后台合作的团队不需要。

```yaml
terrarium:
  root:
    base_config: "@kt-biome/creatures/general"
    system_prompt_file: prompts/root.md   # 这个团队自己的分工说明
```

kt-biome 没有通用的 `root`。每个生态瓶有自己的 `root:` 和 `prompts/root.md`，所以提示词里可以直接写团员的名字（“写程序的事交给 `driver`”）。管理用的工具和团队的现况由 KT 自动加上。

为什么这样设计，见[概念：特权生物](../concepts/multi-agent/privileged-node.md)。

<a id="执行期热插拔"></a>

## 运行中加人、换人

root 可以用工具做，你也可以在程序里直接对引擎做：

```python
from kohakuterrarium import Terrarium

async with Terrarium() as engine:
    await engine.apply_recipe("@kt-biome/terrariums/swe_team")
    tester = await engine.add_creature(
        "@kt-biome/creatures/swe", name="tester",
    )
    # tester 一开始自己一张图，connect() 会把两张图合在一起。
    swe = engine["swe"]
    result = await engine.connect(swe, tester, channel="review")
    # result.delta_kind == "merge"
```

`connect()` 连起两张图时，会把它们合成一张：共用的东西合在一起，会话也合成一份（`parent_session_ids` 记着它从哪里来），新加入的生物开始听频道。`disconnect()` 让一只生物不再听到另一只，频道的其他听众照常听到。它可能把图分成两张，这时两边各有一份原来的对话。可以运行的例子：[`examples/code/terrarium_hotplug.py`](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/examples/code/terrarium_hotplug.py)。

合并后的会话保留用户取的名称。两边都没有或都有时，沿用 `into` 所指生物的会话名称；没有给 `into` 时，沿用生物较多的那个，再看哪个较早开始。

传话、接线和群组消息只会找同一张图里的对象。最好用生物的 ID；名称只有在图里没有重复时才可以用。对象不明确、已经不在，或在别的图里时，会被拒绝，也不会自动把两张图接起来；要接起来请先用 `connect()`。

生物自己也能做同样的事，用的是组工具：`group_add_node`、`group_remove_node`、`group_control_node`、`group_channel`、`group_wire`。一般生物改变自己的团队，特权生物改变整张图。团队能长多大有上限，见[特权生物](../concepts/multi-agent/privileged-node.md#团队可以长多大)。

新成员需要知道团队里某只生物已经知道的事时，就让那只生物[分化成两只](become-two.md)。

这样可以临时加一只专门做某件事的生物，不必重新启动。它马上就能听到频道里的话，提示词里也写着自己在团队里的位置。

<a id="观察模式-debug-用"></a>

## 从旁观察（调试用）

看频道不会拿走里面的话，该收到的生物照样收到。在程序里可以订阅引擎的事件，只留频道消息：

```python
from kohakuterrarium import EventFilter, EventKind

async def watch(engine):
    async for ev in engine.subscribe(EventFilter(kinds={EventKind.CHANNEL_MESSAGE})):
        print(f"[{ev.channel}] {ev.creature_id}: {ev.payload}")
```

在网页和 ktui 里，打开频道就看得到。

<a id="程序化生态瓶"></a>

## 在 Python 里使用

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

新的程序请用 `Terrarium`。

## 输出接线

用频道时，生物要**记得**调用 `send_channel`。有些事每次都一定要发生，例如 coder 写完，runner 就要运行它写的东西。这种时候用**输出接线**，不必靠生物记得。

在生物的设置里写好输出要送给谁。它每做完一轮，KT 就把输出送过去，对方会收到一个 `creature_output` 事件。

```yaml
# terrarium.yaml 的 creature 区块
- name: coder
  base_config: "@kt-biome/creatures/swe"
  output_wiring:
    - runner                              # 简写 = {to: runner, with_content: true}
    - { to: root, with_content: false }   # 只通知做完了，不带内容
  channels:
    listen: [reverts, team_chat]
    can_send: [team_chat]
```

所有字段见[配置文件参考](../reference/configuration.md#输出接线)。常用的有：

- **`to: <creature-name>`**：同一个生态瓶里的另一只生物。
- **`to: root`**：配方里 `root:` 写的那一只。用来通知它很方便，它不必听任何频道。
- **`with_content: false`**：不带内容，只告诉对方这一轮结束了。
- **`prompt` / `prompt_format`**：对方看到的文字可以自己写。

### 什么时候接线、什么时候用频道

这些情况用**输出接线**：

- 输出每次都送给同一个对象。
- 你想知道它做完了，但不想靠生物记得说。
- 工作是一条直线，或是每次都回到开头的循环。

这些情况用**频道**：

- 要看情况决定送给谁。例如审阅者通过或退回；接线不能分岔，频道可以。
- 说给大家听的话，例如进度和团队聊天。
- 好几只都会说、好几只都在听。

两种可以一起用。[`auto_research`](examples.md) 固定的步骤（ideator → coder → runner → analyzer）用接线，analyzer 决定留下还是丢掉，以及团队的进度，用频道。

<a id="接收端看到接线事件时会怎样"></a>

### 收到接线的输出时

对方正在忙的时候，会在下一次用完工具时读到；空闲的时候，会马上开始一轮。画面上看起来和一般的一轮一样。对方的插件可以在 `on_event` 里看到这个事件。

### 接成一圈的生物

两只互相接线的生物，每做完一轮就会叫醒对方。从第三圈开始，KT 会告诉收到的生物（也告诉你）这是一个圈、现在是第几圈。没有事要做的生物不写回答就结束这一轮，输出不会再传下去，圈就停了。什么都没做、只重复上一次的回答时也一样。你发下一条消息时会重新开始算。

<a id="如实定位"></a>

## 现在到哪里了

频道（生物自己决定说不说）和输出接线（每次自动送）已经够现在大多数的团队用。kt-biome 的生态瓶两种都用：固定的步骤用接线，要看情况的和团队聊天用频道。

还没有定下来的：画面上接线的事件看得没有频道清楚；接线不能分岔，要不要加上条件，想看实际使用再决定；只送最后的回答，还是连过程一起送，也是。这些都在 [ROADMAP](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/ROADMAP.md)。

如果一只生物自己就能把工作拆开，用**子代理**比较简单，多数“我只是想把上下文分开”的情况都是这样。真的需要不同的生物一起合作，而且每一只也要能单独运行时，再用生态瓶。

## 疑难排解

- **团队不动了，没有人说话。** 最常见的原因是该说话的生物忘了用 `send_channel`。有两个办法：
  - 每次都要送的，改用 `output_wiring:`，KT 不会忘。
  - 要看情况的，在它的提示词里把这条频道写清楚一点。在 ktui 或网页打开那条频道，看看实际发生了什么。
- **生物对频道里的话没有反应。** 看看 `listen` 里有没有这条频道。在它的对话输入 `/channels` 就看得到它听哪些。消息下方写着**稍后再读**时，它已经收到，会和接下来的一起读；写 `@名字` 就立刻读。
- **root 不知道其他生物在做什么。** 有 `root:` 时，每只生物都能在 `report_to_root` 回报。用程序加入的生物要在 root 的图里才行，在 `connect()` 之前它看不到。不想靠生物记得回报，就在 `output_wiring` 加上 `{to: root, with_content: false}`。
- **接线的对象没收到。** 看看它是不是在同一个生态瓶里、有没有在运行。找不到对象或对象停着时，会跳过，并在日志里写一行。
- **生物很多时启动很慢。** 每一只都要各自准备，所以时间随着数量增加。

## 延伸阅读

- [生物](creatures.md)：团队里的每一员都是一只生物。
- [组合](composition.md)：只要一个小流程、不需要整个生态瓶时，用 Python 写。
- [从 Python 使用](programmatic-usage.md)：`Terrarium` 引擎。
- [概念：生态瓶](../concepts/multi-agent/terrarium.md)：为什么长这样。
