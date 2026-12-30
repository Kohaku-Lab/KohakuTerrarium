---
title: 词汇表
summary: 文档里用到的术语，用大白话解释。
tags:
  - concepts
  - glossary
  - reference
---

# 词汇表

KohakuTerrarium 里这些词是什么意思。读文档时被某个词卡住了，就来这里查。每一条都链到完整的概念文档。

<a id="creature--creature"></a>

## Creature / 生物

一只自成一体的 Agent，是 KohakuTerrarium 里的一等抽象。生物有控制器、工具、触发器、（通常还有）子代理、输入、输出、一个对话，还可以带插件。它可以单独运行，也可以放进生态瓶。完整说明：[什么是 Agent](foundations/what-is-an-agent.md)。

## Controller / 控制器

生物内部的推理循环。它从队列里取事件，让 LLM 回答，派发回答里带的工具和子代理调用，把结果当新事件喂回去，再决定要不要接着转。大脑是 LLM；控制器是让它能持续行动的那个循环。完整说明：[控制器](modules/controller.md)。

## Input / 输入

外界把用户消息交给生物的方式。说白了就是一种特定的触发器：标着 `user_input` 的那种。内置的有 CLI、TUI 和 `none`（只靠触发器干活的生物）；音频 / ASR 是可选的自定义模块，要自己启用。完整说明：[输入](modules/input.md)。

## Trigger / 触发器

不靠用户输入就能叫醒控制器的东西。定时器、空闲检测、webhook、频道监听、监控条件都算。每个触发器把 `TriggerEvent` 推进生物的事件队列。完整说明：[触发器](modules/trigger.md)。

## Output / 输出

生物怎么对外输出。路由器接收控制器发出的一切（文字片段、工具活动、Token 用量），分发到一个或多个输出端（sink）：stdout、TTS、Discord、文件。完整说明：[输出](modules/output.md)。

## Tool / 工具

LLM 能带参数调用的一项有名字的能力。shell 命令、改文件、网页搜索都是。工具也可以是消息总线、状态句柄或嵌套的 Agent，调用背后到底做什么，框架不管。完整说明：[工具](modules/tool.md)。

## Sub-Agent / 子代理

父生物为一件范围明确的任务创建的嵌套生物。它有自己的上下文，工具（通常）是父生物的一部分。概念上它也是工具：在 LLM 看来，调用子代理和调用任何工具没区别。完整说明：[子代理](modules/sub-agent.md)。

## TriggerEvent

所有外部信号进来时用的同一种信封。用户输入、定时器到点、工具完成、频道消息、子代理输出，全都变成 `TriggerEvent(type=..., content=..., ...)`。一种信封，代码路径就只有一条。完整说明：[组合一个 Agent](foundations/composing-an-agent.md)。

## Channel / 频道

