---
title: 框架内部机制
summary: 运行时是怎么拼起来的：事件队列、控制器循环、执行器、子代理管理器和插件层。
tags:
  - dev
  - internals
---
# 框架内部机制

这是运行时在实现层面的地图，分成三层：生物运行时、生态瓶引擎、Studio/API 管理层。默认你一边看这篇，一边开着 `src/kohakuterrarium/`。`../concepts/` 下的概念文档讲**为什么**这么设计，这篇讲东西**在哪里**。

下面的流程分三组：

1. **Agent 运行时**：生命周期、控制器循环、工具流水线、子代理、触发器、提示词组装、插件、等待模型服务。
2. **持久化与记忆**：对话记录的持久化、上下文压缩。
3. **生态瓶、Studio 与适配层**：图运行时、频道、environment 和 session 的区别、Studio 管理门面、API/CLI 适配层、组合代数、扩展包系统、MCP、机器与进程、服务器、保留登录的浏览器。

最后一节[跨流程不变量](#跨流程不变量)收集了整个系统都要遵守的规则。

---

<a id="1-agent-runtime"></a>

## 1. Agent 运行时

### 1.1 Agent 生命周期（独立生物）

CLI 入口是 `cli/run/run.py:run_agent_cli()`。它先校验配置路径，选一种 I/O 模式（`cli` / TUI），之后的事全交给生态瓶引擎：`Terrarium(pwd=…)` 加 `engine.add_creature(…)`（配方则用 `engine.apply_recipe(…)`），再把引擎交给 `run_engine_with_rich_cli()` / `run_engine_with_tui()`。如果你把 KT 嵌进自己的程序，直接用 `await Agent.build(…)` 构造 Agent。

`Agent.__init__`（`src/kohakuterrarium/core/agent/assembly.py`）按固定顺序做 bootstrap：`_init_llm`、`_init_registry`、`_init_executor`、`_init_plugins`、`_init_subagents`、`_init_output`、`_init_skills`、`_init_controller`、`_init_input`、`_init_user_commands`、`_init_triggers`。这个类由一组 mixin 拼成，一个关注点一个 mixin，各管什么见 `core/agent/README.md`。

registry 初始化分三步：接上生物声明的工具；去掉当前供应商不支持的 provider-native 工具；再自动注入这个供应商声明的 provider-native 工具，生物明确退出的除外。

`await agent.start()`（`core/agent/startup.py`）依次做这些事：启动输入和输出模块，有 TUI callback 就接上，启动 trigger manager，接好完成回调，在一旁开始连接 MCP 服务器（`core/agent/mcp_start.py`），初始化 `CompactManager`，加载插件，发布 session info，最后启动终止条件检查器。

`await agent.run_forever()`（`core/agent/turn/drive.py`）是自主运行的主循环：如果是继续之前的对话，先重放记录里的事件；然后恢复触发器，发出启动事件（startup trigger），进入循环：`event = await input.get_input()` → `_process_event(event)`。（`agent.run(content)` 不是这个循环，它是带类型的单轮驱动，返回 `TurnResult`；`run_stream` 是它的流式版本。）`stop()` 按相反顺序把一切拆掉。Agent 持有：`llm`、`registry`、`executor`、`session`、`environment`、`subagent_manager`、`output_router`、`controller`、`input`、`trigger_manager`、`compact_manager`、`plugins`。

概念层面的讲解见 [concepts/foundations/composing-an-agent.md](../concepts/foundations/composing-an-agent.md)。

<a id="12-controller-循环和事件模型"></a>

### 1.2 控制器循环和事件模型

所有东西都以 `TriggerEvent`（`core/events.py`）的形式流动。字段：`type, content, context, timestamp, job_id?, prompt_override?, stackable`。类型有 `user_input`、`idle`、`timer`、`context_update`、`tool_complete`、`channel_message`、`monitor`、`error`、`startup`、`shutdown`。

事件的生产者都把事件交给 `agent.post_event(event)`，它在返回之前就把事件放进这个 Agent 的 `EventInbox`（`core/incoming/inbox.py`）。一个 Agent 的循环（`core/loop/host.py`）用最先到的事件开一轮；一轮取哪些事件由 `core/agent/turn/choosing.py` 决定，`core/agent/turn/mid_turn.py` 在两次请求之间写下加入这一轮的消息。可堆叠（stackable）的事件合并成一条 user message。不可堆叠的事件和被 await 的 `run()` 各占一轮，而且只挡住同一个发送者在它之后发来的事件。如果正等着切换工作目录，在切换请求之后到达的事件会留到新目录里处理。

客户端要为一个事件显示什么，就挂在事件的 `event.notice`（`EventNotice`）上，某一轮取走这个事件时才发出。在那之前，事件属于 `agent.waiting_events`，列表每次变化都以 `event_queue` activity 发布。每条不是来自用户的消息，在对话日志里有一行 `inbound_message`：模型读到的原文，加上这条 notice。`session/history/inbound.py:as_shown` 把它转成客户端要画的那一行。等待列表不写进日志，所以重放出来的顺序就是当时实际看到的顺序。

一轮里下一步做什么，由库 `karyo` 的核心决定，它没有时钟也没有 task。`Loop`（`core/loop/host.py`）站在它外面，让生物做每一步；子代理也用同一个循环（见 `core/loop/README.md`）。每一轮：

1. 选出事件、记录并显示，写成消息（`core/agent/turn/steps/opening.py`）。
2. 问模型（`core/agent/turn/steps/rounds.py`），流进来的同时就解析工具 / 子代理 / command 区块。
3. 每个调用各开一个 `asyncio` task：native 调用等回答写完后一起启动，文本格式的调用在自己的块闭合时就启动。
4. 回答完整、direct 调用都结束后，按调用的顺序写下结果，以及队列里等着的事件。
5. 还有东西要读就再问一次，否则结束这一轮（`core/agent/turn/steps/closing.py`）。

见 [concepts/modules/controller.md](../concepts/modules/controller.md) 和[流解析器的实现笔记](../concepts/impl-notes/stream-parser.md)。

<a id="13-tool-执行流水线"></a>

### 1.3 工具执行流水线

流解析器（`parsing/`）按配置的 `tool_format` 识别工具块，识别到就发事件。格式有三种：native（默认，用 LLM 供应商自己的 function calling 封装）、bracket（`[/bash]@@command=ls\n[bash/]`）、XML（`<bash command="ls"></bash>`）。每个识别出的工具经 `executor.submit_from_event()` 变成一个 executor task。

执行器（`core/jobs/executor.py`）保存 `{job_id: asyncio.Task}`，每次调用都建一个 `ToolContext`，里面有 `working_dir`、`session`、`environment`、文件 guard、文件读取状态表、job store 和 Agent 名字。

三种模式：

- **Direct**：在同一轮里 await 完。工具没写 `execution_mode` 就是这种。结果凑成一批，进下一个控制器反馈事件。
- **Background**：调用里写 `run_in_background=true`。task 继续跑，完成时再发一个 `tool_complete` 事件。命令（`moves_to_background`）会先在当前轮里停 `Executor.start_seconds`，让模型读到它启动得怎么样。
- **Stateful**：跨好几轮一直开着的工具。它结束时不会自己开启新的一轮。

不变量（由 `core/agent/tools/dispatch.py` 和 `core/jobs/executor.py` 保证）：

- native 调用在回答写完时启动。用文本格式时，工具块一解析完就启动，LLM 同时接着写。
- 同一个回答里的工具并行跑。
- 标了 `is_concurrency_safe = False` 的工具，direct 调用按它们在同一个回答里的顺序执行（`core/jobs/call_order.py`），安全的工具照常并行。后台调用会等写在它前面的那些，但不挡任何调用。
- provider-native 工具只是告诉供应商有这个工具，永远不经工具运行器执行。
- LLM 的流式输出从不因为工具在执行而被阻塞。

见 [concepts/modules/tool.md](../concepts/modules/tool.md) 和 [impl-notes/stream-parser.md](../concepts/impl-notes/stream-parser.md)。

<a id="14-sub-agent-分发"></a>

### 1.4 子代理派发

子代理由 `modules/subagent/manager.py:spawn` 创建。子代理不能再创建子代理，所以没有深度设置。新的 `SubAgent`（`modules/subagent/base.py`）沿用父代理的工具、LLM 和工具格式，跑在自己的 `Controller` 和 `Executor` 上。每一步发生什么、什么时候会在某一步被叫停，见 `modules/subagent/README.md`。

后台子代理的结果和工具结果一样，以 `tool_complete` 事件送回父代理。

共享的迭代预算在 `SubAgentManager._resolve_child_budget` 里决定：有 `budget_allocation` 就给子代理新建一份预算；否则看 `budget_inherit`，父代理有预算对象就复用它。

见 [concepts/modules/sub-agent.md](../concepts/modules/sub-agent.md)。

<a id="15-trigger-系统"></a>

### 1.5 触发器系统

`modules/trigger/base.py` 定义 `BaseTrigger`：一个不断 yield `TriggerEvent` 的 async generator。持久化靠 `to_resume_dict()` / `from_resume_dict()`。

内置的有 `TimerTrigger`、`SchedulerTrigger`、`ChannelTrigger` 和 `ContextUpdateTrigger`。`TriggerManager`（`core/trigger_manager.py`）用一个 dict 管着触发器和它们的后台 task。启动时每个触发器起一个 task，反复调用 `wait_for_trigger()`，把事件推进 Agent 的队列。`CallableTriggerTool`（`modules/trigger/callable.py`）把每个通用触发器类包成工具，Agent 运行时就能热插触发器。

继续对话时，触发器状态从记录存储里的 `state[agent:triggers]` 重建。

见 [concepts/modules/trigger.md](../concepts/modules/trigger.md)。

<a id="16-prompt-聚合"></a>

### 1.6 提示词组装

`prompt/aggregator.py:aggregate_system_prompt` 拼出最终的系统提示词：先是 `system.md`，用 `render_template_safe` 渲染（未定义的变量变成空字符串）；后面只加对这只生物确实存在的框架段落。讲频道和团队的那段文字来自 `terrarium/runtime_prompt.py`，图一变它就重新生成；已经读过提示词的模型会被告知差别。

各部分之间用两个换行连接。`system.md` 里绝不能放工具列表、工具调用语法或完整的工具文档；这些由框架自动拼进去，或者用 `info` 工具按需读取。

见 [impl-notes/prompt-aggregation.md](../concepts/impl-notes/prompt-aggregation.md)。

<a id="17-plugin-系统"></a>

### 1.7 插件系统

插件只有一个基类 `BasePlugin`（`modules/plugin/base.py`），由 `bootstrap/plugins.py` 加载，由 `modules/plugin/` 里的 manager 运行。

**提示词贡献**（`get_prompt_content`、`presentation_contribution`）由 manager 按优先级收集，组装提示词时由 aggregator 放进去。工具清单、工具指引、skills 和 group 这几段是框架自带的部分，不是插件。

**生命周期 hook** 挂在 Agent 的各个事件上。manager 每次调用 hook 前都先看 `should_apply` / `applies_to`；插件可以提供控制器命令和终止条件检查器；`pre_*` hook 抛出 `PluginBlockError` 就是否决。

LLM 之后是一条改写链：插件可以改写最终的 assistant 文本，改写后运行时发一个 `assistant_message_edited` activity 事件，方便审计。

扩展包在 `kohaku.yaml` 里声明插件；`config.plugins[]` 里列出的插件在 Agent 启动时加载。

见 [concepts/modules/plugin.md](../concepts/modules/plugin.md)。

### 1.8 等待模型服务

`llm/recovery/outage.py` 把故障分成两类：会自己过去的（连不上、服务过载、知道何时解除的限流），和要有人处理的（没额度、密钥错误）。碰到前一类，这一轮不会失败：生物的 `OutageDesk`（`core/recovery/outage.py`）把它接住，每次多等一会儿再问；同一进程里等同一个服务的生物轮流去问。子代理在它所属生物的 desk 上等。客户端从 `service_outage` activity 读到状态，可以结束等待，也可以让它立刻再问。等待期间，工作的各种时限暂停计时（`utils/timing/work_clock.py`）。一个供应商最多等多久是一项设置（`llm/profiles/outage.py`）。

请求发出去了、还没有回应，是另一回事：什么都没出错。20 秒后生物的 `SilenceDesk`（`core/recovery/silence.py`）以 `service_silence` activity 告知这一点，对请求本身什么也不做。生物或子代理的每个请求，都由 `chat_with_recovery` 在那里开一条记录，收到第一个字或第一个工具调用就关掉。这期间服务在做什么，由供应商通过 `llm/stream/signs.py` 报告：请求发出了、有字节进来了、模型在思考。前两项由 `sign_hooks` 的 hook 直接从连接上读，因为 SDK 会把 keep-alive 丢掉。供应商如果会自己对出错的服务重试，就用 `tell_again` 报告，客户端马上能看到。外部生物的请求不经过 KT，所以由它的 `ExternalHost`（`external/host/waiting.py`）在一轮开始时、以及最后一个在跑的调用结束后开一条记录。

---

<a id="2-persistence--memory"></a>

## 2. 持久化与记忆

<a id="21-session-持久化"></a>

### 2.1 对话记录的持久化

一份对话记录就是一个 `.kohakutr` 文件，底层是 KohakuVault（SQLite），格式版本 4（`session/store/lifecycle/version.py`）。旧格式的文件会在旁边转换出一个新文件（`session/migrations/`），原文件保持不变。表（`session/store/lifecycle/tables.py`）有：`meta`、`state`、`events`（只追加）、`channels`（消息历史）、`subagents`（子代理销毁前的快照）、`jobs`、`messages`（模型看到的内容，每次改变一行）。搜索索引单独放在 `.kt-search` 里的一个文件（`session/search/beside.py`）。二进制 artifact 放在数据库旁边的 `<session>.artifacts/`，由 `llm/media/stored.py` 管理。

这些时候会写盘：

- 每次工具调用、文本 chunk、触发器触发、Token 用量上报（事件日志）；
- 聊天记录每次改变时（一行，记下留下哪些、新增哪些）；
- 记忆变化时；
- 频道发言时。

继续对话（`session/resume/resume.py`）的步骤：加载 `meta`，逐个 Agent 加载最新的聊天记录，恢复记忆和状态，恢复触发器，把事件重放给输出模块（用来往回翻看），重新接上子代理的对话。没法恢复的状态（打开的文件、LLM 连接、TUI、asyncio task）按配置重建。

`session/search/index.py` 加 `session/search/models/embedding.py` 在事件日志上提供 FTS5 和向量搜索。embedding 供应商有 `model2vec`、`sentence-transformer`、`api`。向量和事件块存在一起，用于混合搜索。

见 [impl-notes/session-persistence.md](../concepts/impl-notes/session-persistence.md)。

### 2.2 上下文压缩

每次回答之后和每一轮结束时，都会问一次 `core/compact/manager.py:CompactManager`。`should_compact()` 检查下一个请求是否超过 `max_context` 的 80%（用 `compact.threshold` 和 `compact.max_tokens` 调整）。超过的话，一个 `CompactRound`（`core/compact/round.py`）发出 `compact_start` activity 事件，起一个后台 task 跑负责总结的 LLM（`core/compact/writing.py`：先用为压缩指定的模型，没指定或它失败时用生物自己的模型），再以原子方式把摘要接进上下文。活动区，也就是最近 `keep_recent_turns` 轮，永远不会被总结。

总结期间如果有人编辑了正被总结的消息，这份摘要作废；期间新增的消息排在摘要后面。完整的理由见 [impl-notes/non-blocking-compaction.md](../concepts/impl-notes/non-blocking-compaction.md)。

---

<a id="3-multi-agent--serving"></a>

## 3. 多生物与服务

<a id="31-terrarium-引擎"></a>

### 3.1 生态瓶引擎

`terrarium/engine/engine.py:Terrarium` 是运行时引擎，一个进程一个，承载所有生物。引擎持有：

- `_topology: TopologyState`：纯数据的图模型（`terrarium/graph/topology.py`），记录哪些生物在哪个图里、有哪些频道、谁收听谁发言。
- `_creatures: dict[str, Creature]`：运行中生物的包装对象（`terrarium/creature/host.py`）。
- `_environments: dict[str, Environment]`：每个图一个，里面放 `shared_channels`。
- `_session_stores: dict[str, SessionStore]`：每个挂了记录存储的图一个。
- `_subscribers: list[_Subscriber]`：`EngineEvent` 的发布订阅。

独立 Agent 就是只有一只生物的图；配方是带频道的连通图。`Terrarium.with_creature(config)` 是单只生物的快捷方式；`Terrarium.from_recipe(recipe)` 通过 `terrarium/recipe/loader.py:apply_recipe` 走一遍 `TerrariumConfig`：声明频道，给每只生物加一个 direct 频道，声明了 root 就加 `report_to_root`，接好收听和发言的边，全部启动。生物只能通过自己的频道，以及系统提示词里（可选的）拓扑提示，知道自己在一个生态瓶里。

**频道注入。** 生物加入一个图，而图里有它要收听的频道时，`terrarium/channels/channels.py:inject_channel_trigger` 往它的 `trigger_manager` 里加一个 `ChannelTrigger`。分层模型里只有这一处允许向下注入：图里的生物确实知道自己有同伴（它必须知道），但只能通过引擎给它的 handle 接触。单独的生物什么都不会被注入。

**热插拔。** 拓扑可以在运行时改。`Terrarium.connect(a, b, channel=...)` 可能把两个图合并：两边的 environment 取并集，频道归到一起，挂着的记录存储由 `terrarium/session/coord.py:apply_merge` 合成一份。`Terrarium.disconnect` 可能把一个图拆开：`apply_split` 把原来的记录给两边各复制一份。`terrarium/graph/topology.py` 里的纯数据拓扑修改函数返回 `TopologyDelta`，由它的 `kind in {"nothing", "merge", "split"}` 决定怎么更新运行中的对象。

**记录的合并与拆分。** 一份对话记录对应图的一个连通分量。拓扑变了但图的成员没变时，继续用原来的存储。两个分支都在 `terrarium/session/coord.py` 里实现，并发出 `TOPOLOGY_CHANGED` 事件。

**事件总线。** `terrarium/events.py:EngineEvent` 报告结构上发生的事：拓扑和输出转发的变化、生物的生命周期、频道消息、Drive，以及某只生物是否正在某一轮里。单只生物的文本、工具活动和错误走 `Creature.run_stream` / `Creature.attach`。`Terrarium.subscribe(filter)` 返回一个 async iterator，给出匹配 `EventFilter` 的事件。每个订阅者有自己的队列；取消 iterator 就退订。

HTTP 路由这一侧走 `api/deps.py:get_service()`，以及 Studio 的路由和 session 模块。

见 [concepts/multi-agent/terrarium.md](../concepts/multi-agent/terrarium.md) 和 [concepts/multi-agent/privileged-node.md](../concepts/multi-agent/privileged-node.md)。

<a id="32-channels"></a>

### 3.2 频道

`core/channel.py` 定义两个基本类型：

- `SubAgentChannel`：队列实现，一条消息只给一个消费者，FIFO。支持 `send` / `receive` / `try_receive`。
- `AgentChannel`：广播。每个订阅者通过 `ChannelSubscription` 拿一个自己的队列。订阅得晚就收不到之前的消息。生物一被设为收听就订阅了，即使它晚些才启动；启动后能读到这期间发来的内容。

频道放在 `ChannelRegistry` 里，挂在 `environment.shared_channels`（整个生态瓶共用）或 `session.channels`（单只生物私有）下。自动创建的频道有：每只生物一个广播频道，以及 `report_to_root`。`ChannelTrigger` 把频道接到 Agent 的事件流上，收到的消息变成 `channel_message` 事件。

见 [concepts/modules/channel.md](../concepts/modules/channel.md)。

### 3.3 Environment 和 Session 的区别

- `Environment`（`core/environment.py`）放整个生态瓶的状态：`shared_channels`、可选的共享 context dict、session 的簿记。
- `Session`（`core/session.py`）放单只生物的状态：私有的频道 registry（或者是 environment 那个的别名）、`scratchpad`、`tui` 引用、`extra` dict。

每个 Agent 实例一个 `Session`。在生态瓶里，environment 由所有生物共享，session 各自私有。生物绝不碰彼此的 session；要共享的状态只能走 `environment.shared_channels`。

见 [concepts/modules/session-and-environment.md](../concepts/modules/session-and-environment.md)。

<a id="34-studio-与适配器层"></a>

### 3.4 Studio 和适配层

`studio/` 是生态瓶引擎之上的管理门面。目录、身份和设置、活动对话、已保存记录的持久化、连接（attach）策略、编辑器流程都归它管。`api/` 路由和 CLI 命令应当把这些策略交给 Studio 的各个命名空间，而不是各写一份。

`api/deps.py:get_service()` 给路由处理函数返回发起请求的账号的 `TerrariumService`；需要这台电脑上的运行时图时，用它的引擎。对话的聊天和控制路由使用 Studio 的 session 模块，语义就是引擎支撑的 `Creature.chat()`。

`serving/` 里是启动辅助（`web.py`、`desktop/`）；隧道（`tunnel/`）和进程级的指标汇总器（`process_metrics.py`）在 `hosting/`。

<a id="35-compose-代数内部实现"></a>

### 3.5 组合代数内部实现

`compose/core.py` 定义 `BaseRunnable.run(input)` 和 `__call__(input)`。组合靠运算符重载：

- `__rshift__`（`>>`）→ `Sequence`；`>>` 右边是 dict 时变成 `Router`。
- `__and__`（`&`）→ `Product`（并行执行）。
- `__or__`（`|`）→ `Fallback`。
- `__mul__`（`*`）→ `Retry`。

普通的 callable 自动包成 `Pure`。`agent()` 构造常驻的 `AgentRunnable`（多次调用共享上下文）；`factory()` 构造 `AgentFactory`，每次调用新建一个 Agent；`step()` 借用运行中引擎里的一只生物。三者都是每问一次就驱动 `Creature.run_stream` 跑一轮。`iterate(x)` 让整条流水线一遍遍地跑，上一遍的输出是下一遍的输入。

有一个 context variable 记着某个值是不是调用者给的：只有调用者给的值，生物才会当斜杠命令读。另一个保存正在记录的 run，每个函数步骤和生物步骤自己登记进去。

见 [concepts/python-native/composition-algebra.md](../concepts/python-native/composition-algebra.md)。

<a id="36-package--extension-系统"></a>

### 3.6 扩展包与扩展系统

安装：`packages/install.py:install_package(source, editable=False)`。三种模式：git clone、本地复制、可编辑安装（放一个 `.link` 指针）。安装到 `~/.kohakuterrarium/packages/<name>/`。

解析：`packages/resolve.py:resolve_package_path("@<pkg>/<sub>")` 顺着 `.link` 指针走，或者直接在目录里找。配置加载器（例如 `base_config: "@pkg/creatures/…"`）和 CLI 命令都用它。

`kohaku.yaml` manifest 声明一个扩展包的 `creatures`、`terrariums`、`tools`、`plugins`、`io`、`triggers`、`skills`、`commands`、`user_commands`、`prompts` / `templates`、`framework_hints`、`llm_presets` 和 `python_dependencies`。

术语：

- **扩展（Extension）**：扩展包提供的一个 Python 模块（工具、插件或 LLM preset）。
- **插件（Plugin）**：生命周期 hook 的一个实现。
- **扩展包（Package）**：可安装的单位，里面可以有上面任意几种，再加配置。

### 3.7 MCP 集成

`mcp/client.py:MCPClientManager.connect(cfg)` 打开一个 stdio 或 HTTP 的 MCP session，调用 `session.initialize()`，用 `list_tools` 发现工具，把结果缓存到 `self._servers[name]`。`disconnect(name)` 负责清理。

每个配置好且连上了的 server 都会注册 meta 工具并刷新提示词里的那一段；第一轮会等这些 server（`McpStart.wait`）。默认（`mcp_tool_listing: compact`）生成一段长度有上限的“Available MCP Tools”，列出每个已连接 server 的名字、instructions 的第一行和怎么进一步查看；设成 `full` 则列出所有 server、工具和参数。运行时的 `mcp_connect` / `mcp_disconnect` 刷新同一段。Agent 用内置的 meta 工具 `mcp_call(server, tool, args)` 调用 MCP 工具，另外还有 `mcp_list` / `mcp_connect` / `mcp_disconnect`。`mcp_list_resources(server)` 和 `mcp_read_resource(server, uri)` 在同一个 session 上按需取资源。

传输方式：`stdio`（子进程，走 stdin/stdout）、`streamable_http`、`http` / `sse`。

### 3.8 机器与进程

`HostNode`（`machines/node/host.py`）是一个账号的引擎（服务器没开账号时就是整台服务器的引擎），同时负责服务它的 worker。默认这个引擎跑在网页服务器旁边的独立进程里（`machines/node/apart/`），进程死了由网页服务器重新拉起；两者之间的通信线路，和 host 与另一台电脑上的 worker 之间的是同一种。

要对某只生物做任何事，都找 `TerrariumService`（`terrarium/service/`），由它查出生物在哪台机器上。在那台机器上执行的是 `studio/node/` 里的一个操作，用 `@node_op` 按名字注册。worker 记录自己的对话，主机为每一份保存副本（`session/sync/`、`session/mirror/`），所以 worker 离线时照样能读、能继续。

见 [concepts/laboratory.md](../concepts/laboratory.md)。

### 3.9 服务器

不论哪种模式，`api/lifespan.py` 都按同一个顺序启动和停止服务器的各个部分。`api/account_mode.py` 管着依赖账号的那些东西，服务器运行中就能开启或关闭账号。`api/routes/` 下的模块声明的是 `api/routing.py` 的 `Router`：FastAPI 到路由第一次被请求时才分析它，几百条路由因此不会拖慢启动。

每个控制台命令都从 `doors.py` 进来，它只依赖标准库：安装不完整时，你看到的是说得清问题的句子。

### 3.10 保留登录的浏览器

一个账号的登录状态放在一个浏览器里（`browser/kept/`），它名下生物的各个对话共用。每个对话拿一份租约，只看得到自己的标签页。最后一个对话结束，浏览器随之关闭；设了自己网络规则的对话单独用一个浏览器。

见 `browser/README.md`。

---

## 跨流程不变量

下面这些规则对上面所有流程都成立。违反任何一条都会出问题。

- **每个 Agent 一次一轮。** 同一时间只跑一轮 LLM，由循环（`core/loop/host.py`）保证。
- **工具并行派发。** 同一个回答里的工具同时跑，只有下一条说的不安全工具例外。一个接一个派发就是 bug。
- **不安全工具的顺序。** 标记为不能并发的工具，direct 调用保持回答里的顺序；否则一次编辑会和写在它后面的测试运行抢跑。
- **绕开 provider-native 工具。** provider-native 工具绝不能进执行器执行。
- **非阻塞压缩。** 上下文的替换是原子的，只发生在两轮之间。控制器绝不会在一次 LLM 调用中途发现消息不见了。
- **事件可堆叠性。** 一串相同的可堆叠事件合并成一条 user message；不可堆叠事件一定会打断这一批。
- **不丢事件。** Agent 的收件箱没有上限；在排队的事件都列在 `agent.waiting_events` 里。
- **生态瓶内的 session 隔离。** 生物绝不碰彼此的 session。共享状态走 `environment.shared_channels`，没有例外。
- **线程读的是副本。** 会话列表在线程里生成，事件循环同时在增减生物、任务、频道和机器。线程要遍历的东西，先一步复制下来（`list(self._jobs.values())`）；可能已经不在的东西用 `.get` 取。
- **构建 creature 时，要读的都已经读好。** 构建 creature 在事件循环上一步做完。它的模块和文件
  会先在线程里查好（`bootstrap/ahead.py`），因为在网络磁盘上，每次访问都可能要来回一趟。
  打开的会话知道自己属于谁；封印用的密钥和用户给的机密，每一步都重新查，从不留着。

改了任何一条流程，都回来把这些核对一遍。
