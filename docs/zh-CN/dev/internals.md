---
title: 框架内部机制
summary: 说明运行时的组装方式：事件队列、控制器循环、执行器、子代理管理与插件封装。
tags:
  - dev
  - internals
---
# 框架内部机制

这篇文档就是运行时地图。建议你一边阅读，一边对照 `src/kohakuterrarium/` 中的代码。`../concepts/` 下的文档解释的是为什么这样设计，这篇只说明内容放在哪里、流程如何运转。

下面的流程分为三组：

1. **Agent runtime**：生命周期、控制器循环、tool pipeline、子代理、触发器、提示词聚合、插件、等待模型服务。
2. **Persistence & memory**：会话持久化、压缩。
3. **Multi-agent & serving**：terrarium runtime、频道、environment 和会话的区别、serving 层、compose 代数、package 系统、MCP、机器与进程、服务器、保留登录的浏览器。

最后还有一节 [跨流程不变量](#跨流程不变量)，专门列出整个系统都必须遵守的硬规则。

---

## 1. Agent runtime

### 1.1 Agent 生命周期（独立生物）

CLI 入口在 `cli/run/run.py:run_agent_cli()`。它会验证配置文件路径、挑一种 I/O 模式 (`cli` / TUI)，然后一切都走 Terrarium 引擎：`Terrarium(pwd=…)` 加 `engine.add_creature(…)` (配方则用 `engine.apply_recipe(…)`)，再把引擎交给 `run_engine_with_rich_cli()` / `run_engine_with_tui()`。程序化嵌入则直接用 `await Agent.build(…)` 构建 Agent。

`Agent.__init__` (`src/kohakuterrarium/core/agent/assembly.py`) 会依固定顺序跑一连串 bootstrap：`_init_llm`、`_init_registry`、`_init_executor`、`_init_plugins`、`_init_subagents`、`_init_output`、`_init_skills`、`_init_controller`、`_init_input`、`_init_user_commands`、`_init_triggers`。这个类由每个主题一个 mixin 组成，各自的用途见 `core/agent/README.md`。

Registry 初始化有三个阶段：接上生物声明的工具、丢掉当前供应商不支持的 provider-native 工具，再自动注入该供应商声明的 provider-native 工具 (除非生物明确退出)。

`await agent.start()` (`core/agent/startup.py`) 会启动输入与输出模块、在需要时接上 TUI callback、启动 trigger manager、接完成事件的 callback、开始在旁边连接 MCP server (`core/agent/mcp_start.py`)、初始化 `CompactManager`、加载插件、发布 session info，最后启动终止条件检查器。

`await agent.run_forever()` (`core/agent/turn/drive.py`) 是自主主循环：如果是恢复，就先重放会话事件、还原触发器、发出 startup trigger，然后进入循环：`event = await input.get_input()` → `_process_event(event)`。(`agent.run(content)` 不是主循环，而是有类型的单轮驱动，返回 `TurnResult`；`run_stream` 是它的流式传输版本。) `stop()` 会反向拆掉每个东西。Agent 拥有这些字段：`llm`、`registry`、`executor`、`session`、`environment`、`subagent_manager`、`output_router`、`controller`、`input`、`trigger_manager`、`compact_manager`、`plugins`。

观念层面的说明请看 [concepts/foundations/composing-an-agent.md](../concepts/foundations/composing-an-agent.md)。

### 1.2 Controller 循环和事件模型

一切都走 `TriggerEvent` (`core/events.py`)。字段：`type, content, context, timestamp, job_id?, prompt_override?, stackable`。类型包含 `user_input`、`idle`、`timer`、`context_update`、`tool_complete`、`channel_message`、`monitor`、`error`、`startup`、`shutdown`。

每个生成事件的地方都调用 `agent.post_event(event)`，它在返回之前就把事件放进 Agent 的 `EventInbox` (`core/incoming/inbox.py`)。一个 Agent 的循环 (`core/loop/host.py`) 以最前面的事件开启轮次；一个轮次取哪些事件由 `core/agent/turn/choosing.py` 决定，`core/agent/turn/mid_turn.py` 在两次请求之间写下加入轮次的消息。可堆叠事件合并成同一条 user message；不可堆叠事件与被等待的 `run()` 有自己的轮次，只会挡住同一个发送者后来的事件。

事件在客户端的显示内容放在 `event.notice` (`EventNotice`)，轮次取走事件时才发出。在那之前它属于 `agent.waiting_events`，每次变动都以 `event_queue` activity 发布。每条不是用户送来的消息，在会话记录里只有一行 `inbound_message`：模型读到的完整文字，加上显示内容；`session/history/inbound.py:as_shown` 把它转成客户端要画的那一行。等待列表不写入记录，所以重放的顺序与当时看到的一致。

轮次中下一步做什么，由函数库 `karyo` 的核心决定，它没有时钟也没有 task。`Loop` (`core/loop/host.py`) 站在它外面，让生物做每一步；子代理也用同一个循环（见 `core/loop/README.md`）。每一轮：

1. 选出事件、记录并显示，写成消息 (`core/agent/turn/steps/opening.py`)。
2. 问模型 (`core/agent/turn/steps/rounds.py`)，流式内容进来时就边剖析工具 / 子代理 / command 块。
3. 每个调用立刻以 `asyncio` task 启动：工具是**在流式输出过程中**启动的，不是等 LLM 讲完才跑。
4. 回答完整、direct 调用都结束后，按调用的顺序写下结果，以及队列里等待的事件。
5. 还有东西要读就再问一次，否则结束这一轮 (`core/agent/turn/steps/closing.py`)。

细节参考 [concepts/modules/controller.md](../concepts/modules/controller.md) 与 [流式 parser 实现笔记](../concepts/impl-notes/stream-parser.md)。

### 1.3 Tool 执行流水线

流式 parser (`parsing/`) 在检测到设置 `tool_format` 里的工具块时就会发出事件：native (默认：LLM provider 自己的 function-calling 包装)、bracket (`[/bash]@@command=ls\n[bash/]`)、或 XML (`<bash command="ls"></bash>`)。每个检测到的工具都会通过 `executor.submit_from_event()` 变成一个 executor task。

Executor (`core/jobs/executor.py`) 把 `{job_id: asyncio.Task}` 存起来，并为每次调用建一个 `ToolContext`，里面有 `working_dir`、`session`、`environment`、file guards、文件读取状态表、job store、Agent 名称。

三种模式：

- **Direct**：在同一轮 await 完成；没有写 `execution_mode` 的工具就是这种。结果会批次塞进下一个控制器反馈事件。
- **Background**：调用时设 `run_in_background=true`。Task 继续跑，完成时发出未来的 `tool_complete` 事件。命令（`moves_to_background`）会先在轮次里停留 `Executor.start_seconds`，让模型读到它怎么启动的。
- **Stateful**：跨好几轮保持打开的工具。它结束时不会自己开始新的一轮。

不变条件 (在 `core/agent/tools/dispatch.py` 与 `core/jobs/executor.py` 里强制)：

- 工具在它的块被 parse 出来的那一刻就启动，不是排队等 LLM 讲完。
- 同一轮的多个工具会并行跑。
- 标记 `is_concurrency_safe = False` 的工具，其直接调用按同一次回答里的顺序运行（`core/jobs/call_order.py`），安全的工具仍然并行。后台的调用会等写在它前面的，但不会挡住任何调用。
- Provider-native 工具会告知供应商，但绝不通过工具运行器运行。
- LLM 流式传输从不会因为工具运行而被卡住。

细节参考 [concepts/modules/tool.md](../concepts/modules/tool.md) 与 [impl-notes/stream-parser.md](../concepts/impl-notes/stream-parser.md)。

### 1.4 Sub-agent 分发

子代理由 `modules/subagent/manager.py:spawn` 生成。子代理不能再生成子代理，因此没有深度设置。新的 `SubAgent` (`modules/subagent/base.py`) 使用父代理的工具、LLM 和工具格式，并有自己的 `Controller` 和 `Executor`。每一步做什么、在那一步被停止时会怎样，见 `modules/subagent/README.md`。

在后台运行的子代理，结果和工具一样以 `tool_complete` 事件送到父代理。

共享的迭代预算由 `SubAgentManager._resolve_child_budget` 决定：`budget_allocation` 创建子代理自己的新预算；否则父代理有预算对象时，`budget_inherit` 重用它。

细节参考 [concepts/modules/sub-agent.md](../concepts/modules/sub-agent.md)。

### 1.5 Trigger 系统

`modules/trigger/base.py` 定义了 `BaseTrigger`：一个会 yield `TriggerEvent` 的 async generator。`to_resume_dict()` / `from_resume_dict()` 负责持久化。

内建触发器包括 `TimerTrigger`、`SchedulerTrigger`、`ChannelTrigger` 与 `ContextUpdateTrigger`。`TriggerManager`（`core/trigger_manager.py`）会维护触发器字典及其对应的后台 task。启动时，它会为每个触发器启动一个 task，不断调用 `wait_for_trigger()`，并将事件推进 Agent 队列。`CallableTriggerTool`（`modules/trigger/callable.py`）会包装通用触发器类，使 Agent 能在运行时热插触发器。

恢复会话时，触发器状态会根据会话存储中的 `state[agent:triggers]`重建。

相关文档见 [concepts/modules/trigger.md](../concepts/modules/trigger.md)。

### 1.6 Prompt 聚合

`prompt/aggregator.py:aggregate_system_prompt` 组出最终的系统提示词：先是 `system.md`，用 `render_template_safe` 渲染（未定义的变量变成空字符串），再加上这只生物真的用得到的框架段落。关于频道与团队的文字来自 `terrarium/runtime_prompt.py`，图变更时重新组合；已读过提示词的模型会得知差异。

这些部分会用双换行拼接。`system.md` 中 **不要自己写** 工具列表、tool call 语法或完整工具文档。这些内容要么由框架自动拼接，要么用 `info` 工具按需获取。

相关文档见 [impl-notes/prompt-aggregation.md](../concepts/impl-notes/prompt-aggregation.md)。

### 1.7 Plugin 系统

只有一个插件类 `BasePlugin`（`modules/plugin/base.py`），由 `bootstrap/plugins.py` 加载，manager 在 `modules/plugin/`。

**提示词贡献** (`get_prompt_content`、`presentation_contribution`) 由 manager 依 priority 收集，aggregate 时由 aggregator 放入；工具列表、工具指引、skills 与 group 块是框架部分，不是插件。

**Lifecycle hook** 挂进 Agent 的事件流。manager 在每次调用 hook 之前评估 `should_apply` / `applies_to`，支持插件提供的控制器命令与终止检查函数，并把 `pre_*` hook 抛出的 `PluginBlockError` 当作否决。

LLM 之后的路径是一条改写链：插件可以改写最终的助手文字，之后运行时会发出 `assistant_message_edited` activity 事件，供审计使用。

包在 `kohaku.yaml` 声明插件；列在 `config.plugins[]` 里的插件会在 Agent 启动时加载。

细节参考 [concepts/modules/plugin.md](../concepts/modules/plugin.md)。

### 1.8 等待模型服务

`llm/recovery/outage.py` 分辨哪些错误会自己过去（连不上、服务过载、有明确结束时间的频率限制），哪些需要人处理（没有额度、密钥错误）。遇到会自己过去的错误时，这一轮不会失败：生物的 `OutageDesk` (`core/recovery/outage.py`) 会留住它，每次等得更久一点再问一次；同一个进程里等同一个服务的生物会轮流问。子代理在它所属生物的 `OutageDesk` 等。客户端从 `service_outage` activity 读到状态，也可以结束等待或立刻再问。等待期间，工作的时间限制会停住 (`utils/timing/work_clock.py`)。每个供应商要等多久是一项设置 (`llm/profiles/outage.py`)。

请求已经发出、还没有回答，是另一回事：没有任何东西出错。生物的 `SilenceDesk` (`core/recovery/silence.py`) 在 20 秒后以 `service_silence` activity 说明，并不改变请求本身。`chat_with_recovery` 在那里登记生物或子代理的每个请求，在第一个字或工具调用时结束。在那之前服务在做什么，由供应商经 `llm/stream/signs.py` 告知：请求发出了、有数据进来、模型在思考。前两项由 `sign_hooks` 的 hook 从连接上读到，因为 SDK 会丢掉 keep-alive。供应商自行再问一次出错的服务时，以 `tell_again` 说明，会立刻显示。外部生物不经 KT 发出请求；它的 `ExternalHost` (`external/host/waiting.py`) 在一轮开始时、以及最后一个运行中的调用结束后登记一个。

---

## 2. Persistence & memory

### 2.1 Session 持久化

一个会话是一个 `.kohakutr` 文件，底下是 KohakuVault (SQLite)，格式版本是 4 (`session/store/lifecycle/version.py`)。较旧格式的文件会在旁边转换成一个新文件 (`session/migrations/`)，原来的文件不变。数据表 (`session/store/lifecycle/tables.py`)：`meta`、`state`、`events` (append-only)、`channels` (消息历史)、`subagents` (销毁前的快照)、`jobs`、`messages` (保存的对话，切成共用的段)。搜索索引是 `.kt-search` 里单独的文件 (`session/search/beside.py`)。二进制 artifact 放在数据库旁边的 `<session>.artifacts/`，由 `llm/media/stored.py` 管理。

写入发生的时机：

- 每次工具调用、文字 chunk、触发器触发、Token 用量发出 (事件日志)，
- 每一轮结束时 (conversation 快照)，
- 记忆改变时，
- 频道 send。

Resume (`session/resume/resume.py`)：加载 `meta`、每个 Agent 的 conversation 快照、还原记忆/state、还原触发器、把事件重放给输出模块 (拿来当 scrollback)、把子代理的对话再接回来。不可恢复的状态 (开着的文件、LLM 连接、TUI、asyncio task) 从 config 重建。

`session/search/index.py` + `session/search/models/embedding.py` 在事件日志上提供 FTS5 与向量搜索。Embedding 供应商：`model2vec`、`sentence-transformer`、`api`。向量跟事件块并排存，以便做混合搜索。

细节参考 [impl-notes/session-persistence.md](../concepts/impl-notes/session-persistence.md)。

### 2.2 上下文压缩

`core/compact/manager.py:CompactManager` 在每次回答之后和每一轮结束时都会被询问。`should_compact()` 会检查下一次请求是否超过 `max_context` 的 80%（可通过 `compact.threshold` 和 `compact.max_tokens` 调整）。触发后，`CompactRound`（`core/compact/round.py`）会先发出一个 `compact_start` activity event，再启动后台 task 运行 summarizer LLM。由 `core/compact/writing.py` 执行：先用为压缩选定的模型，没有选或它失败时用生物自己的模型。summary 会以原子方式插入对话。live zone，也就是最近 `keep_recent_turns` 轮，永远不会被总结。

期间若有人编辑了被总结的消息，就放弃这份 summary；期间新增的消息会留在它后面。完整原因见 [impl-notes/non-blocking-compaction.md](../concepts/impl-notes/non-blocking-compaction.md)。

---

## 3. Multi-agent & serving

### 3.1 Terrarium 引擎

`terrarium/engine/engine.py:Terrarium` 是运行时引擎：每进程一个，托管所有生物。引擎拥有：

- `_topology: TopologyState`：纯数据图模型 (`terrarium/graph/topology.py`)，记录哪些生物共享哪个图、哪些频道存在、谁 listen / send。
- `_creatures: dict[str, Creature]`：运行中的 wrapper (`terrarium/creature/host.py`)。
- `_environments: dict[str, Environment]`：每个图一份；持有 `shared_channels`。
- `_session_stores: dict[str, SessionStore]`：每个挂着 store 的图一份。
- `_subscribers: list[_Subscriber]`：`EngineEvent` 发布订阅。

独立 Agent 是只有一只生物的图；recipe 是用频道连起来的 connected graph。`Terrarium.with_creature(config)` 是独立 Agent 的捷径；`Terrarium.from_recipe(recipe)` 通过 `terrarium/recipe/loader.py:apply_recipe` 走完一份 `TerrariumConfig` (声明频道、为每只生物加一条 direct channel、若有 root 加 `report_to_root`、接 listen / send 边、启动一切)。生物除了通过频道和 (选择性的) 嵌进系统提示词的拓扑提示外，不会知道自己处于生态瓶中。

**频道注入**。当一只生物加入了一个有它要 listen 的频道的图，`terrarium/channels/channels.py:inject_channel_trigger` 会往它的 `trigger_manager` 加一个 `ChannelTrigger`。这是 layer 模型里唯一被允许的向下注入：在图里的生物 *会* 知道自己有同伴 (它得知道)，但只通过引擎给它的 handle。独立生物不会有任何注入。

**热插拔**。拓扑可以在运行时变更。`Terrarium.connect(a, b, channel=...)` 可能合并两个 graph (environment 取并集，频道汇集，挂着的会话存储通过 `terrarium/session/coord.py:apply_merge` 合成一份)。`Terrarium.disconnect` 可能拆 graph (parent session 通过 `apply_split` 复制到两边)。`terrarium/graph/topology.py` 里的纯数据拓扑 mutator 返回 `TopologyDelta`，其 `kind in {"nothing", "merge", "split"}` 驱动这些 live 更新。

**会话合并 / 分裂**。会话的单位是图的连通分量。不影响图成员的拓扑变更会沿用既有的 store。`terrarium/session/coord.py` 实现两条分支并发出 `TOPOLOGY_CHANGED` 事件。

**事件 bus**。`terrarium/events.py:EngineEvent` 说明结构发生了什么事：拓扑与接线的变更、生物生命周期、频道消息、Drive，以及生物是否正在一个轮次里。单个生物的文字、工具活动与错误则走 `Creature.run_stream` / `Creature.attach`。`Terrarium.subscribe(filter)` 返回与 `EventFilter` 匹配的事件 async iterator。每个订阅者各有一个 queue；取消 iterator 会自动撤销订阅。

HTTP route 走 `api/deps.py:get_service()` 与 Studio 的 route / 会话模块。

细节参考 [concepts/multi-agent/terrarium.md](../concepts/multi-agent/terrarium.md) 与 [concepts/multi-agent/privileged-node.md](../concepts/multi-agent/privileged-node.md)。

### 3.2 Channels

`core/channel.py` 定义了两个基础类型：

- `SubAgentChannel`：队列型，一个消息只会发送给一个 consumer，FIFO。支持 `send` / `receive` / `try_receive`。
- `AgentChannel`：广播型。每个订阅者都会通过 `ChannelSubscription` 拿到自己的队列。后订阅的消费者收不到历史消息。生物在接上监听的那一刻就订阅，即使之后才启动；启动后会读到这段时间的消息。

频道都保存在 `ChannelRegistry` 中，要么挂在 `environment.shared_channels` 下（整个生态瓶共用），要么挂在 `session.channels` 下（单只生物私有）。自动创建的频道包括每只生物一个广播频道，以及 `report_to_root`。`ChannelTrigger` 会把某个频道绑定到 Agent 的事件流上，将收到的消息转换为 `channel_message` 事件。

相关文档见 [concepts/modules/channel.md](../concepts/modules/channel.md)。

### 3.3 Environment 和 Session 的区别

- `Environment`（`core/environment.py`）保存整个生态瓶级别的状态：`shared_channels`、可选的共享 context dict、session bookkeeping。
- `Session`（`core/session.py`）保存单只生物的状态：私有 channel registry（也可能直接别名到 environment 的）、`scratchpad`、`tui` 引用、`extra` dict。

每个 Agent 实例都有一个会话。到了生态瓶中，environment 是所有生物共享的，会话则各自独立。生物之间不能直接访问彼此的会话。共享状态只能通过 `environment.shared_channels` 传递，不要绕过它。

相关文档见 [concepts/modules/session-and-environment.md](../concepts/modules/session-and-environment.md)。

### 3.4 Studio 与适配器层

`studio/` 是 Terrarium 引擎之上的管理门面。它拥有目录、身份 / 设置、活动会话、已保存会话的持久化、attach 策略与编辑器流程。`api/` 路由与 CLI 命令应该把这些策略委派给 Studio 的命名空间，而不是各自复制。

`api/deps.py:get_service()` 给 route handler 发出请求的账号的 `TerrariumService`；需要这台电脑的运行时图时使用它的引擎。会话的聊天 / 控制路由走 Studio 的会话模块与引擎支撑的 `Creature.chat()` 语义。

`serving/` 放启动辅助 (`web.py`、`desktop/`、`tunnel/`) 与进程的指标汇整 (`process_metrics.py`)。


### 3.5 Compose 代数内部实现

`compose/core.py` 定义了 `BaseRunnable.run(input)` 和 `__call__(input)`。运算符重载会把组合关系包装起来：

- `__rshift__`（`>>`）→ `Sequence`；如果右边是 dict，会变成 `Router`。
- `__and__`（`&`）→ `Product`（并行运行）。
- `__or__`（`|`）→ `Fallback`。
- `__mul__`（`*`）→ `Retry`。

普通 callable 会自动包装成 `Pure`。`agent()` 会创建持久化的 `AgentRunnable`（多次调用共享对话）；`factory()` 会创建 `AgentFactory`，每次调用都会新建一个 Agent；`step()` 借用运行中引擎里的生物。三者每问一次就运行一个 `Creature.run_stream` 的轮次。`iterate(x)` 一次又一次运行整条 pipeline，每次的输出就是下一次的输入。

一个 context variable 记着值是不是调用者交进来的：只有这时生物才会把它当成斜杠命令。另一个放着正在记录的运行，每个函数和生物步骤会自己登记进去。

相关文档见 [concepts/python-native/composition-algebra.md](../concepts/python-native/composition-algebra.md)。

### 3.6 Package / extension 系统

安装：`packages/install.py:install_package(source, editable=False)`。三种模式：git clone、本地复制、或用 `.link` 指针做 editable。落点：`~/.kohakuterrarium/packages/<name>/`。

解析：`packages/resolve.py:resolve_package_path("@<pkg>/<sub>")` 会跟 `.link` 指针走、或沿文件夹走。设置加载器 (例如 `base_config: "@pkg/creatures/…"`) 与 CLI 命令都用这个。

`kohaku.yaml` manifest 声明一个包的 `creatures`、`terrariums`、`tools`、`plugins`、`io`、`triggers`、`skills`、`commands`、`user_commands`、`prompts` / `templates`、`framework_hints`、`llm_presets`、`python_dependencies`。

术语：

- **Extension**：包提供的一个 Python 模块 (工具 / 插件 / LLM preset)。
- **插件**：一个 lifecycle-hook 实现。
- **Package**：可安装的单位，里面可以装上面任何东西加上 config。

### 3.7 MCP 集成

`mcp/client.py:MCPClientManager.connect(cfg)` 开一个 stdio 或 HTTP MCP session、调用 `session.initialize()`、通过 `list_tools` 探索工具、结果缓存到 `self._servers[name]`。`disconnect(name)` 清理。

每台配置好的 server 连上后，会注册 meta 工具并刷新提示词块；第一轮会等这些 server（`McpStart.wait`）。默认（`mcp_tool_listing: compact`）会建一段有界的“Available MCP Tools”块，只包含每台已连接 server 的名称、instructions 第一个非空行与探索指引；设为 `full` 则列出每个 server、工具与参数。运行时的 `mcp_connect` / `mcp_disconnect` 会同步刷新同一块。Agent 通过内置的 `mcp_call(server, tool, args)` meta 工具调用 MCP 工具，加上 `mcp_list` / `mcp_connect` / `mcp_disconnect`。`mcp_list_resources(server)` 与 `mcp_read_resource(server, uri)` 通过同一个会话按需读取资源。

Transport：`stdio` (子进程走 stdin/stdout) 与 `streamable_http`、`http` / `sse`。

### 3.8 机器与进程

`HostNode` (`machines/node/host.py`) 是一个账号 (或没有账号的服务器) 的引擎，以及服务它的 worker 的部分。默认情况下，这个引擎在网页服务器旁边自己的进程里运行 (`machines/node/apart/`)，死掉时会被重新启动；两者之间的连接，与 host 和另一台电脑上的 worker 之间的相同。

要对生物做任何事，都是问 `TerrariumService` (`terrarium/service/`)，由它找到生物所在的机器。在那里执行的是 `studio/node/` 的一个操作，用 `@node_op` 以名称注册。worker 记录自己的会话，host 保留每一份的副本 (`session/sync/`、`session/mirror/`)，所以 worker 不在时仍然可以读取与恢复。

相关文档见 [concepts/laboratory.md](../concepts/laboratory.md)。

### 3.9 服务器

`api/lifespan.py` 对每种模式都用同一个顺序启动和停止服务器的各部分。`api/account_mode.py` 管理取决于账号的部分，并在服务器运行中开启或关闭账号。`api/routes/` 的模块声明的是 `api/routing.py` 的 `Router`：FastAPI 在第一次请求时才分析它的路由，好几百条路由因此不会拖慢启动。

每个控制台命令都从 `doors.py` 开始，它只需要标准库：安装不完整时，会用句子说明。

### 3.10 保留登录的浏览器

一个账号的登录状态放在一个浏览器里 (`browser/kept/`)，由它的生物的会话共用。每个会话拿到一份租约，只看得到自己的标签页。最后一个会话结束时，浏览器也结束；有自己网络规则的会话会得到自己的浏览器。

见 `browser/README.md`。

---

## 跨流程不变量

下面这些规则跨越上面的流程都适用。违反任何一条都会弄坏某个东西。

- **一只 Agent 一次一个轮次。** 同时只会跑一个 LLM 轮次。由循环 (`core/loop/host.py`) 强制。
- **工具并行派发。** 同一轮检测到的所有工具会一起开始跑。一个一个派发是 bug。
- **不安全工具的顺序。** 标记为不可并发的工具，其直接调用必须保持同一次回答里的顺序，否则编辑会与写在它后面的测试互相竞争。
- **略过 provider-native 工具。** Provider-native 工具绝不能进入 executor 运行。
- **非阻塞压缩。** 对话的替换是原子的，而且只发生在轮次之间。控制器绝对不会在 LLM 调用中间看到消息消失。
- **事件可堆叠性。** 一连串同类的可堆叠事件会合并成一条 user message；不可堆叠事件永远会切断批次。
- **不丢事件。** Agent 的收件箱没有上限；等待中的事件看得到，在 `agent.waiting_events`。
- **生态瓶的会话隔离。** 生物绝不碰别人的会话。共享状态一律走 `environment.shared_channels`，没有例外。

如果你改了上面任何一条流程，请回头检查这些不变条件。