有名字的广播管道。每个订阅者都收到上面发的每一条消息；在[团队](#graph--团队)这一层没有排队消费这回事。频道要么在某只生物私有的对话里，要么在团队共用的环境（environment）里。生物之间通信，靠的就是 `send_channel` 工具加 `ChannelTrigger`。完整说明：[频道](modules/channel.md)。

<a id="output-wiring--输出接线"></a>

## Output wiring / 输出转发

框架层面的一项配置：把生物每轮结束时的输出送到别处。在生物配置里用 `output_wiring:` 声明；每轮结束时，框架往列出的每只目标生物的事件队列里发一个 `creature_output` `TriggerEvent`。不用调用 `send_channel`，也不经过频道：走的是和其他触发器一样的事件路径。固定的流水线用输出转发；有条件的、广播的、旁观类的流量留给频道。完整说明：[生态瓶使用指南的输出转发一节](../guides/terrariums.md#输出转发)。

<a id="creature_output-事件型别"></a>

## creature_output（事件类型）

每轮结束时，框架为 `output_wiring` 的每一项发出的 `TriggerEvent` 类型。context 里带 `source`、`target`、`with_content`、`source_event_type`，以及按来源生物分别计数的 `turn_index`；来源没跑完那一轮、或什么都没说时，还多一个 `note`。接收方生物上的插件通过普通的 `on_event` hook 看到它。

<a id="session--会话"></a>

## Session / 对话

每只生物**私有**的状态：它的记忆、私有频道、TUI 引用、正在运行的任务的存储。序列化到 `.kohakutr` 文件。每个生物实例一个对话。完整说明：[Session 与 Environment](modules/session-and-environment.md)。

## Environment / 环境

整个生态瓶**共用**的状态：共享频道注册表，加一个可选的共享上下文字典。生物默认私有，显式声明才共享：它只看得到自己明确收听的共享频道。完整说明：[Session 与 Environment](modules/session-and-environment.md)。

## Memory / 记忆

生物的笔记：用 `memory` 工具写下的、有名字的短文本。旧消息被摘要时，笔记不会被改写：原文跟在摘要后面，合计大约 2,000 个 token 为止；放不下的只附开头，或只列名字和第一行，需要时再读。你可以在“记忆”面板里或用 `/memory` 查看和修改。笔记属于一个对话；*团队*笔记由团队里所有生物共用，*长期*笔记（kept）在以后的对话里也有，通常是在同一个项目目录里开的对话。完整说明：[历史与压缩](modules/history-and-compaction.md#生物的记忆)。

## Slip / 纸条

放在某条消息旁边、给模型看的文字，你看到的聊天里没有。KT 用纸条告诉生物：你改了一条笔记、你的几条消息是分开发的、“立即发送”打断了哪项工作，或者你现在是从聊天应用写过来的；插件用 `PluginContext.add_slip()` 添加纸条。

## Plugin / 插件

改模块之间**连接处**的代码，而不是 fork 一个模块。一个 `BasePlugin` 类，挂在 `pre_llm_call`、`post_tool_execute` 等 hook 上，也可以往系统提示词里加文字。`pre_*` hook 可以抛 `PluginBlockError` 中止一个操作。完整说明：[插件](modules/plugin.md)。

<a id="skill-mode--skill-模式"></a>

## Skill mode / 技能模式

一个配置项（`tool_doc_mode: brief | standard | full`），决定系统提示词是一开始就带上完整的工具文档（`full`，更大），还是只带名字和一行说明，附简短指引（`standard`）或不附（`brief`），Agent 需要时再用 `info` 展开。纯粹是取舍，别的都不变。完整说明：[提示词聚合](impl-notes/prompt-aggregation.md)。

<a id="framework-commands--框架指令"></a>

## Framework commands / 框架命令

LLM 在一轮中途可以发出的行内指示，用来和框架对话，不用走一次完整的工具往返。它们和工具调用用**同一套语法**：生物配的 `tool_format`（bracket、XML 或 native）是哪种，它们就长什么样。这里说“命令”，指的是意图（和框架对话，而不是运行一个工具），不是说另有一套语法。

`tool_format: bracket` 时如下（`native` 的生物用的是 `info` 和 `skill` 这两个工具）：

- `[/info]tool_or_subagent_name[info/]`：按需加载某个工具或子代理的完整文档。
- `[/read_job]job_id[read_job/]`：读取正在运行或已完成的后台任务的输出（正文里支持 `--lines N` 和 `--offset M`）。
- `[/jobs][jobs/]`：列出正在运行的后台任务（带 ID）。
- `[/wait]job_id[wait/]`：让当前这一轮停下来，等某个后台任务结束。

命令名和工具名共用一个命名空间；“读任务输出”特意叫 `read_job`，免得和读文件的 `read` 工具撞名。

## Studio

[生态瓶](#terrarium--生态瓶)引擎之上的管理层。它是一个 Python 类（`kohakuterrarium.Studio`），分成六个命名空间（`catalog`、`identity`、`sessions`、`persistence`、`editors`、`attach`），管的是每个 UI 和自动化脚本原本都得自己再写一遍的事：查找扩展包、LLM 配置与 API 密钥、运行中对话的生命周期、已保存对话的继续 / 分支 / 导出、工作区里生物和模块的增删改查，以及公布可用的连接策略。网页界面、桌面应用、`kt` 命令行和你自己的 Python 代码都交给 Studio 去做，各自只是它上面的一个适配器。完整说明：[Studio](studio.md)。页面上叫 **Studio** 的那一页，是你[培养和修改自己的生物](../guides/raising-creatures.md)的地方。

## Terrarium / 生态瓶

运行时引擎，进程里所有在运行的生物都住在里面。单独一个 Agent，在引擎里是只有一只生物的[团队](#graph--团队)；多生物团队是用频道连起来的连通图。引擎管生物的增删改查、频道的增删改查、输出转发、[热插拔](#hot-plug--热插拔)，还有团队变化后跟着更新的拓扑和对话记录（[自动拆分 / 自动合并](#auto-split--auto-merge--自动拆分--自动合并)）。它**不**调用 LLM，也没有自己的推理循环，这些都在生物身上。它决定的是结构：哪些生物在同一个连通分量里、哪份对话记录对应哪个团队、每轮结束的输出送到哪。生物不知道自己在生态瓶里；同一份配置照样能单独运行。完整说明：[生态瓶](multi-agent/terrarium.md)。

## Recipe / 配方

一个 YAML 配置文件，按指定的多生物阵容填充一个全新的[生态瓶](#terrarium--生态瓶)引擎。引擎本身一直都在；配方只是一串“加这些生物、声明这些频道、连这些边、可选地把某一只提为 [root](#root--root-关键字)”。保存下来的对话有自己的团队和配置：继续它时不会再读配方，所以改配方只影响新对话。

<a id="graph--图"></a>

## Graph / 团队

[生态瓶](#terrarium--生态瓶)引擎里的一个连通分量：一组至少能通过一条频道路径连上的生物。两只毫无关系的生物分属两个团队；在它们之间拉一条频道，两个团队就合并（对话历史也并到一起）。删掉两半之间最后一条频道，团队就拆开（历史复制给两边）。团队是对话的单位：同一个团队里的生物看到的是同一个 `.kohakutr` 文件。完整说明：[生态瓶](multi-agent/terrarium.md)。

## Root / Root 关键字

生态瓶配方（`terrarium.yaml`）里的 `root:` 关键字，指定团队里哪个节点是代表用户的[特权生物](#privileged-node--特权生物)。配方加载器把它标为特权，开一条 `report_to_root` 频道并让其他每只生物都能往上面发言，让它收听其他所有频道，再把它挂成面向用户的界面（TUI / CLI / 网页）。“root”是配置上的约定，不是另一种运行时类型；运行时它就是一只按标准方式接好、面向用户的特权生物。完整说明：[特权生物](multi-agent/privileged-node.md)。

<a id="privileged-node--特权节点"></a>

## Privileged node / 特权生物

可以用[团队工具](#group-tools--团队工具)改整个[团队](#graph--团队)的生物：所有本身没有特权的生物，以及所有频道。普通生物只能改自己下面那支队伍，也就是它创建的帮手和帮手们再创建的。用户加进来的生物有特权；由别的生物创建的没有，而且帮手数量有上限；配方里的 [`root:`](#root--root-关键字) 节点和标了 `privileged: true` 的成员有特权。特权是运行时生物句柄的属性，不属于底层的 Agent 配置；同一份配置可以在一个生态瓶里带特权运行，在另一个里不带。完整说明：[特权生物](multi-agent/privileged-node.md)。

<a id="group-tools--组工具"></a>

## Group tools / 团队工具

从[团队](#graph--团队)内部查看或修改团队的内置工具：`group_status`、`group_send`、`group_add_node`、`group_remove_node`、`group_control_node`、`group_channel`、`group_wire`。每只生物都有，用在自己那支队伍上；[特权生物](#privileged-node--特权生物)用在整个团队上。帮手名额为 0 的生物没有 `group_add_node`。每次改动都发一个 `EngineEvent`，让旁观者和运行时提示词保持同步。完整说明：[内置功能](../reference/builtins.md)。

## Hot-plug / 热插拔

在运行中的[生态瓶](#terrarium--生态瓶)里加减生物、频道或输出转发，**不用重启**。后续的事引擎处理：新加的东西注入触发器、挂上持久化；移除的拆掉触发器，必要时[自动拆分](#auto-split--auto-merge--自动拆分--自动合并)。可以在代码里直接调（`Terrarium.add_creature`、`connect`、`disconnect`），也可以由生物调用[团队工具](#group-tools--团队工具)。

## Bud / 芽体

在同一个[团队](#graph--团队)里从另一只生物分化出来的生物。它带着对方到那一刻为止的聊天记录、设置和笔记，之后自己往下走。完整说明：[一只生物分化成两只](../guides/become-two.md)。

## Drive

带负责人、状态和历史的一个目标，存在对话旁边。引擎不断叫醒它的生物，直到目标达成、卡住或被暂停。`/goal` 就能建一个。完整说明：[目标](../guides/goal.md)和 [Drive](multi-agent/drive.md)。

## Gems

照看你整个 KT 的生物：每天自己醒来，看得到每个项目和对话，会自己开工，记日记，在页面、手机或聊天软件里找到你。完整说明：[Gems](../guides/gems.md)。

## Symbiont / 共生者

KT 外面的 Agent（比如 Claude Code 或 Codex），人在自己的窗口里，却能在某个对话里占一个位子，或者管理整个 KT。完整说明：[共生者](../guides/symbionts.md)。

## Pearl / 珍珠

生物做出来、能留下来的东西：画布上一个能运行的网页、一份文档、代码或图片，带着各个版本。完整说明：[画布](../guides/canvas.md)。

## Place / 干活的地方

生物的工具不在它的 KT 上、而在别处干活时，那个别处：SSH 服务器、容器，或一台主动连进来的电脑。生物本身留在原地。完整说明：[在服务器或容器里工作](../guides/work-elsewhere.md)。

<a id="auto-split--auto-merge--自动分裂--自动合并"></a>

## Auto-split / Auto-merge / 自动拆分 / 自动合并

拓扑变化影响到连通性时，引擎的应对。`connect` 跨了两个团队时，引擎合并它们：把两边的 environment 并起来，两份对话记录复制进一个合并后的 store，用 `parent_session_ids` 记血缘。`disconnect`，或移除生物 / 频道，切断了两半之间唯一的路径时，引擎拆开团队：每一边分配一个新 environment，把频道触发器对着新 env 重新注入，对话记录复制给每一边。这些全自动完成；旁观者会在 `EngineEvent` 通知里看到新的团队 id 出现。

<a id="package--套件"></a>
<a id="package--扩展包"></a>

## Package / 扩展包

一个可安装的目录，装着生物、生态瓶、自定义工具、插件、LLM 预设和 Python 依赖，由 `kohaku.yaml` 清单描述。用 `kt install` 装到 `~/.kohakuterrarium/packages/`。在配置和命令行里用 `@<pkg>/<path>` 引用。完整说明：[扩展包](../guides/packages.md)。

## kt-biome

官方的开箱即用扩展包，内置一批好用的生物、生态瓶和插件。它和 KT 分开维护，以扩展包的形式安装：可以直接使用，也可以在它上面修改。见 [github.com/Kohaku-Lab/kt-biome](https://github.com/Kohaku-Lab/kt-biome)。

<a id="compose-代数"></a>

## Compose algebra / 组合代数

一小组运算符（`>>` 顺序、`&` 并行、`|` 后备、`*N` 重试、`.iterate` 异步循环），用来在 Python 里把 Agent 串成流水线。只是写起来方便的语法糖，前提是 Agent 本来就是一等的 async Python 值。完整说明：[组合代数](python-native/composition-algebra.md)。

## MCP

Model Context Protocol，把工具开放给 LLM 的一个外部协议。KohakuTerrarium 通过 stdio、streamable HTTP 或旧式 HTTP/SSE 连接 MCP 服务器，发现它们的工具，再通过元工具（`mcp_call`、`mcp_list`……）交给 LLM。完整说明：[MCP](../guides/mcp.md)。

## Compaction / 压缩

上下文快满时，在后台把旧的轮次摘要掉。不阻塞：摘要器干活时控制器照常运行，新摘要原子地换上去，不用等这一轮结束。完整说明：[非阻塞压缩](impl-notes/non-blocking-compaction.md)。

<a id="laboratory-lab--laboratorylab"></a>

## Laboratory (Lab) / 实验室

Studio 和生态瓶之间的网络层，让一台主机能协调远程 worker 上的生物。基于 WebSocket，用自定义的二进制信封，文件内容和对话事件原样传输。按设计，Studio 和生态瓶察觉不到 Lab 的存在。完整说明：[多台机器怎么连在一起](laboratory.md)。

## Host / 主机

运行 `kt serve start --mode lab-host` 的进程。它带着 Studio 和 HostEngine（Lab 的服务端），接受 worker 连接，自己也运行生物：它就是节点 `_host`。其他服务器也都是主机，只是没有给 worker 连接的地址。

<a id="worker--工作节点"></a>

## Worker

运行 `kt lab-client` 的进程。生物在它上面运行，再通过 Lab 适配器开放给主机。它有自己的文件系统、自己的配置目录，最好还有自己的凭据存储。

## Node / 节点

主机或 worker，也就是任何说 Lab 协议的进程。用 `node_id` 寻址（主机是 `_host`，worker 是客户端的 `--name`）。

## Adapter / 适配器

注册在节点上、处理一个或多个 APP 命名空间的类。每个 Lab 功能在 worker 那一侧就是一个适配器：`TerrariumRuntimeAdapter`（引擎操作）、`TerrariumSessionAdapter`（历史和继续）、`TerrariumFilesAdapter`（文件 IO）、`StudioIdentityAdapter`（每个节点的凭据）……

## Cluster / 集群

跨节点连在一起、合成一个多生物团队的几个团队。记录在 `MultiNodeTerrariumService._cluster_links` 里。列表、历史、聊天和继续，在用户看来都把整个集群收成一个对话。

## Mirror / 镜像

worker 的记录文件在主机上的副本。worker 上的 `SessionEventTee` 通过 `terrarium.session.sync` APP 命名空间推送 meta 和事件，主机的 `SessionMirrorWriter` 写入。Studio 的所有读取接口都从镜像取数据。

## 延伸阅读

- [概念](README.md)：完整的章节地图。
- [什么是 Agent](foundations/what-is-an-agent.md)：更完整的讲法，把上面大部分词放在一起介绍。
- [适用范围](boundaries.md)：上面这些东西什么时候可以不用。
