---
title: 会话与恢复
summary: 生物为什么停了、.kohakutr 会话文件如何工作、如何恢复一只生物，以及如何重放对话历史。
tags:
  - guides
  - session
  - persistence
---

# 会话

写给需要持久化、恢复或归档 Agent 运行的读者。

会话把一次运行的对话、事件、子代理对话、频道历史、记忆、任务记录、可恢复触发器和配置元数据记录在 `.kohakutr` 文件中。恢复会根据这些记录重建生物 (creature)，而不是为运行中的进程创建快照，也不会回滚外部资源。

概念入门：[历史与压缩](../concepts/modules/history-and-compaction.md)、
[会话与环境](../concepts/modules/session-and-environment.md)。

## 在哪里设置

| 要做的事 | 网页、桌面应用 | ktui | 命令行 |
|---|---|---|---|
| 继续旧的会话 | **历史** → 那个会话 → **恢复** | `/resume`，或启动画面（`kt-ui`） | `kt resume`、`kt resume --last` |
| 用说过的话找会话 | **历史**：在搜索里打一个词，或选月份、生物、项目；也可以用 Ctrl+K | | |
| 在一个会话里搜索 | **历史** → **查看** → **搜索** | | `kt search <session> <文字>` |
| 留在最上面，或收起来 | 会话的菜单（**历史** 里的 `···`、侧边栏里点右键、手机上长按）→ **置顶**、**隐藏** | 启动画面 | |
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

## `.kohakutr` 文件

`.kohakutr` 是一个 SQLite 数据库（经 KohakuVault），主要的表：

| 表 | 用途 |
|---|---|
| `meta` | 会话元数据、配置快照、生态瓶拓扑 |
| `state` | 每个 Agent 的记忆笔记、轮次计数、累计 token 用量、可恢复触发器 |
| `events` | 追加式日志：每个文本块、工具调用、触发、token 用量事件 |
| `channels` | 按频道名索引的频道消息历史 |
| `subagents` | 按父 Agent + 名称 + 运行编号索引的子代理对话快照 |
| `jobs` | 工具与子代理的任务记录 |
| `messages` | 每个 Agent 与分支保存的对话，切成共用的段（用于快速恢复） |
| `conversation` | 每个 Agent 最新保存的对话由哪些消息组成 |
| `event_paths` | 每个事件所在的分支 |
| `turn_rollup` | 每一轮的 token 与花费 |
| `history_blocks`, `history_vectors` | 事件上的关键字（FTS5）与向量索引（供 `kt search`；向量由 `kt embedding` 创建） |

事件数据是追加式的，版本管理走 KohakuVault 的自动打包。二进制产物
还可以放在同级的 `<session>.artifacts/` 目录里：一次运行生成过图片
或其他二进制输出时，请把 `.kohakutr` 文件和它的 artifacts 目录一起
归档。

### 损坏的会话文件

文件损坏的会话会连同名称留在每一份列表里，并说明文件已损坏。如果还有内容读得到，恢复它时会救回那些内容，损坏的文件保留在新文件旁边；如果什么都读不到，就无法打开。两种都可以在**历史**里原样下载（**下载文件**）和删除。最新的更改如果还在旁边的 `-wal` 文件里，下载的就是包含两者的 zip 文件；两个文件要放在一起。KohakuTerrarium 不会自行删除损坏的会话。

### 这台电脑说不的时候

磁盘满了、文件被杀毒软件或 OneDrive 之类的同步程序占用、文件夹是只读的、驱动器不在：KT 会在网页、ktui 和终端说出是哪个文件、为什么。

- **会话进行中**：对话里会有一行说它无法保存。KT 把内容留在内存，自己重试，全部写进文件后就拿掉那一行。在那之前关闭会话或 KT，会丢失最近的消息。
- **设置**：旧文件保持原样。文件能写入之后再保存一次。
- **新的会话**：文件建立不了就不会开始。让文件夹可以写入，或用 `KT_SESSION_DIR` 换一个。
- **工作文件夹不见了**：回答之前，对话里会有一行说明。生物会继续，但它的命令会失败，直到文件夹回来或你换一个。
- **电脑睡眠过**：醒来后这个回合会继续。如果某个命令的时限在睡眠中用完，生物会知道电脑睡眠过。
- **`kt run --task`** 会把这些消息打印在 stderr，不混进回答。

### 旧格式的会话

打开旧格式的会话并继续时，会在旁边写出新文件 `<name>.kohakutr-v4`，并在新文件上
继续。旧文件保持原样，所以两份文件会多占硬盘空间。很长的会话要花几秒转换，只有这一次。
在“历史”里查看旧会话、在里面搜索、从它分支，都不会改动它的文件。已保存会话的搜索索引
是会话旁边 `.kt-search` 里单独的文件，随时可以删除。KohakuTerrarium 2.x 会在旧
文件上继续，旧文件里是转换前的会话；在那里写下的内容，等新版打开或列出这个会话时，
会成为另一个会话。2.2 会拒绝旁边还有 `.kohakutr.v3` 文件的会话，请先把那个文件
移走。用新版创建的会话只能用新版打开。

