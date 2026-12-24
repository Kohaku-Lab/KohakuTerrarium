---
title: 会话与恢复
summary: 生物为什么停了、对话存在哪里、怎么继续旧的会话、编辑和分支、搬到别处，以及太长时的压缩。
tags:
  - guides
  - session
  - persistence
---

# 会话

这一页说明对话怎么存、怎么继续，以及怎么备份。

一个会话存成一个 `.kohakutr` 文件，里面有对话、发生过的事、子代理的对话、频道里的话、记忆、后台任务的记录、可以恢复的触发器和设置。恢复时，KT 照这些记录把生物重新建起来。它不是把整个程序冻结起来，生物在外面做过的事（例如改过的文件）也不会还原。

概念入门：[历史与压缩](../concepts/modules/history-and-compaction.md)、
[会话与环境](../concepts/modules/session-and-environment.md)。

## 在哪里设置

| 要做的事 | 网页、桌面应用 | ktui | 命令行 |
|---|---|---|---|
| 继续旧的会话 | **历史** → 那个会话 → **恢复** | `/resume`，或启动画面（`kt-ui`） | `kt resume`、`kt resume --last` |
| 用说过的话找会话 | **历史**：在搜索里打一个词，或选月份、生物、项目；也可以用 Ctrl+K | | |
| 在一个会话里搜索 | **历史** → **查看** → **搜索** | | `kt search <session> <文字>` |
| 从中间在新的会话继续 | 回答下方的分支按钮，聊天中与 **历史** → **查看** 都有 | `/fork` | |
| 比较两个 | **历史** → **查看** → **对比** | | |
| 交给别人，或存成文件 | **历史** → 会话的菜单（`···`）→ **导出为会话文件**、**网页** 或 **Markdown** | `/export` | |
| 打开别人给你的 | **历史** → **打开会话文件** | | `kt resume <文件>` |
| 删除 | **历史** → 会话的菜单（`···`）→ **删除**；勾选那里的方框，会一并删除它的图片和视频 | 启动画面 | |
| 一次删除多个 | **历史** → **选择多个**；手机上在搜索旁边的面板里 | | |
| 把会话放在别的文件夹 | | | `KT_SESSION_DIR`，或这一次加 `--session <文件>` |
| 这一次不保存 | | | `--no-session` |
| 选择那一行摘要由谁撰写 | 设置 → **行为** → **高级** → **会话摘要** | | |

## 生物为什么停了

它的聊天最后会说明是哪一种：