“设置 > 文件”会列出这些旧文件和它们占用的空间，并可以在那里删除。删除后 2.x 就无法再
打开这些会话，会话损坏时 KohakuTerrarium 也无法再用旧文件修复。旧文件后来又被写入过的
会话不在列表里。

有些较旧的写入端记录了带事件、轮次与分支 ID 的标准消息，却没有更新会话的格式标记。迁移会原样保留这些事件日志、快照与压缩参照，不会再转换一次。

如果一个会话混有标准历史与旧式历史、只有快照的代理，或只有观测事件的代理，迁移会在创建目标之前拒绝。重复或无效的事件 ID 也需要先明确修复。原本的会话保持完整；迁移不会猜测新的身份，也不会自动修复先前迁移过的文件。

### 压缩后的编辑与重新生成

压缩会改变实时提示并写入快速恢复快照，但不会删除追加式事件日志。Studio 使用持久化的 `event_id`、`turn_index` 和 `branch_id` 定位可编辑用户消息。保存并重新运行或重新生成时，会从目标历史构建新分支，只复用来源历史仍兼容的摘要和快照，不复用依赖已修改内容的表示。旧分支及其后续事件仍可切换和恢复。定位缺失、歧义、指向回合中注入输入或与所选分支冲突时，操作会在不修改历史的情况下失败。

### 多模态编辑、重新生成与分支

历程稳定时，编辑或重新生成一个用户轮次会从事件日志重建其原文、图片与文件内容块。重新生成会重用这些块；编辑则提供新的内容块列表，并创建同层分支。继续较早的分支时，使用该分支的历程与兼容快照，恢复后也一样。在 Studio 中只修改文字会保留附件；删除或替换附件只影响新分支。

保存的助手消息与已完成的工具结果保留结构化内容及调用／结果配对。失败的工具也可能传回诊断媒体或部分文件；保存的输出仍保持结构化，错误与结束状态另外记录。重放已完成的结果不会再次运行工具。产生的图片字节不同时使用不同的产物路径，因此新的同层分支不会覆盖较早产生的图片。已完成的后台结果可供保留其调用的兼容分支使用，不适用于排除了该调用的分支；保存结果本身不会继续未选取的分支。

内嵌字节是不可变副本：data URL 与内嵌文件内容（包含二进位 `FilePart.data_base64`）保留在历程中，因此修改获取文件在工作区中的衍生副本不会改变后续重放。二进位文件在保存前不会被简化为显示用的预留文字。准备请求时仍受文件读取器与供应商能力约束；保存字节不代表模型能读取所有 MIME 类型，显示预览会省略 base64 内容。工作区的实时路径（`file://` 等）是动态参照，准备请求时会重新从磁碟读取。

产生的产物位于所属会话文件旁的 `<session>.artifacts/`（`generated_images/`、`generated_videos/`、`tool_outputs/`）。即使 `KT_SESSION_DIR` 指向不同的默认目录，明确指定的 `--session` 路径、程序界面的 `session=` 或 `Terrarium(session_dir=...)` 仍决定这些产物的归属。发送的请求在供应商边界把保存的产物 URL 解析为 data URL；对话快照保留简短的会话相对参照。只解析供应商本次选用内容中的本机图片：被请求预算排除的图片，或属于供应商不会作为图片传送的角色的图片，不必为本次请求保持可读。

`read` 读到图片时，结果保存当时验证过的字节：有存储时存成会话产物，否则内嵌保存。之后删除或覆盖来源图片不会改变先前的结果；再读一次同一路径则取得新内容。已保存的 `file://` 参照是实时参照。

限制：

- Studio 拒绝行内编辑含有文字、图片与文件以外内容类型的用户消息。
- 含多个文字块的用户消息仍可重新运行，但 Studio 不会把这些文字合并改写成一个字段。
- 轮次或压缩正在运行，或后台工作尚未完成时，切换历程、编辑／重新生成与倒回会被拒绝。同一分支上的一般输入会排队，不是历程切换。
- `/branch <turn> <branch_id>` 与 `/branch latest` 也是历程切换。所选分支会随会话保存：下一条消息在该分支上继续，重新打开会话时也会显示并恢复该分支。被 `/clear` 清除的上下文不会恢复。
- 快照恢复的是保存的消息与参照，不是缺少的产物文件、进程或外部副作用。请把会话文件及其产物目录一起封存。必要的本机图片缺少时，准备请求会失败，不会默默省略；不保证远程 URL 可用。
- 这些保证涵盖框架的文字／图片／文件表示与所选供应商的能力，不承诺无损的视觉摘要或跨供应商的历程迁移。

### 稳定多模态历史与压缩、checkpoint

编辑未压缩的尾部时，可以复用来源输入未变的摘要。编辑被该摘要消费过的轮次时，则会在不使用依赖该轮次的摘要的情况下重建目标前缀。返回较早分支或恢复其兼容 checkpoint 时，使用该分支的有效上下文，包括保留的媒体和调用／结果关系。仅为恢复历史，不会重新执行原工具或摘要过程。

压缩向摘要模型发送文本投影，而不是把原始图片交给模型做视觉分析。已被所选摘要替代的媒体，不必重新出现在后续 provider 请求中，但原始事件和仍可用的产物文件仍保留在保存的历史中。摘要未消费的后来工具结果，不会仅因其调用来自祖先轮次就一并被覆盖；仍适用既有来源记录和上下文省略规则。

checkpoint 可能已包含经过省略的工具输出，而原始历史重建可能在重新应用当前省略策略前恢复该输出的完整表示。这些表示不必是完全相同的字典。应在相同摘要、用户输入保留和省略策略下比较有效上下文；合法的完整表示恢复，不等于重新带回已被所选摘要消费的媒体。本地媒体只针对 provider 最终有效输入检查可用性，因此排除的媒体不会阻断续聊，必需媒体缺失仍显式失败。这些规则适用于稳定历史，不包含压缩或后台工作仍在运行时的历史操作。

### 从干净的文字 checkpoint 直接继续

正常完成并干净关闭的单一生物会话，在恢复后的默认输出是 `NoneOutput`、没有连接具名或次要的输出、也没有需要历史事件的输出接线时，可以从当前的 checkpoint 直接恢复。这条路径保留存下的文字对话与已完成的同步工具输出，然后走一般的请求与事件写入 API。存下的工具不会再次运行。

有压缩或上下文截断、待处理工作、多模态消息、设置了插件或默认插件、设置或可恢复的触发器、启动触发器、MCP server 或生态瓶的会话，由较旧写入端产生的文件，以及 metadata 不支持或不一致的 checkpoint，都使用一般的恢复路径。

写入端在 checkpoint 旁准备一小笔接续记录，关闭时确定事件计数已干净保存才发布。记录不含第二份消息。它区分对话已套用到的位置与最后一个事件的位置：同一轮里的插件 hook 计时记录可以跟在 checkpoint 之后，而不改变对话。附加有意义的事件、取代历史快照，或事件索引失效，都会使它不能重用。每次可写入的打开都会先取走磁碟上的记录再修改；只读视图会保留它。所以，可写入地打开查看而没有产生新的可用 checkpoint 时，下一次恢复走一般路径。

这条路径在第一次一般接续之前都不读取历史事件的**内容**。打开 store 仍可能扫描事件的 key，当前的行内 checkpoint 目录也可能解码其他 checkpoint 记录。它不保证恢复时间固定，也不会加快历史显示。较旧的写入端不维护这份接续记录；跨版本轮流写入不在保证范围内。大量或直接修改历史时，必须恢复 store 的计数并使衍生的事件索引失效，才能再重用。

## 会话放在哪

```
~/.kohakuterrarium/sessions/<name>.kohakutr
```

`<name>` 由 KT 生成，例如 `graph_1a2b3c4d5e6f_7a8b9c0d`，不代表内容：要找会话就用标题。`kt run` 与 `kt resume` 结束时会打印这个名称。`KT_SESSION_DIR` 会统一调整 CLI、Studio 和 web API 的根目录；单次运行显式指定的 `--session <path>` 优先级更高。生成媒体存放在所属运行的会话文件旁，包括自定义 `session=` 路径或 `Terrarium(session_dir=...)` 指定的目录；两者不同时，不会改存到全局 `KT_SESSION_DIR` 下。目录名称固定为：provider 生成图片使用 `generated_images/`，视频使用 `generated_videos/`，普通工具的二进制输出仍使用 `tool_outputs/`。删除会话不会删除其产物，除非你选择删除：确认框里有一个针对图片、视频和其他文件的选项，默认不勾选，并显示数量和大小。即使勾选，如果另一个已保存的会话可能还要显示它们（分叉、合并或拆分出的会话，或同一团队的会话），产物仍会保留。会话的珍珠会随会话一起删除；分叉保有自己的珍珠。留在运行 KT 的电脑上的文件，连同大小列在“设置 → **文件**”，可以在那里删除：单个会话的文件直接删除，全部删除前会先询问。用 `--no-session` 可以关闭会话持久化。

什么都没发生的 `kt run` 不会留下会话文件。只要有过一个回合、频道里有消息、有 Drive、取了名称、改动过图，或还有消息在等待，文件就会保留。用 `--session <path>` 指定的文件一律保留，无法读取的文件也是。

已发送但还没进入任何回合的消息，在恢复会话后会标示为**未发送**，停在输入框上方。网页与 ktui 可以在那里发送或收回它；`--mode cli` 与 `--mode tui` 会在开始时用一行说明：`/unsent` 列出这些消息，`/unsent send` 发送，`/unsent drop` 丢弃。

### 运行时存储边界

进程运行期间，请保持会话存储目录及其祖先目录的位置不变。运行时删除、重命名或
移动这些目录属于未定义行为，由调用方负责；通过 Web 文件管理、Lab、编辑器、
shell 命令或外部程序进行的操作也不例外。框架不会增加文件系统监控或权限门禁
来强制执行这一要求。

同样，通过通用文件 API、写入／编辑工具或直接数据库访问，编辑、替换、删除或
重命名 `.kohakutr` 数据库及相关 SQLite 文件（例如 `-wal`、`-shm`），不属于
受支持的运行时维护操作。正常的记录、Memory 更新、迁移、fork 和会话删除应使用
会话 API。与会话存储无关的普通项目文件编辑不受影响。