| 你看到的 | 为什么停了 | 怎么办 |
|---|---|---|
| 它回答完了 | 这一轮结束了；没有工作时生物不会自己继续 | 再写给它，或给它一个一直做下去的 [驱力](goal.md) |
| 有按钮的问题 | 它[改东西前先询问](asking-before-changes.md)，或有事要问你 | 回答它 |
| “…再试一次”和时间 | 模型的服务没有回应 | [不必做什么，它会自己接着做](models-and-keys.md#模型没有回答时) |
| 红色的错误 | 模型拒绝了：密钥不对、额度用完、没有这个模型 | 修好或换一个模型，再发一次消息 |
| **已停止**和原因 | 到了[上限](cost.md#在上限停下来)，或它一直重复同一个调用而没有进展 | 写给它，说说换什么做法；或改掉上限 |
| 输入框上方有**继续** | 它还在做的时候 KT 结束了 | 按**继续**，或写给它 |
| 会话只在**历史**里 | 它被结束了，或 KT 关掉了 | **恢复** |

问 Gems 或管理 KT 的外面的 Agent，它们看到的是同样的原因。

## 关掉窗口以后

生物是在 KT 里工作，不是在窗口里。只要它所在的 KT 还在运行，它就会继续：

| 你关掉 | 生物会怎样 |
|---|---|
| KT 里的标签页、浏览器、手机上的页面 | 继续做。再打开 KT 就看得到它做了什么 |
| 已安装的桌面应用的窗口 | 跟着停下并存好。开了设置 → **桌面应用** → **在托盘中继续运行**，或里面住着 [Gems](gems.md) 时，会继续 |
| `kt app` 的窗口 | 跟着停下并存好，除非里面住着 Gems |
| 运行 `kt web` 的终端 | 停下并存好 |
| 运行过 `kt serve start` 的终端 | 继续做，直到 `kt serve stop` |
| ktui 或 `kt run` | 停下并存好。在 KT 服务器里运行的会留在那里继续 |
| VS Code | 继续做 |
| 电脑合上、进入睡眠 | 停在原地，电脑醒来后接着做。设置 → **桌面应用** → **保持电脑唤醒** 可以避免 |

同一个 KT 再次启动时，原本在运行的会话会自己回来，做到一半的生物会接着做完。其他的从 **历史** → **恢复** 打开。

## 删掉的会话救得回来吗

不行，删除后无法救回：KT 不留副本，也没有回收站，其他机器上的副本也会一起删除。还在的是：

- **它在你的文件夹里改过的东西。** 删除会话不会动到这些。
- **它的图片、视频和其他文件**，除非你勾选了一并删除：设置 → **文件** 里列得出来。
- **你先前另外留下的**：从中间在新的会话继续的那一个、导出的会话文件或网页，或整个 KT 文件夹的[备份](back-up-and-move.md)。

只是关掉的会话没有被删除，它在 **历史** 里。

## `.kohakutr` 文件

`.kohakutr` 是一个 SQLite 数据库。主要的表：

| 表 | 用途 |
|---|---|
| `meta` | 会话本身的数据、设置、团队的结构 |
| `state` | 每个 Agent 的记忆笔记、轮次计数、累计 Token 用量、可恢复触发器 |
| `events` | 发生过的每一件事，只会往后加：每一段文字、工具调用、触发、Token 用量 |
| `channels` | 每条频道里说过的话 |
| `subagents` | 子代理的对话 |
| `jobs` | 工具和子代理的工作记录 |
| `messages` | 对话的内容，切成小段，分支之间共用，所以恢复很快 |
| `conversation` | 每个 Agent 最新保存的对话由哪些消息组成 |
| `event_paths` | 每个事件所在的分支 |
| `turn_rollup` | 每一轮的 Token 与花费 |

图片和视频等文件放在旁边的 `<session>.artifacts/` 文件夹。要备份或搬走时，两个要一起带走。

### 损坏的会话文件

文件损坏的会话会连同名称留在每一份列表里，并说明文件已损坏。如果还有内容读得到，恢复它时会救回那些内容，损坏的文件保留在新文件旁边；如果什么都读不到，就无法打开。两种都可以在**历史**里原样下载（**下载文件**）和删除。最新的更改如果还在旁边的 `-wal` 文件里，下载的就是包含两者的 zip 文件；两个文件要放在一起。KohakuTerrarium 不会自行删除损坏的会话。

### 这台电脑说不的时候

磁盘满了、文件被杀毒软件或 OneDrive 之类的同步程序占用、文件夹是只读的、驱动器不在：KT 会在网页、ktui 和终端说出是哪个文件、为什么。

- **会话进行中**：对话里会有一行说它无法保存。KT 把内容留在内存，自己重试，全部写进文件后就拿掉那一行。在那之前关闭会话或 KT，最近的消息会写到 KT 自己的文件夹，或临时文件的文件夹；KT 下次启动或打开这个会话时会放回去。终端和 `kt serve stop` 会说出是哪个会话、放在哪个文件。两个地方都没有空间时才会丢失。
- **设置**：旧文件保持原样。文件能写入之后再保存一次。
- **新的会话**：文件建立不了就不会开始。让文件夹可以写入，或用 `KT_SESSION_DIR` 换一个。
- **工作文件夹不见了**：回答之前，对话里会有一行说明。生物会继续，但它的命令会失败，直到文件夹回来或你换一个。
- **电脑睡眠过**：醒来后这一轮会继续。如果某个命令的时限在睡眠中用完，生物会知道电脑睡眠过。
- **`kt run --task`** 会把这些消息打印在 stderr，不混进回答。

### 旧格式的会话

打开旧格式的会话并继续时，会在旁边写出新文件 `<name>.kohakutr-v4`，并在新文件上
继续。旧文件保持原样，所以两份文件会多占硬盘空间。很长的会话要花几秒转换，只有这一次。
在“历史”里查看旧会话、在里面搜索、从它分支，都不会改动它的文件。会话的搜索索引
是会话旁边 `.kt-search` 里单独的文件，可以删除：文字部分下次搜索时会重建，向量要用
`kt embedding` 重建，用付费的模型会再收一次费。KohakuTerrarium 2.x 会在旧
文件上继续，旧文件里是转换前的会话；在那里写下的内容，等新版打开或列出这个会话时，
会成为另一个会话。2.2 会拒绝旁边还有 `.kohakutr.v3` 文件的会话，请先把那个文件
移走。用新版创建的会话只能用新版打开。

“设置 > 文件”会显示会话占用的磁盘空间，以及其中旧文件、搜索索引和媒体各占多少；还会列出这些旧文件和它们占用的空间，并可以在那里删除。删除后 2.x 就无法再
打开这些会话，会话损坏时 KohakuTerrarium 也无法再用旧文件修复。旧文件后来又被写入过的
会话不在列表里。

有些旧版写出的文件，内容已经是新格式，只是没有标明。转换时会原样保留，不会再转一次。

如果一个文件里新旧两种内容混在一起，或有重复、无效的事件 ID，KT 会在创建新文件之前就拒绝转换，原来的文件不动。它不会猜，也不会自己去修以前转换过的文件。

<a id="压缩后的编辑与重新生成"></a>

### 压缩之后还能编辑吗

可以。压缩只改变之后送给模型的内容，发生过的事都还在文件里。编辑或重新生成时，KT 从那一条消息开一个新的分支；压缩时写的摘要，只有没受这次修改影响的才会再用。旧的分支都还在，可以切回去。KT 找不到你指的那一条时，会说明原因，不会改动对话。

<a id="多模态编辑重新生成与分支"></a>

### 有图片的消息、编辑和分支

编辑或重新生成时，原来的文字、图片和文件都会带着。重新生成用同样的内容；编辑则用你改过的内容开一个新的分支。在网页上只改文字时，附件会留着；拿掉或换掉附件，只影响新的分支。

回答和工具结果也照原样保存。切换分支或恢复时，不会再运行一次工具。每次生成的图片都是不同的文件，所以新的分支不会盖掉旧的图片。

直接贴进来的图片和文件，存的是当时的内容，之后改了工作文件夹里的文件也不会变。用路径指到的文件（`file://`）则相反，每次送给模型时才读，读到的是现在的内容。存下来不表示每个模型都看得懂那种文件。

生成的图片、视频和工具输出放在会话旁边的 `<session>.artifacts/`，分别在 `generated_images/`、`generated_videos/` 和 `tool_outputs/`。用 `--session`、`session=` 或 `Terrarium(session_dir=...)` 指定了别的地方时，它们也跟着放在那里，不受 `KT_SESSION_DIR` 影响。送给模型时才读这些文件，这一次用不到的图片不见了也没有关系。

生物用 `read` 看图片时，会把当时看到的图存下来。之后图片删掉或改掉，先前的结果不会变；再读一次才会看到新的。

有这些限制：

- 消息里有文字、图片、文件以外的东西时，网页上不能直接编辑。
- 消息里有好几段分开的文字时，可以重新运行，但不能合成一格来编辑。
- 生物正在忙、正在压缩，或后台任务还没做完时，不能切换分支、编辑、重新生成或倒回。平常写给它的话会排队等着。
- `/branch <turn> <branch_id>` 和 `/branch latest` 也算切换分支。选的分支会记住：下一句话接在那里，下次打开也是那里。用 `/clear` 清掉的内容不会回来。
- 恢复的是对话，不是文件和程序。请连同旁边的文件夹一起备份。需要的图片不见了时会直接说出来，不会悄悄略过；网络上的图片则不保证还在。
- 换成别家的模型时，图片能不能继续看，要看那个模型。

<a id="稳定多模态历史与压缩checkpoint"></a>

### 图片和压缩

编辑压缩之后的部分时，摘要可以继续用。编辑已经被写进摘要的部分时，KT 会用原来的对话重新准备内容，不用那份摘要。回到旧的分支时，用的是那个分支自己的内容和图片。这些都不会重新运行工具，也不会重新写摘要。

写摘要的模型只看文字，不看图片。已经写进摘要的图片之后不会再送给模型，但仍然留在文件里，看得到。

太长的工具输出，送给模型时可能只剩一部分；从原来的对话重新准备时，可能又看得到全部，这是正常的。这一次不需要的图片不见了不会影响你继续聊；需要的不见了则会直接说出来。

<a id="从干净的文字-checkpoint-直接继续"></a>

### 最快的恢复

只有一只生物、全是文字、正常结束并关好的会话，恢复时可以直接接着最后的对话，不必重读历史。工具不会再运行。

其他的都走一般的恢复，例如压缩过、有图片、有插件、有触发器、用到 MCP 服务器、是一个团队，或由较旧的版本写的。结果一样，只是慢一点。

能不能走这条路，由 KT 在关闭时写下的一小笔记录决定。之后只要有新的内容、改过历史，或打开来写过，这笔记录就不再使用，下一次走一般的恢复。只检视不会影响它。

这条路不读历史的**内容**，但打开文件本身仍可能要花时间，也不会让历史显示得更快。新旧版本轮流写同一个文件时，不保证能用。

## 会话放在哪

```
~/.kohakuterrarium/sessions/<name>.kohakutr
```

`<name>` 由 KT 生成，例如 `graph_1a2b3c4d5e6f_7a8b9c0d`，不代表内容：要找会话就用标题。`kt run` 与 `kt resume` 结束时会打印这个名称。`KT_SESSION_DIR` 会统一调整 CLI、Studio 和 web API 的根目录；单次运行显式指定的 `--session <path>` 优先级更高。生成媒体存放在所属运行的会话文件旁，包括自定义 `session=` 路径或 `Terrarium(session_dir=...)` 指定的目录；两者不同时，不会改存到全局 `KT_SESSION_DIR` 下。目录名称固定为：供应商生成图片使用 `generated_images/`，视频使用 `generated_videos/`，普通工具的二进制输出仍使用 `tool_outputs/`。删除会话不会删除其产物，除非你选择删除：确认框里有一个针对图片、视频和其他文件的选项，默认不勾选，并显示数量和大小。即使勾选，如果另一个已保存的会话可能还要显示它们（分叉、合并或拆分出的会话，或同一团队的会话），产物仍会保留。会话的珍珠会随会话一起删除；分叉保有自己的珍珠。留在运行 KT 的电脑上的文件，连同大小列在“设置 → **文件**”，可以在那里删除：单个会话的文件直接删除，全部删除前会先询问。用 `--no-session` 可以关闭会话持久化。

什么都没发生的 `kt run` 不会留下会话文件。只要有过一轮、频道里有消息、有 Drive、取了名称、改动过图，或还有消息在等待，文件就会保留。用 `--session <path>` 指定的文件一律保留，无法读取的文件也是。

已发送但还没进入任何轮次的消息，在恢复会话后会标示为**未发送**，停在输入框上方。网页与 ktui 可以在那里发送或收回它；`--mode cli` 与 `--mode tui` 会在开始时用一行说明：`/unsent` 列出这些消息，`/unsent send` 发送，`/unsent drop` 丢弃。

<a id="运行时存储边界"></a>

### 运行中不要动它的文件

KT 运行时，请不要删除、改名或移动放会话的文件夹和它的上层，用网页的文件管理、编辑器或命令都一样。KT 不会阻止你，但结果无法保证。

也不要直接修改或删除 `.kohakutr` 和旁边的 `-wal`、`-shm`。要删除、分支或转换，请用 KT 的功能。其他文件随你改。

下面说的读取方式，只照顾同一台电脑、同一个程序里的情况，管不到其他程序。

<a id="从源码-checkout-检查离线会话"></a>

### 用脚本检查一个没有在运行的会话

在原始码的文件夹里运行：

```bash
python scripts/inspect_session.py /path/to/saved.kohakutr
python scripts/inspect_session.py /path/to/saved.kohakutr --all --search "query"
```

这个脚本只读，不改变会话的状态和最近使用的时间，结束或中断时都会关好文件。KT 正在用那个文件时，它会等或拒绝打开。

SQLite 打开文件时本身仍可能动到一些字节，所以请只对没有在运行的会话使用，不要和另一个正在写它的程序一起用。

摘要只数笔数，不读内容；要看详细数据或搜索时才读。很旧的文件没有存下笔数，打开时会慢一点。

<a id="已保存-conversation-的统计按需加载"></a>

### 检视对话时不计算统计

在检视器打开**对话**时，只加载对话，不计算统计。`viewer_agents` 只列出这一个文件里的 Agent；`targets` 是可以打开的对话和频道。

切到追踪、概览或花费时才计算，同一次刷新只算一次。看运行中会话的检查器时，统计会一直更新。

## 持久化哪些东西

每一轮 KohakuTerrarium 会记下：

- **对话**：完整的消息，包括工具调用、图片和文件。分段存放，分支之间共用。
- **发生过的事**：每段文字、每次工具调用、子代理的输出、触发、频道消息、压缩、中断和错误。要查当时发生什么，以这里为准。
- **子代理的对话**：事后可以看它做了什么。
- **记忆和频道里的话**。
- **工作记录**：运行很久的工具和子代理的输出。
- **可以恢复的触发器**：类上写了 `resumable: True` 的，恢复时会再装上。
- **设置**：当时用的完整设置。之后改了文件，旧的会话还是照原来的恢复。
- **文件**：生成的图片等，在旁边的 `<session>.artifacts/`。

## 恢复

<a id="web-恢复预检的元数据读取"></a>

### 网页恢复之前的检查

`POST /api/sessions/{name}/resume/preflight` 先看看能不能恢复，只读不写，读完马上放开文件，不需要任何设置。

它会尽量快，但出错时一定会说：

- 文件正被使用时，改成先复制一份再读，可能要等一下。
- 开始读之后出错，会直接回报，不会再用复制的方式重试：HTTP 500，`detail.code = session_metadata_read_failed`。
- 不确定文件是否已经放开时，同一个程序里对它的使用会一直被拦下：HTTP 503，`detail.code = session_metadata_resource_unavailable`。这时重试没有用，请停止相关的工作，正常关闭再重新启动 KT。
- 文件已经放开之后才出的错，不会影响这个文件。

这只用在这台电脑上的检查，不包括其他机器、检视历史和真正的恢复。[运行中不要动它的文件](#运行中不要动它的文件)在这里同样适用。

<a id="cli-恢复"></a>

### 在命令行恢复

```bash
kt resume --last            # 最近的会话
kt resume                   # 最近 10 个；按 Enter 选最新的
kt resume 购物清单         # 用标题，或标题的一部分
kt resume graph_1a2b        # 用文件名，或文件名的一部分
kt resume "retry timeout"   # 没有符合的名称时，用你在里面说过的话
kt resume ~/backup/run.kohakutr
```

[工作节点](laboratory.md)上的会话会通过这台电脑上运行中的 KT 在那个工作节点上继续；列表会写出它的机器。加上 `--here` 就在这台电脑上继续。

所有生物、频道和接线会一起回来。没有写 `--mode` 时，在 ktui 里打开。

可以用的选项和 `kt run` 一样：`--mode`（`cli`、`plain`、`tui`、`ktui`）、`--llm`、`--log-level`、`--log-stderr`。`--pwd <dir>` 改在另一个文件夹工作；原来的文件夹不见又没有 `--pwd` 时，`kt resume` 会询问。`--missing-images` 决定怎么处理[不见的图片](#疑难排解)。

两个会话合并之后，恢复旧的那一个，会打开合并后的会话和最新的对话。它已经在运行时，直接给你那一个，请求里写的别的文件夹或模型不会有作用，要改请在它里面改。检视历史和创建分支时，用的还是你选的那个文件。找不到合并后的文件，或不确定是哪一个时，会停下并说明，这时请自己选现在的会话。备份合并过的会话时，后来的文件也要一起留着。

程序化恢复是同一套 (见[在 Python 里使用会话](#从-python-操作会话))：

<!-- kt-docs: not run: needs two saved sessions -->
```python
from kohakuterrarium import Terrarium

# 从已保存的会话开一个新引擎...
engine = await Terrarium.resume("runs/swe_20240101.kohakutr", pwd="/work", llm=None)

# ...或接进一个已经在跑其他图的引擎。
graph_id = await engine.adopt_session("runs/other.kohakutr")
```

两种都可以给路径或 `SessionStore`。`llm=` 可以不写；写了就用这个模型，盖过先前用 `/model` 选的。一个团队里每只生物各记着自己的工作文件夹，恢复之前会先检查都还在不在。有不在的，要给新的文件夹、改成只检视，或取消；KT 不会自己换成别的文件夹。

`workspace_overrides={"creature-id": "/new/path"}` 只换掉写出来的生物。好几只共用同一个不见的文件夹时，用检查返回的 `gap_id` 可以一次换掉。`pwd=` 则让全部的生物都用同一个文件夹，不能和 `workspace_overrides` 一起用。

换过的文件夹会存下来，之后都用新的。如果存的时候失败，会改回原来的；连改回来都没有完全成功时，会记成 `partial_dirty`，在修好之前不能再恢复。在其他机器上的生物，由那台机器检查文件夹，而且全部检查完才开始。不同机器上有同样的生物 ID 时，可以加上成员的会话 ID 来区分。

文件在、却不能恢复时（不认得的类型、少了设置的路径、文件夹没有解决），会抛出说明原因的异常。

恢复做的事：

1. 读取会话的图：有哪些生物、各自运行用的配置、频道与接线。
2. 照着它重建生物，挂上同一个 `SessionStore`。
3. 放回对话、记忆、频道与触发器的状态。
4. 启动控制器；先前说过的都在上下文里。

会话沿用自己的配置。改了生物的 `config.yaml`、提示词或 `terrarium.yaml`，之后新开的会话会用到，已保存的不会。在会话里切换的东西（模型、插件、工具）会跟着它保存。

### 恢复后的 id

生物 id 在一个引擎里唯一，名称则不必。用同一份配方启动的两个团队都有名为
`coder` 的生物，id 分别是 `coder` 和 `coder_2`。恢复的生物按顺序取得：

1. 保存时的 id，只要没有运行中的生物在用；
2. 否则取它以前运行时用过、现在空闲的 id；
3. 否则取按名称编号的新 id（`coder_3`）。

会话会以当前的 id 保存，所以关闭后再恢复仍是同样的 id，即使不带编号的 id
已经空闲。Drive、输出接线、父子关系和频道连接都跟随生物到新 id，历史仍记在
它的名称下。

在自己的会话里，用名称或以前的 id 仍能找到该生物。在会话之外，id 只表示正在
使用它的那只生物。图 id 同理：空闲时保留，被占用时更换，因此分叉或副本可以与
来源同时打开。

<a id="web-ui-中的开放会话"></a>

## 网页左侧的“运行中”

左侧的**运行中**只列出正在运行的会话。每个会话是这三种之一：

- **运行中：**出现在左侧。
- **休眠：**没有在运行，也没有结束。在**历史**里可以打开。
- **已结束：**你按了结束。在**历史**里还能检视。

关掉聊天或检查器的标签页，只是不看了，会话会继续。生物停了或断开之后，下次更新列表时会消失。**历史**里的**检视**只是看，**恢复**才会重新启动。

每个会话有一个不变的 `conversation_id`，重新启动、恢复、移动或改文件名都不会多出一笔。`GET /api/sessions/open` 用它把运行中的和存下的合在一起，运行中的在前；网页只显示 `is_live: true` 的。有账号时，每个人只看得到自己的。

一般的停止会变成休眠，按**结束**才算结束，都记在文件里，其他机器上的也一样。很旧的会话没有这个记录，但在历史里还是找得到。

两个浏览器同时恢复同一个会话时，只会恢复一次；其中一个取消了，不影响另一个。跨好几台机器的团队要全部成功才算恢复：有一个失败，就把其他的停下、还原，并告诉你原因，不会留下半个团队。

<a id="在-studio-中找到已保存的会话"></a>

## 在网页上找会话

**历史**里先写生态瓶或主要生物的名称，下面是标题。

列表里显示的是你最后说的那句话，不是 AI 写的摘要。

在那个页面可以搜索、选择项目、月份或生物，并按最近使用、最新创建排序，搜索时还能按**最匹配**排序。搜索涵盖所有已保存的会话，不只是画面上的：标题、摘要、文件夹、生物，以及你和生物说过的话。工具返回的内容，用会话里面的搜索来找。因为说过的话而找到的行会显示那个地方，**查看** 会直接打开到那里。更新后的第一次搜索会把所有会话说过的话读一遍：页面先显示已找到的，并说明还剩几个。

## 从中间继续

回答下方的分支按钮，会把会话到那个回答为止的内容复制成新的会话并打开它。原来的那个保持不变。新的会话带有到那里为止的文件、轮次与 token 数。**查看** → **对比** 可以对照两者，旁边的 **会话树** 显示谁从谁而来。在别的机器上的会话，以及 Gems 自己住的会话，没有这个按钮。

## 项目

项目就是一个工作文件夹。侧边栏的**项目**把它们列出来，下面是各自运行中和已保存的会话，
一个仓库的历史集中在一处。**历史**页列出所有会话，最近用过的在前；**按项目分组**会改成按项目排列，
筛选器则只显示一个项目。

- 每个不同的会话文件夹 (`pwd`) 都是一个**发现的**项目，不额外存储。位于已知项目
  文件夹的子文件夹中的会话属于该项目；项目嵌套时，最深的那个优先。
- **添加文件夹**、改名、置顶或隐藏会让它成为**已存的**项目。已存项目保存在配置目录的
  `projects.json`（开启多用户认证时每个用户一份 `users/<id>/projects.json`）。
- 同名的项目旁边会显示上层文件夹，例如 **src** 旁边是 *shop* 或 *blog*。
- **忘记**只删除已存记录。会话保留；仍有会话的文件夹会再次以发现的项目出现。
- **顺序：**置顶的在前，接着是最近用过的。把项目拖到你要的位置；之后新的项目会排在最前面。
  项目里的会话也可以这样拖。
- **把会话移到另一个项目：**拖过去就好，它的生物从此在那个文件夹工作。运行中的会等这一轮
  结束才移动。其他机器上的、有[外部生物](external-creatures.md)的、生物在不同文件夹的，以及
  沙箱锁住文件夹的会话不能移动。
- 没有文件夹的会话（较旧的会话、各生物使用不同文件夹的生态瓶）列为**未归类**。

其他机器上的文件夹，就算路径一样，也是另一个项目。用 API 的话，见 [HTTP API：项目](../reference/http.md#项目-projects)。

## HTTP 历史分页

历史端点每次返回一页，`limit` 默认与上限都是 400 笔记录。请把 `history_page` 和记录一起保存；一次响应不是完整的日志。页面不含 `plugin_hook_timing` 记录，追踪查看器用的 `GET /api/sessions/{session_name}/events` 会返回它们。一笔记录汇总一整轮的调用：`hooks` 按插件与 hook 列出 `count`、`total_ms` 和 `longest_ms`；被拦下的调用单独成一笔。

- 运行中的生物：`GET /api/sessions/{session_id}/creatures/{creature_id}/history`。
- 已保存的目标：`GET /api/sessions/{session_name}/history/{target}`。
- `stream=events`（默认）在 `events` 返回实际的事件列表；`stream=snapshot` 在 `messages` 返回对话消息列表。频道返回 `stream=channel`，记录放在 `messages`。

已保存会话的 metadata 与可用目标列表来自 `GET /api/sessions/{session_name}/history`；目标页不含旧式的 `meta` 字段。

第一次不带游标。要读较旧的记录，把最旧那一页的 `before` 送回；要追上新的记录，把最新那一页的 `after` 送回。接续时附上返回的 `history_id` 与 `stream`。游标是不透明的，必须做 URL 编码，不要解析，也不要换成数字的事件 ID。不要同时送 `before` 与 `after`。各方向在 `has_older` 或 `has_newer` 为 true 时继续。`reset_required` 为 true 时，丢掉那个 stream 已缓存的范围，不带游标与 history ID 重新开始。

`paged=false` 与不是正数的 limit（包括 `limit=0`）返回 HTTP 400。运行中的端点也拒绝 `since_event_id`；请用不透明的 `after` 游标。只有快照的会话，即使第一页要求的是事件，也可能返回 `stream=snapshot`；请一律检查响应的 stream。

每个事件都在 `parent_branch_path` 写出先前每一轮的分支，所以在长的会话里，路径比事件还大。`shared_paths=true` 时，一页把每条路径只在 `history_page.branch_paths` 送一次，事件用 `parent_branch_path_ref` 以位置指出自己的路径。一个条目是 `[kept, added]`：前一个条目的前 `kept` 对，接着 `added`。页面因字节上限而结束时，这样也能放进更多事件。

刷新同一段历史的最新处时，保留先前加载的页面。只读到一部分时，算出的令牌总数也只是一部分。很大的记录可能是带有 `_history_truncated` 与 `_history_detail` 的预览；向运行中生物端点的 `history/detail`，或已保存历史端点的 `{target}/detail`，发出 `stream`、`history_id` 与 `ref=_history_detail`，就能展开一笔。要离线检视全部，用下面的 `SessionReader`。

<a id="中断与恢复工作流"></a>

## 中途离开，之后再继续

```bash
kt-ui @kt-biome/creatures/swe
# 工作中... 输入 /exit，或在没有东西运行时按两次 Ctrl+C
# 之后：
kt resume --last
```

在 [ktui](ktui.md) 里，按两次 Esc 会停止正在运行的这一轮，按一次 Ctrl+C 也会。离开时会保存会话，并打印恢复它的命令。被强制结束（SIGKILL）时会跳过最后一次保存，但事件是发生时就写入的，几乎都已经在磁盘上。

## 复制或归档会话

整个 KT，包括项目、Gems 和设置：[备份与搬家](back-up-and-move.md)。

会话菜单里的 **导出为会话文件** 会给你一个以标题命名的文件：`.kohakutr`，有图片或其他文件时则是连同它们的 zip。里面是整个会话，也包括工具返回的内容。拿到的人用 **打开会话文件** 打开，就能阅读、搜索并接着做。网页只供阅读，任何浏览器都能打开。

```bash
# Backup
cp ~/.kohakuterrarium/sessions/graph_1a2b3c4d5e6f_7a8b9c0d.kohakutr* ~/backups/   # with its Drives (.drives)
cp -r ~/.kohakuterrarium/sessions/graph_1a2b3c4d5e6f_7a8b9c0d.artifacts ~/backups/   # if present

# Resume from a moved location
kt resume ~/backups/graph_1a2b3c4d5e6f_7a8b9c0d.kohakutr
```

不想恢复、只想看看，就用 `SessionReader`（见下）：它以只读方式
打开文件，查看永远不会碰 `status` 或 `last_active`。

<a id="在-python-里使用会话"></a>

### 会话里的密钥和密码

会话文件不保存生物的密钥，所以可以放心复制、导出或附在问题报告里。生物的设置里如果有密钥、密码、带登录信息的网址，或 MCP server 的 `env`、`headers` 的值，文件里写的是 `[kept out of this file]`。重新打开会话时：

- 生物的配置文件里有的值，从那里读取，以现在的内容为准；
- 其他的值，例如由程序或网页给的，从保存会话的那台电脑的[密钥存储](models-and-keys.md)取回。

两处都没有的电脑上，会话照样能打开。生物会在没有这个值的情况下工作，对话里有一行写出是哪个值、该在哪里填：配置文件、用那一行里的名称执行 `kt config key set`，或插件的选项。

更早的 KT 保存的文件里可能还有这些值。KT 的所有画面和导出都不会带出它们；KT 打开会话继续使用时，会把文件本身清理干净。旧格式留下的原文件，以及在那之前自己复制的文件，里面仍然有这些值。你或生物写在对话里的内容不会被改动。

## 从 Python 操作会话

### 创建会话：引擎持有的持久化

让引擎帮你存就好，只要一个参数：

```python
from kohakuterrarium import Terrarium

# Autosession：每张图在 session_dir 得到一个文件。单独加入的生物以自己的 id 命名，
# 配方、合并与分割的图以图命名。
engine = Terrarium(session_dir="runs/")

# Per-creature control via session=:
c = await engine.add_creature(
    "@kt-biome/creatures/general",
    session="runs/student-42.kohakutr",   # mint the store at this exact path
)
# session=True   -> mint in the default session dir
# session=False  -> no persistence, even under autosession
# session=<SessionStore> -> attach an existing store as-is
# session=None (default) -> follow the engine (autosession / graph store / off)

# Recipes: one terrarium-typed store for the whole graph.
await engine.apply_recipe("@kt-biome/terrariums/swe_team", session="runs/team.kohakutr")
```

`await engine.shutdown()`（或离开 `async with` 块）会关闭引擎创建的
所有存储，文件不再卡在 `status: "running"`。

### 恢复

- `await Terrarium.resume(store_or_path, *, pwd=None, llm=None, io="none", ...)`：
  建一个新引擎并接入已保存的会话。
- `await engine.adopt_session(store_or_path, *, pwd=None, llm=None, io="none", ...)`：
  恢复进运行中的引擎；返回新的 `graph_id`。

两者也接受 `workspace_overrides` 与 `missing_images`，见 [Python API](../reference/python.md#terrarium-引擎)。

恢复会把整个团队建回来，每只生物用自己的工作文件夹，不会改变你的程序的目前文件夹。文件夹不见时怎么换，见[在命令行恢复](#在命令行恢复)。

文件存不下 Python 对象。如果生物的模型、工具或插件是以对象传入的（`llm=provider`、`tools=[...]`），重新打开后会用它设置里的模型，也没有那些工具和插件；`NotRestoredWarning` 会说明少了什么。在 `resume` 传入 `llm=` 可以重新给所有生物一个模型，其他的用 `creature.agent.add_tool(...)` 和 `await creature.agent.add_plugin(...)` 加回来。

以对象传入模型的生物，凡是设置里没有另外指定模型的地方都用这个对象：它自己的轮次、压缩、会话标题、子代理，以及它在同一台机器上启动的生物。对象没办法送到另一台机器；在那里启动的生物会用那台机器的默认模型，`group_add_node` 的结果会说明这一点。

用 Python 创建、由较早版本保存的团队，文件里可能只有第一只生物的设置。其他生物会保留对话和最后的系统提示词，并使用默认的模型和工具。

### 读取：`SessionReader`

`SessionReader` 用来读 `.kohakutr` 文件。它只读，不会改变最近使用的时间和 `status`：

```python
from kohakuterrarium import SessionReader

with SessionReader("runs/student-42.kohakutr") as r:
    print(r.meta["status"], r.agents)

    for turn in r.turns():               # 当前分支的回合，重新组好
        tools = [tc["name"] for tc in turn.tool_calls]
        print(f"[{turn.source}] {turn.user_text!r} -> "
              f"{turn.assistant_text[:60]!r} tools={tools}")

    events = r.events()                  # 原始的、只追加的记录
    convo = r.conversation()             # 最后的快照（消息 dict）
    chan = r.channel_messages("tasks")   # 一个频道的历史

    r.index()                            # 先建一个 FTS 索引，再：
    hits = r.search("score.json", k=5)
```

`turns()` 给你现在这个分支，和画面上看到的一样，重新生成或编辑之前的不在里面。`search()` 要先建好索引才有结果（`kt embedding`，或 `reader.index()` 临时建一个）。

要写入时才用 `SessionStore(path)`。只是列出或检视，请用 `SessionReader` 或 `SessionStore.open_readonly(path)`：一般的打开再关闭会改变最近使用的时间，顺序就乱了。

## 压缩

对话快要放不下时，KT 会把前面的部分写成摘要。每只生物可以自己设置：

```yaml
compact:
  enabled: true
  threshold: 0.8              # compact when context hits 80% of window
  target: 0.5                 # aim for 50% after compaction
  keep_recent_turns: 5        # always preserve the last N turns verbatim
  compact_model: openai/gpt-6-luna  # cheaper model for the summarization pass
```

压缩在后台进行，生物照常工作，摘要写好了再换过去（见[历史与压缩](../concepts/modules/history-and-compaction.md)）。

写摘要要付那个模型的完整输入价格，所以可以为所有生物另选一个便宜的模型：设置 → **模型** → **压缩用的模型**，或 ktui 的设置页上的同一项。试过的例子是 DeepSeek V4.1 Flash (preset `openrouter/deepseek-v4.1-flash-1214`，不是较贵的 `openrouter/deepseek-v4.1-flash`)：在三段长对话的小规模试验里，靠它的摘要继续工作，和靠 Claude Sonnet 5.6 的摘要一样顺利，每次花 0.003 到 0.014 美元、一到三分钟。从下一次压缩起生效，运行中的生物与 worker 机器上的也一样。生物自己的 `compact_model` 优先；在那里写 `inherit` 表示用生物自己的模型。选定的模型失败时，由生物自己的模型撰写摘要，聊天里那一行会写出两者。它的窗口比生物的小也没关系：文字会分段摘要。

手动压缩：

```
/compact
```

在终端的输入框里就能用。要把很长的对话交给别人，或留到下次之前，先压缩一下很有用。

## 列表与搜索会话

会话文件夹里有一个 `.kt-index.kvault`，网页的列表和 `GET /api/sessions` 用它，才不必每次都打开所有文件，也用它来搜索。你不需要管它：服务器重新启动，或在服务器关着时用 `kt run` 开了新的会话，它都会自己跟上。

`GET /api/sessions` 的查询参数：

| 参数 | 默认 | 备注 |
|---|---|---|
| `limit` | `20` | 页面大小，最多 `500` |
| `offset` | `0` | 页面位移 |
| `search` | `""` | 标题、摘要、路径、生物和说过的话里的字；每个词都要有，打出开头就够 |
| `read` | `false` | 配合 `search`：花大约一秒，读还没有搜索过的会话里说过的话；回应的 `unread` 是还剩几个 |
| `after`、`before` | (无) | ISO 时间：最后活动在 `after` 当时或之后、`before` 之前 |
| `creature` | (无) | 只列有这个名字的生物的会话 |
| `gems` | `true` | `false` 会略过 Gems 自己住的会话 |
| `sort` | `last_active` | `last_active` \| `created_at` \| `name` \| `status` \| `relevance` |
| `order` | `desc` | `desc` \| `asc` |
| `status` | (无) | 精确比对 (`running`、`paused`…) |
| `config_type` | (无) | 精确比对 (`agent`、`terrarium`) |
| `node_id` | (无) | 精确比对，依运行该会话的 lab 节点筛选 |
| `project` | (无) | [项目](../reference/http.md#项目-projects)的 id；`none` 是没有项目的会话 |
| `refresh` | `false` | 列表前先做增量 reconcile，只重读 `(mtime, size)` 变过的文件 |
| `full_rescan` | `false` | 强制重读每个文件 (手动改过磁盘上的 `.kohakutr` 之后用) |

`sort=relevance` 只在有 `search` 时有意义；用其他排序时，会先收集符合搜索的项目，再依指定字段排序。

它怎么跟上：

- **运行中**：服务器正在用的会话，每 20 件事或每 5 秒更新一次。
- **启动时**：看看哪些文件变了，只重读那些。第一次会全部读过。
- **`?refresh=true`**：马上再看一次，例如刚把备份复制进来。`?full_rescan=true` 则每个文件都重读。

这个文件可以放心删掉，下次会重新创建。

不经 HTTP 层的列表：

```python
from kohakuterrarium.studio.persistence.session_index import (
    get_session_index_default,
)

index = get_session_index_default()
page = index.list(search="auth bug", sort="relevance", limit=10)
for row in page.rows:
    print(row["name"], row["last_active"], row["preview"])
```

## 历史搜索

建好索引之后，就能搜索说过的话：

```bash
kt embedding "fix the login"            # 标题的一部分
kt search "fix the login" "auth bug"
```

Agent 自己可以用 `search_history` 工具搜索。完整讲解：[历史搜索](history-search.md)。

## 禁用持久化

有时你只想要一次性的运行：

```bash
kt run @kt-biome/creatures/swe --no-session
```

这样不会有 `.kohakutr` 文件。压缩之后，前面的对话也就找不回来了。

## 疑难排解

- **聊天里说文件损坏了。** 不必做什么：KT 把损坏的文件改名为 `<name>.damaged-<n>` 放在一旁，并用还能读取的全部内容做出新文件，在上面继续。
- **恢复时说有历史图片无法使用。** 应用与终端在打开对话前检查本机 `file://` 参照与会话产物参照。放回文件后重试就能保留图片；所有报告的参照都能安全替换时，也可以确认换成文字注记。Lab worker 检查自己的文件系统。终端脚本可以选 `--missing-images=ignore|warn|error`；Python 调用端可以把同样的 `missing_images=` 传给 `Terrarium.resume`、`adopt_session` 或 `Studio.resume`。Python 默认是 `warn`：历史不变，下一次模型请求若需要那张图仍可能失败。`ignore` 略过检查；`error` 在接入会话前抛出 `MissingResumeImagesError`，例外带有 `report`，含数量与每一个参照。`inspect_resume_images(path)` 不启动 Agent 也能返回这份报告。两者都在 `kohakuterrarium.session.resume.images`。
- **恢复之后有图片不见了。** 在一只闲置、有持久化会话的生物上运行 `/repair-images`，再用 `/repair-images --apply <confirmation>`（或网页上的确认）确认预览。它只替换可识别、已完成的较早轮次里缺少的原图或会话产物。上下文或文件有变动时需要重新预览。修复会保存当前分支的上下文；记录的事件与其他分支保持完整。被中断、未完成或无法识别的轮次里的图片，请放回或重新附上，不要自动替换。
- **压缩跑不完 / OOM。** 摘要由生物自己的重模型撰写。在设置 → **模型**选一个便宜的**压缩用的模型**。
- **改了生物的配置，恢复的会话却看不到。** 会话沿用开始时的配置。要用改过的配置，请开新的会话。
- **`kt resume` 找不到我刚刚还看到的会话。** KT 在 `~/.kohakuterrarium/sessions/` 里用标题或文件名找会话。文件搬走的话，传完整路径。
- **复制会话后图片不见了。** 旁边的 `<session>.artifacts/` 文件夹也要一起复制。
- **`.kohakutr` 文件很大。** 发生过的事只会往后加，对话越长文件越大。压缩只缩小送给模型的部分，文件里还是全部。旧的可以备份后删掉，或把工作分成好几个会话。
- **恢复后少了子代理的输出。** 子代理做完时才存。它还没做完就被中断时，只有上一次存下的内容。

## 另请参阅

- [历史搜索](history-search.md)：怎么搜索说过的话。
- [配置文件](configuration.md)：压缩和会话的设置。
- [从 Python 使用](programmatic-usage.md)：在程序里使用 Agent 和引擎。
- [Python API](../reference/python.md#会话)：`SessionReader`、`SessionStore`。
- [概念：历史与压缩](../concepts/modules/history-and-compaction.md)：压缩怎么运作。