下文的元数据读取协调仅覆盖单机单进程内受支持的框架操作，不协调外部进程或
绕过这些操作的任意自定义代码，也不重新设计既有遗留读写路径之间的并发关系。

### 从源码 checkout 检查离线会话

在依赖可用的源码 checkout 中执行：

```bash
python scripts/inspect_session.py /path/to/saved.kohakutr
python scripts/inspect_session.py /path/to/saved.kohakutr --all --search "query"
```

检查脚本拥有一个 `SessionStore.open_readonly()` 句柄，只关闭自己的句柄；输出
失败或中断时也会执行关闭。它不改变会话状态或最近活跃时间，也不在关闭时持久化
重建的事件计数器。它沿用现有 Store 资源登记：同进程内的快读会延迟其打开，源资源
释放不确定时则阻止打开。

这是**业务只读**，不是 SQLite `mode=ro`：native 表初始化和 SQLite 协调仍可能
修改 schema 或文件字节。请对离线会话使用该脚本，不要与另一个写入同一文件的进程
同时使用。它既不借用也不终结运行中 owner 的 Store，也不增加跨进程协调。

摘要计数枚举 key，不解码事件／频道／子代理的 payload；显式详情和搜索选项仍会
读取内容。打开没有持久化事件计数器的旧会话时，Store 构造阶段仍可能扫描事件值。
仅按 key 统计摘要的优化并未消除这项独立的遗留启动成本。

### 已保存 Conversation 的统计按需加载

打开或刷新已保存会话查看器的 **Conversation** 标签时，会加载历史索引、树和历史页，
不主动计算统计摘要。索引中的 `viewer_agents` 按**同一个 Store** 未筛选摘要的默认顺序
列出主代理和 attached 代理，不代表集群合并摘要的完整目录。历史索引仍只对应一个 Store；
`targets` 保持原有合法 Conversation 目标（含频道），发现 attached
命名空间不会自动把它变成新的 Conversation 目标。

切换到 Trace、Overview 或 Cost 时，才按需请求当前摘要；同一数据刷新代次复用已成功
或正在进行的摘要请求。除非用户明确选择代理，Trace 仍等待未筛选摘要确定默认选择。
Live Inspector 即使停留在 Conversation，也保持摘要和 header 总量刷新。仅枚举 key
的代理发现不会消除旧会话缺失持久化计数器时的 Store 初始化扫描。

## 持久化哪些东西

每个轮次 KohakuTerrarium 都会记录：

- **对话快照**：经 msgpack 的原始消息 dict，分段存放，分支之间共用。保留 `tool_calls`、
  多模态内容和元数据。
- **事件日志**：每个文本块、工具调用、子代理输出、触发器触发、
  频道消息、压缩、中断或错误各一条。这是权威历史。
- **子代理对话**：在子代理销毁之前保存，事后可以检查它干了什么。
- **记忆与频道消息**：按 Agent、按频道各自记录。
- **任务记录**：长时间运行的工具与子代理的输出。
- **可恢复触发器**：任何 `resumable: True` 的 `BaseTrigger` 子类
  序列化进 `state`，恢复时还原。
- **配置快照**：运行时完全解析后的配置，磁盘上的配置变了也能
  重建 Agent。
- **二进制产物**：生成的图片等二进制输出写在会话文件旁的
  `<session>.artifacts/` 下。

## 恢复

### Web 恢复预检的元数据读取

`POST /api/sessions/{name}/resume/preflight` 会在其**本地元数据读取后段**自动
尝试选择性只读查询，不需要配置开关或请求参数。查询可见已提交的 SQLite WAL
数据，将元数据行读入内存并释放源资源后，再由私有内存解码器解码。它不会对源文件
执行迁移、checkpoint 或业务状态更新。

Best effort 指的是**受准入控制的优化**，而不是静默恢复错误：

- 若相关已登记遗留资源（例如运行中的 Store 或 Memory 索引）占用源文件，或另一个
  快读先获得准入，本地读取会使用既有的复制路径。在作出此选择前，前置路径解析
  阶段本身也可能等待正在执行的快读。
- 候选源 SQL 一旦开始，读取或解码失败就会报告错误，不再通过复制重试。
  本地候选 SQL／解码失败返回 HTTP 500，
  `detail.code = session_metadata_read_failed`。
- 若无法确认源资源已释放，进程内针对该文件身份的相关已登记访问将继续被阻止。
  预检的资源错误映射返回 HTTP 503，
  `detail.code = session_metadata_resource_unavailable`；后续请求在路径解析
  阶段遇到该状态时也如此。这不是应盲目重试的普通忙碌响应。请停止相关工作，
  等待 worker 完成，然后正常关闭／重启进程；重启不等于数据库修复。源句柄或
  worker 可能仍存活时，不要手动清除占用状态。
- 已确认源资源释放后发生的私有解码器失败，不会隔离源文件。

这项优化不扩展到共用分类或版本探测读取、远端／集群预检分支、历史浏览、其他
元数据消费者或实际恢复操作，也不提供跨进程安全保证。上述
[运行时存储边界](#运行时存储边界)是受支持运行条件的一部分。

### CLI 恢复

```bash
kt resume --last            # 最近的会话
kt resume                   # 最近 10 个；按 Enter 选最新的
kt resume 购物清单         # 用标题，或标题的一部分
kt resume graph_1a2b        # 用文件名，或文件名的一部分
kt resume ~/backup/run.kohakutr
```

[工作节点](laboratory.md)上的会话会通过这台电脑上运行中的 KT 在那个工作节点上继续；列表会写出它的机器。加上 `--here` 就在这台电脑上继续。

会话会连同所有生物、频道与接线一起恢复。没有指定 `--mode` 时在 ktui 里打开。

旗标与 `kt run` 相同：`--mode`（`cli`、`plain`、`tui`、`ktui`）、`--llm`、`--log-level`、`--log-stderr`。`--pwd <dir>` 改在另一个文件夹工作；原来的文件夹不见又没有 `--pwd` 时，`kt resume` 会询问。`--missing-images` 决定怎么处理[不见的图片](#疑难排解)。

图合并之后，恢复已退役的来源文件会沿着它记录的接续者，到当前的图与最新的对话。那张图已在同一个引擎里运行时，恢复直接返回它，不重建生物。已在运行的会话一律原样返回：请求里写的其他文件夹或模型不会改变任何事；请在运行中的会话上修改。查看历史与明确的分叉仍使用你选的文件。接续者不见了、合并的 checkpoint 没完成，或后来的拆分有歧义时，恢复会以错误停止；请明确选择当前的会话，不要重新打开过时的历史。封存合并过的运行时，要保留被参照的接续文件。

程序化恢复是同一套 (见[在 Python 里使用会话](#在-python-里使用会话))：

```python
from kohakuterrarium import Terrarium

# 从已保存的会话开一个新引擎...
engine = await Terrarium.resume("runs/swe_20240101.kohakutr", pwd="/work", llm=None)

# ...或接进一个已经在跑其他图的引擎。
graph_id = await engine.adopt_session("runs/other.kohakutr")
```

两者都接受路径或 `SessionStore`；`llm=` 可以不写，用来指定模型，可以是选择器字符串或模型对象，优先于这个会话里先前用 `/model` 选的模型。图的会话为每只生物各存一个工作目录。恢复在取得可写入的 store、创建运行时、登记生命周期或接入生物之前，先做只读的工作目录检查。存下的目录不能用时，调用端必须提供新的目录、以只读打开历史，或取消；不会默默退回 KohakuTerrarium 进程的目录。

用 `workspace_overrides={"creature-id": "/new/path"}` 只替换指定的生物。多只生物共享的失效路径也可以用检查返回的 `gap_id` 指定，只替换那一组的成员。单一值的 `pwd=` 把同一个目录用于所有成员，不能和 `workspace_overrides` 一起用。

接入成功后，确认过的替换会写回图的 manifest 与旧式 metadata，之后的恢复都沿用。保存 checkpoint 失败时，恢复会还原原本的工作目录 metadata；没有完全还原时记为 `partial_dirty`，不会当作正常，之后的检查与恢复都会拒绝，直到修复那个会话。远程与丛集的会话在实际运行各成员的 worker 上验证路径，并在第一次接入之前检查所有成员。丛集 API 的调用端可以用成员的会话 ID 限定替换，所以不同 worker 上相同的生物或路径组可以指到不同目录。

文件存在但无法恢复（未知的类型、metadata 缺少设置路径，或工作目录没有解决）时，会抛出有类型的恢复错误。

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

## Web UI 中的开放会话

页面左侧的 **运行中** 只列出当前仍附加 runtime 的会话。持久化会话的生命周期仍是独立维度：

- **在线且开放：** runtime 已附加，因此会话显示在 Rail 中。
- **休眠且开放：** 当前没有附加 runtime。保存的会话仍可从 **历史** 打开，但不在这个清单里。
- **已结束：** 用户显式结束会话。保存的历史仍可在 **历史** 中查看。

关闭 Chat 或 Inspector 标签页只会 detach 该视图，不会停止或结束会话，因此仍在线的 runtime 会保留在 Rail 中。后端将已停止或断线的生物报告为非活跃后，对应行会在下一次刷新时消失。**历史** 页的 **查看** 只读取；**恢复** 会重新启动它。

每个新持久化的会话都有稳定的 `conversation_id`。runtime graph ID 在重启或恢复后可以变化，文件也可以移动或重命名，但这些变化不会产生重复记录。`GET /api/sessions/open` 使用该 identity 聚合在线 runtime 与带开放 marker 的已保存 session，并让在线行优先；Rail 只渲染 `is_live: true` 的行。Session index 与查询按已认证用户的 session directory 隔离，因此一个用户的索引不会返回另一个用户的数据。

保存的生命周期 marker 是显式的。引入 marker 之前创建的旧 session 仍可在历史中访问。普通 runtime Stop 保留开放 marker，并记录 paused/dormant 状态；显式 **End** 清除 marker 并记录 terminal 状态。本地、远程与 cluster 操作都会在 Rail 刷新前同步保存文件中的 marker。

Resume 按保存会话执行 singleflight：两个浏览器同时请求时只执行一次服务端恢复；取消一个等待者不会取消共享恢复，失败后仍可重试。Cluster resume 采用 all-or-error 语义：任何成员恢复失败或保存的连接无法重建时，服务端会补偿已恢复成员、清理 partial runtime metadata、保留原始保存生命周期，并返回非成功响应，而不是留下 degraded partial cluster。

## 在 Studio 中找到已保存的会话

**历史** 页面显示生态瓶或主要生物的名称，下面是标题。恢复、历史与删除使用文件名称。打开的聊天与查看分页在运行时 metadata 到达时更新名称，不会关闭分页。

列表的预览取主要生物存下的当前对话中，最后一条不是空白的用户消息，不含工具回馈。没有可读快照的旧会话使用第一个用户输入事件；空的对话预览为空。这是一小段文字预览，不是 AI 摘要；压缩后的快照可能不含较早的用户消息。

在那个页面可以搜索、选择项目、月份或生物，并按最近使用、最新创建排序，搜索时还能按**最匹配**排序。搜索涵盖所有已保存的会话，不只是画面上的：标题、摘要、文件夹、生物，以及你和生物说过的话。工具返回的内容，用会话里面的搜索来找。因为说过的话而找到的行会显示那个地方，**查看** 会直接打开到那里。在**搜索**标签页里点一条结果，会打开对话中的那个地方；结果上的小按钮打开**轨迹**里的那一轮。

每个会话说过的话只读一次。更新后 KT 会自己在后台读完，有生物在工作时会放慢。在那之前搜索，会先显示已找到的，并说明还剩几个会话。

**置顶**和**隐藏**在会话的菜单里，要一次处理多个就用**选择多个**。置顶的在它的项目里和**历史**里排在最前面，最近用过的在上。隐藏的不再出现在侧边栏和手机的第一页；在**历史**里，搜索旁边的眼睛会把它们显示出来，搜索也找得到，并会注明。隐藏的会话在运行或向你提问时，会回到原来的位置。两者都按用户存在服务器上，所以每个浏览器、手机和终端界面看到的都一样。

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
- **忘记**只删除已存记录。会话保留；仍有会话的文件夹会再次以发现的项目出现。
- **顺序：**置顶的在前，接着是最近用过的。把项目拖到你要的位置；之后新的项目会排在最前面。
  项目里的会话也可以这样拖。
- **把会话移到另一个项目：**拖过去就好，它的生物从此在那个文件夹工作。运行中的会等这一轮
  结束才移动。其他机器上的、有[外部生物](external-creatures.md)的、生物在不同文件夹的，以及
  沙箱锁住文件夹的会话不能移动。
- 没有文件夹的会话（较旧的会话、各生物使用不同文件夹的生态瓶）列为**未归类**。

远程 worker 节点上的文件夹与本机同一路径是不同的项目。端点与
`GET /api/sessions` 的 `project` 过滤参数见 [HTTP API：项目](../reference/http.md#项目-projects)。

## HTTP 历史分页

历史端点每次返回一页，`limit` 默认与上限都是 400 笔记录。请把 `history_page` 和记录一起保存；一次响应不是完整的日志。页面不含 `plugin_hook_timing` 记录，追踪查看器用的 `GET /api/sessions/{session_name}/events` 会返回它们。一笔记录汇总一整轮的调用：`hooks` 按插件与 hook 列出 `count`、`total_ms` 和 `longest_ms`；被拦下的调用单独成一笔。

- 运行中的生物：`GET /api/sessions/{session_id}/creatures/{creature_id}/history`。
- 已保存的目标：`GET /api/sessions/{session_name}/history/{target}`。
- `stream=events`（默认）在 `events` 返回实际的事件列表；`stream=snapshot` 在 `messages` 返回对话消息列表。频道返回 `stream=channel`，记录放在 `messages`。

已保存会话的 metadata 与可用目标列表来自 `GET /api/sessions/{session_name}/history`；目标页不含旧式的 `meta` 字段。

第一次不带游标。要读较旧的记录，把最旧那一页的 `before` 送回；要追上新的记录，把最新那一页的 `after` 送回。接续时附上返回的 `history_id` 与 `stream`。游标是不透明的，必须做 URL 编码，不要解析，也不要换成数字的事件 ID。不要同时送 `before` 与 `after`。各方向在 `has_older` 或 `has_newer` 为 true 时继续。`reset_required` 为 true 时，丢掉那个 stream 已缓存的范围，不带游标与 history ID 重新开始。

`paged=false` 与不是正数的 limit（包括 `limit=0`）返回 HTTP 400。运行中的端点也拒绝 `since_event_id`；请用不透明的 `after` 游标。只有快照的会话，即使第一页要求的是事件，也可能返回 `stream=snapshot`；请一律检查响应的 stream。

每个事件都在 `parent_branch_path` 写出先前每一轮的分支，所以在长的会话里，路径比事件还大。`shared_paths=true` 时，一页把每条路径只在 `history_page.branch_paths` 送一次，事件用 `parent_branch_path_ref` 以位置指出自己的路径。一个条目是 `[kept, added]`：前一个条目的前 `kept` 对，接着 `added`。页面因字节上限而结束时，这样也能放进更多事件。

刷新同一段历史的最新处时，保留先前加载的页面。从不完整范围算出的 token 总数只是部分。很大的记录可能是带有 `_history_truncated` 与 `_history_detail` 的预览；向运行中生物端点的 `history/detail`，或已保存历史端点的 `{target}/detail`，发送 `stream`、`history_id` 与 `ref=_history_detail`，就能展开一笔。要离线查看全部，用下面的 `SessionReader`。

## 中断与恢复工作流

```bash
kt-ui @kt-biome/creatures/swe
# 工作中... 然后输入 /exit，或在没有东西运行时按两次 Ctrl+C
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

## 在 Python 里使用会话

### 创建会话：引擎持有的持久化

持久化是引擎上的一个关键字参数；会话元数据由框架自己写入并校验：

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

恢复会重建会话保存的图，每只生物使用自己的工作目录；不会对你的进程做 `os.chdir`。目录失效时怎么替换，见 [CLI 恢复](#cli-恢复)。

文件存不下 Python 对象。如果 creature 的模型、工具或插件是以对象传入的（`llm=provider`、`tools=[...]`），重新打开后会用它设置里的模型，也没有那些工具和插件；`NotRestoredWarning` 会说明少了什么。在 `resume` 传入 `llm=` 可以重新给所有 creature 一个模型，其他的用 `creature.agent.add_tool(...)` 和 `await creature.agent.add_plugin(...)` 加回来。

以对象传入模型的 creature，凡是设置里没有另外指定模型的地方都用这个对象：它自己的回合、压缩、会话标题、子代理，以及它在同一台机器上启动的 creature。对象没办法送到另一台机器；在那里启动的 creature 会用那台机器的默认模型，`group_add_node` 的结果会说明这一点。

用 Python 创建、由较早版本保存的团队，文件里可能只有第一个 creature 的设置。其他 creature 会保留对话和最后的系统提示词，并使用默认的模型和工具。

### 读取：`SessionReader`

`SessionReader` 是 `.kohakutr` 文件的只读视图接口。它经
`SessionStore.open_readonly` 打开，读取绝不会更新 `last_active` 或
改写 `status`：

```python
from kohakuterrarium import SessionReader

with SessionReader("~/backups/graph_1a2b3c4d5e6f_7a8b9c0d.kohakutr") as r:
    print(r.meta["status"], r.agents)

    for turn in r.turns():               # live-branch turns, reassembled
        tools = [tc["name"] for tc in turn.tool_calls]
        print(f"[{turn.source}] {turn.user_text!r} -> "
              f"{turn.assistant_text[:60]!r} tools={tools}")

    events = r.events()                  # the raw append-only log
    convo = r.conversation()             # final snapshot (message dicts)
    chan = r.channel_messages("tasks")   # one channel's history

    r.index()                            # ad-hoc FTS index, then:
    hits = r.search("score.json", k=5)
```

`turns()` 会跳过重生成 / 编辑产生的兄弟分支：你看到的就是所有查看
器展示的那条活动分支。`search()` 只对已建索引的会话返回结果
（`kt embedding`，或临时用 `reader.index()` 建 FTS）。

需要原始读写访问时，`SessionStore(path)` 还在，但任何列表 / 预览 /
查看器用途都应该用 `SessionStore.open_readonly(path)`（或干脆用
`SessionReader`）：普通的打开 + 关闭会把会话标记成已暂停并更新
`last_active`，破坏按最近使用排序。

## 压缩

上下文快满时，压缩会收缩对话。按生物配置：

```yaml
compact:
  enabled: true
  threshold: 0.8              # compact when context hits 80% of window
  target: 0.5                 # aim for 50% after compaction
  keep_recent_turns: 5        # always preserve the last N turns verbatim
  compact_model: openai/gpt-6-luna  # cheaper model for the summarization pass
```

压缩在后台运行（见 [concepts/modules/history-and-compaction](../concepts/modules/history-and-compaction.md)）：
控制器继续干活；新摘要就绪后，对话被换入。每次压缩都记成一个事件。

写摘要要付那个模型的完整输入价格，所以可以为所有生物另选一个便宜的模型：设置 → **模型** → **压缩用的模型**，或 ktui 的设置页上的同一项。试过的例子是 DeepSeek V4.1 Flash (preset `openrouter/deepseek-v4.1-flash-1214`，不是较贵的 `openrouter/deepseek-v4.1-flash`)：在三段长对话的小规模试验里，靠它的摘要继续工作，和靠 Claude Sonnet 5.6 的摘要一样顺利，每次花 0.003 到 0.014 美元、一到三分钟。从下一次压缩起生效，运行中的生物与 worker 机器上的也一样。生物自己的 `compact_model` 优先；在那里写 `inherit` 表示用生物自己的模型。选定的模型失败时，由生物自己的模型撰写摘要，聊天里那一行会写出两者。它的窗口比生物的小也没关系：文字会分段摘要。

手动压缩：

```
/compact
```

在 CLI/TUI 提示符下输入。把长会话交接出去、或当作上下文喂给另一次
运行之前，先压一下很有用。

## 列表与搜索会话

`kt serve` 的网页界面与 `GET /api/sessions` 使用一份 sidecar 索引：`<session_dir>/.kt-index.kvault` 这一个 SQLite 文件，缓存每个会话列表所需的 metadata（名称、状态、最后活动时间、代理、预览…），并对文字字段提供 BM25 搜索。你不需要直接碰它；服务器重启，或在服务器没开时用 `kt run` 开始的会话，它都能保持一致。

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
| `full_rescan` | `false` | 强制重读每个文件 (手动改过磁碟上的 `.kohakutr` 之后用) |

`sort=relevance` 只在有 `search` 时有意义；用其他排序时，会先收集符合搜索的项目，再依指定字段排序。

索引怎么自己保持同步：

- **推送。** API 服务器运行时间，它持有的每个 `SessionStore` 会把更新推进索引（每 20 个事件或 5 秒，先到先算），正常使用时索引不会落后。
- **启动时 reconcile。** 每次服务器启动，索引对会话目录做一轮指纹比对，只重读变过的文件。第一次启动会完整读过每个文件（bootstrap），并记住已成功。
- **`?refresh=true`。** 需要时做同样的增量 reconcile，例如刚把备份的 `.kohakutr` 复制进会话目录。扫描期间到达的请求会排在它后面，只有在自己到达*之后*才开始的扫描完成时，才略过自己那一轮；所以一连串的 refresh 最多扫描两次，而每一次都反映了要求它的那个改动。`?full_rescan=true` 一定重读，不会略过。

Sidecar 可以放心删掉：下一次列表会从 `.kohakutr` 文件重建。索引里没有任何别处没有的状态。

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

会话同时也是可搜索的知识库。建好索引之后：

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

不创建 `.kohakutr`。这同时会让压缩失去从磁盘找回早先轮次的能力
（内存内照常压缩）。

## 疑难排解

- **聊天里说文件损坏了。** 不必做什么：KT 把损坏的文件改名为 `<name>.damaged-<n>` 放在一旁，并用还能读取的全部内容做出新文件，在上面继续。
- **恢复时说有历史图片无法使用。** 应用与终端在打开对话前检查本机 `file://` 参照与会话产物参照。放回文件后重试就能保留图片；所有报告的参照都能安全替换时，也可以确认换成文字注记。Lab worker 检查自己的文件系统。终端脚本可以选 `--missing-images=ignore|warn|error`；Python 调用端可以把同样的 `missing_images=` 传给 `Terrarium.resume`、`adopt_session` 或 `Studio.resume`。Python 默认是 `warn`：历史不变，下一次模型请求若需要那张图仍可能失败。`ignore` 略过检查；`error` 在接入会话前抛出 `MissingResumeImagesError`，例外带有 `report`，含数量与每一个参照。`inspect_resume_images(path)` 不启动代理也能返回这份报告。两者都在 `kohakuterrarium.session.resume.images`。
- **恢复之后有图片不见了。** 在一只闲置、有持久化会话的生物上运行 `/repair-images`，再用 `/repair-images --apply <confirmation>`（或网页上的确认）确认预览。它只替换可识别、已完成的较早轮次里缺少的原图或会话产物。上下文或文件有变动时需要重新预览。修复会保存当前分支的上下文；记录的事件与其他分支保持完整。被中断、未完成或无法识别的轮次里的图片，请放回或重新附上，不要自动替换。
- **压缩跑不完 / OOM。** 摘要由生物自己的重模型撰写。在设置 → **模型**选一个便宜的**压缩用的模型**。
- **改了生物的配置，恢复的会话却看不到。** 会话沿用开始时的配置。要用改过的配置，请开新的会话。
- **`kt resume` 找不到我刚刚还看到的会话。** KT 在 `~/.kohakuterrarium/sessions/` 里用标题或文件名找会话。文件搬走的话，传完整路径。
- **复制会话后产生的图片不见了。** 旁边的 `<session>.artifacts/` 目录也要一起复制，不只 `.kohakutr` 文件。
- **`.kohakutr` 文件很大。** 事件日志只会附加；长会话会长大。封存旧的，或把工作拆成多个会话。压缩会缩小活跃的对话，但完整事件历史会留着供搜索。
- **恢复后子代理输出不见了。** 子代理对话在子代理完成时保存。如果父代理在子代理进行中被中断，最新快照就是上一个 checkpoint 存下的内容。

## 另请参阅

- [历史搜索](history-search.md)：对会话历史的 FTS、语义和混合搜索。
- [配置](configuration.md)：压缩配方和会话相关参数。
- [编程式用法](programmatic-usage.md)：用 Python 驱动 Agent 和引擎。
- [参考 / Python API](../reference/python.md#会话)：`SessionReader` / `SessionStore` 签名。
- [概念 / 历史与压缩](../concepts/modules/history-and-compaction.md)：压缩的工作方式。
