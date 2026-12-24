---
title: 框架内部机制
summary: 说明运行时的组装方式：事件队列、控制器循环、执行器、子代理管理与插件封装。
tags:
  - dev
  - internals
---
# 框架内部机制

这篇文档就是运行时地图。建议你一边阅读，一边对照 `src/kohakuterrarium/` 中的代码。`../concepts/` 下的文档解释的是为什么这样设计，这篇只说明内容放在哪里、流程如何运转。

这里一共整理了 16 条流程，分为三组：

1. **Agent runtime**：生命周期、controller 循环、tool pipeline、sub-agent、trigger、prompt 聚合、plugin。
2. **Persistence & memory**：session 持久化、压缩。
3. **Multi-agent & serving**：terrarium runtime、channel、environment 和 session 的区别、serving 层、compose 代数、package 系统、MCP。

最后还有一节 [跨流程不变量](#跨流程不变量)，专门列出整个系统都必须遵守的硬规则。

---

## 1. Agent runtime

### 1.1 Agent 生命周期（独立生物）

CLI 入口在 `cli/run.py:run_agent_cli()`。它会验证配置文件路径、挑一种 I/O 模式 (`cli` / TUI)，然后一切都走 Terrarium 引擎：`Terrarium(pwd=…)` 加 `engine.add_creature(…)` (配方则用 `engine.apply_recipe(…)`)，再把引擎交给 `run_engine_with_rich_cli()` / `run_engine_with_tui()`。程序化嵌入则直接用 `await Agent.build(…)` 构建 agent。

`Agent.__init__` (`src/kohakuterrarium/core/agent/assembly.py`) 会依固定顺序跑一连串 bootstrap：`_init_llm`、`_init_registry`、`_init_executor`、`_init_subagents`、`_init_output`、`_init_controller`、`_init_input`、`_init_user_commands`、`_init_triggers`。Mixin 的堆叠是 `AgentInitMixin` (`bootstrap/agent_init.py`) + `AgentHandlersMixin` (`core/agent/turn/handlers.py`) + `AgentToolsMixin` (`core/agent/tools/dispatch.py`)，再加上：`AgentConstructMixin` (`Agent.build` / `Agent.from_path`)、`AgentTurnMixin` (有类型的 `run` / `run_stream`)、`AgentExtensionsMixin`、`AgentMessagesMixin`、`AgentModelMixin`、`AgentCompactMixin`、`AgentLifecycleMixin`。

Registry 初始化有三个阶段：接上生物声明的工具、丢掉当前 provider 不支持的 provider-native 工具，再自动注入该 provider 声明的 provider-native 工具 (除非生物明确退出)。

`await agent.start()` (`core/agent/startup.py`) 会启动输入与输出模块、在需要时接上 TUI callback、启动 trigger manager、接完成事件的 callback、开始在旁边连接 MCP server (`core/agent/mcp_start.py`)、初始化 `CompactManager`、加载插件、发布 session info，最后启动终止条件检查器。

`await agent.run_forever()` (`core/agent/turn/drive.py`) 是自主主循环：如果是 resume，就先重放 session 事件、还原触发器、发出 startup trigger，然后进入循环：`event = await input.get_input()` → `_process_event(event)`。(`agent.run(content)` 不是主循环，而是有类型的单轮驱动，返回 `TurnResult`；`run_stream` 是它的流式传输版本。) `stop()` 会反向拆掉每个东西。代理拥有这些字段：`llm`、`registry`、`executor`、`session`、`environment`、`subagent_manager`、`output_router`、`controller`、`input`、`trigger_manager`、`compact_manager`、`plugins`。

观念层面的说明请看 [concepts/foundations/composing-an-agent.md](../concepts/foundations/composing-an-agent.md)。

### 1.2 Controller 循环和事件模型

一切都走 `TriggerEvent` (`core/events.py`)。字段：`type, content, context, timestamp, job_id?, prompt_override?, stackable`。类型包含 `user_input`、`idle`、`timer`、`context_update`、`tool_complete`、`subagent_output`、`channel_message`、`monitor`、`error`、`startup`、`shutdown`。

每个生成事件的地方都调用 `agent.post_event(event)`，它在返回之前就把事件放进代理的 `EventInbox` (`core/event_inbox.py`)。每个代理有一个消费者 (`core/agent/turn/event_loop.py`)，以最前面的事件开启回合；`core/agent/turn/mid_turn.py` 在每个轮次边界把等待中的事件并入运行中的回合。可堆叠事件合并成同一条 user message；不可堆叠事件与被等待的 `run()` 有自己的回合，只会挡住同一个发送者后来的事件。

事件在客户端的显示内容放在 `event.notice` (`EventNotice`)，回合取走事件时才发出。在那之前它属于 `agent.waiting_events`，每次变动都以 `event_queue` activity 发布。每条不是用户送来的消息，在会话记录里只有一行 `inbound_message`：模型读到的完整文字，加上显示内容；`session/history/inbound.py:as_shown` 把它转成客户端要画的那一行。等待列表不写入记录，所以重放的顺序与当时看到的一致。

每回合的流程在 `core/agent/turn/handlers.py:_run_controller_loop`：

1. 收集事件、建出这一回合的 context。
2. 组 messages、从 LLM 流式传输。
3. 流式内容进来时就边剖析 tool / sub-agent / command 块。
4. 每个检测到的就通过 `asyncio.create_task` 派发：工具是**在流式输出过程中**启动的，不是等 LLM 讲完才跑。
5. 流式输出结束后，`asyncio.gather` 等所有 direct 模式的完成。
6. 把合并后的反馈事件推回去、决定要不要再跑一回合。

细节参考 [concepts/modules/controller.md](../concepts/modules/controller.md) 与 [流式 parser 实现笔记](../concepts/impl-notes/stream-parser.md)。

### 1.3 Tool 执行流水线

流式 parser (`parsing/`) 在检测到设置 `tool_format` 里的工具块时就会发出事件：native (默认：LLM provider 自己的 function-calling 包装)、bracket (`[/bash]@@command=ls\n[bash/]`)、或 XML (`<bash command="ls"></bash>`)。每个检测到的工具都会通过 `executor.submit_from_event()` 变成一个 executor task。

Executor (`core/jobs/executor.py`) 把 `{job_id: asyncio.Task}` 存起来，并为每次调用建一个 `ToolContext`，里面有 `working_dir`、`session`、`environment`、file guards、文件读取状态表、job store、代理名称。

三种模式：

- **Direct**：在同一回合 await 完成。结果会批次塞进下一个控制器反馈事件。
- **Background**：工具结果中设 `run_in_background=true`。Task 继续跑，完成时发出未来的 `tool_complete` 事件。
- **Stateful**：子代理这类长期存在的 handle。结果会存在 `jobs` 里，用 `wait` 框架命令取回。

不变条件 (在 `core/agent/turn/handlers.py` 与 `core/jobs/executor.py` 里强制)：

- 工具在它的块被 parse 出来的那一刻就启动，不是排队等 LLM 讲完。
- 同一回合的多个工具会并行跑 (`asyncio.gather`)。
- 标记 `is_concurrency_safe = False` 的工具通过 executor 的一把共享锁依序运行，安全的工具仍然并行。
- Provider-native 工具会告知 provider，但绝不通过工具运行器运行。
- LLM 流式传输从不会因为工具运行而被卡住。

细节参考 [concepts/modules/tool.md](../concepts/modules/tool.md) 与 [impl-notes/stream-parser.md](../concepts/impl-notes/stream-parser.md)。

### 1.4 Sub-agent 分发

子代理由 `modules/subagent/manager.py:spawn` 生成。子代理不能再生成子代理，因此没有深度设置。新的 `SubAgent` (`modules/subagent/base.py`) 共享父代理的 registry、LLM、工具格式，但维护自己的对话。

运行完成后会推一个 `subagent_output` 事件回父控制器。

共享的迭代预算由 `SubAgentManager._resolve_child_budget` 决定：`budget_allocation` 创建子代理自己的新预算；否则父代理有预算对象时，`budget_inherit` 重用它。

细节参考 [concepts/modules/sub-agent.md](../concepts/modules/sub-agent.md)。

### 1.5 Trigger 系统

`modules/trigger/base.py` 定义了 `BaseTrigger`：一个会 yield `TriggerEvent` 的 async generator。`to_resume_dict()` / `from_resume_dict()` 负责持久化。

内建 trigger 包括 `TimerTrigger`、`IdleTrigger`、`ChannelTrigger`、`HTTPTrigger`，以及 monitor 相关 trigger。`TriggerManager`（`core/trigger_manager.py`）会维护 trigger 字典及其对应的后台 task。启动时，它会为每个 trigger 启动一个 task，不断迭代 `fire()`，并将事件推进 agent 队列。`CallableTriggerTool`（`modules/trigger/callable.py`）会包装通用 trigger 类，使 agent 能在运行时热插 trigger。

恢复 session 时，trigger 状态会根据 session store 中的 `events[agent]:*` 记录重建。

相关文档见 [concepts/modules/trigger.md](../concepts/modules/trigger.md)。

### 1.6 Prompt 聚合

`prompt/aggregator.py:aggregate_system_prompt` 会按以下顺序组装最终的 system prompt：

1. 基础 prompt，也就是 `system.md` 中的 agent personality。它会经过 Jinja2 和 `render_template_safe` 渲染，因此未定义的变量会变成空字符串。
2. Tool 文档。`tool_doc_mode: standard` 时这里只放名称和一行说明；`static` 时会插入完整文档。
3. Channel topology 提示，由 `terrarium/config.py:build_channel_topology_prompt` 在生物构建时生成。
4. 各种 tool format 对应的框架提示（bracket / xml / native）。
5. Named-output 说明，也就是如何向 `discord`、`tts` 等输出写内容。

这些部分会用双换行拼接。`system.md` 中 **不要自己写** tool 列表、tool call 语法或完整 tool 文档。这些内容要么由框架自动拼接，要么通过框架命令 `info` 按需获取。

相关文档见 [impl-notes/prompt-aggregation.md](../concepts/impl-notes/prompt-aggregation.md)。

### 1.7 Plugin 系统

只有一个插件类 `BasePlugin`（`modules/plugin/base.py`），由 `bootstrap/plugins.py` 加载，manager 在 `modules/plugin/`。

**Prompt 贡献** (`get_prompt_content`、`presentation_contribution`) 由 manager 依 priority 收集，aggregate 时由 aggregator 放入；工具列表、工具指引、skills 与 group 块是框架部分，不是插件。

**Lifecycle hook** 挂进代理的事件流。manager 在每次调用 hook 之前评估 `should_apply` / `applies_to`，支持插件提供的控制器命令与终止检查函数，并把 `pre_*` hook 抛出的 `PluginBlockError` 当作否决。

LLM 之后的路径是一条改写链：插件可以改写最终的助手文字，之后运行时会发出 `assistant_message_edited` activity 事件，供审计使用。

包在 `kohaku.yaml` 声明插件；列在 `config.plugins[]` 里的插件会在代理启动时加载。

细节参考 [concepts/modules/plugin.md](../concepts/modules/plugin.md)。

---

## 2. Persistence & memory

### 2.1 Session 持久化

一个会话是一个 `.kohakutr` 文件，底下是 KohakuVault (SQLite)。数据表 (`session/store/lifecycle/tables.py`)：`meta`、`state`、`events` (append-only)、`channels` (消息历史)、`subagents` (销毁前的快照)、`jobs`、`messages` (保存的对话，切成共用的段)、`history_blocks` (全文索引，由第一次搜索建立)。二进制 artifact 放在数据库旁边的 `<session>.artifacts/`，由 `session/store/records/artifacts.py` 管理。

写入发生的时机：

- 每次工具调用、文字 chunk、触发器触发、token 用量发出 (事件日志)，
- 每回合结束时 (conversation 快照)，
- 记忆改变时，
- 频道 send。

Resume (`session/resume/resume.py`)：加载 `meta`、每个代理的 conversation 快照、还原记忆/state、还原触发器、把事件重放给输出模块 (拿来当 scrollback)、把子代理的对话再接回来。不可 resume 的状态 (开着的文件、LLM 连接、TUI、asyncio task) 从 config 重建。

`session/search/index.py` + `session/search/embedding.py` 在事件日志上提供 FTS5 与向量搜索。Embedding 供应商：`model2vec`、`sentence-transformer`、`api`。向量跟事件块并排存，以便做混合搜索。

细节参考 [impl-notes/session-persistence.md](../concepts/impl-notes/session-persistence.md)。

### 2.2 上下文压缩

`core/compact/manager.py:CompactManager` 每轮结束后都会运行。`should_compact(prompt_tokens)` 会检查 prompt token 是否超过 `max_context` 的 80%（可通过 `compact.threshold` 和 `compact.max_tokens` 调整）。触发后，它会先发出一个 `compact_start` activity event，再启动后台 task 运行 summarizer LLM。由 `core/compact/writing.py` 执行：先用为压缩选定的模型，没有选或它失败时用生物自己的模型。summary 会在 **轮与轮之间** 以原子方式插入对话。live zone，也就是最近 `keep_recent_turns` 轮，永远不会被总结。

这样可以保证 controller 不会在一轮执行到一半时，突然发现前面的消息消失。完整原因见 [impl-notes/non-blocking-compaction.md](../concepts/impl-notes/non-blocking-compaction.md)。

---

## 3. Multi-agent & serving

### 3.1 Terrarium 引擎

`terrarium/engine/engine.py:Terrarium` 是运行时引擎：每进程一个，托管所有生物。引擎拥有：

- `_topology: TopologyState`：纯数据 graph 模型 (`terrarium/graph/topology.py`)，记录哪些生物共享哪个 graph、哪些频道存在、谁 listen / send。
- `_creatures: dict[str, Creature]`：运行中的 wrapper (`terrarium/creature/host.py`)。
- `_environments: dict[str, Environment]`：每个 graph 一份；持有 `shared_channels`。
- `_session_stores: dict[str, SessionStore]`：每个挂着 store 的 graph 一份。
- `_subscribers: list[_Subscriber]`：`EngineEvent` 发布订阅。

独立 agent 是只有一只生物的 graph；recipe 是用频道连起来的 connected graph。`Terrarium.with_creature(config)` 是独立 agent 的捷径；`Terrarium.from_recipe(recipe)` 通过 `terrarium/recipe/loader.py:apply_recipe` 走完一份 `TerrariumConfig` (声明频道、为每只生物加一条 direct channel、若有 root 加 `report_to_root`、接 listen / send 边、启动一切)。生物除了通过频道和 (选择性的) 嵌进 system prompt 的拓扑提示外，不会知道自己处于生态瓶中。

**频道注入**。当一只生物加入了一个有它要 listen 的频道的 graph，`terrarium/channels/channels.py:inject_channel_trigger` 会往它的 `trigger_manager` 加一个 `ChannelTrigger`。这是 layer 模型里唯一被允许的向下注入：在 graph 里的生物 *会* 知道自己有同伴 (它得知道)，但只通过引擎给它的 handle。独立生物不会有任何注入。

**热插拔**。拓扑可以在运行时变更。`Terrarium.connect(a, b, channel=...)` 可能合并两个 graph (environment 取并集，频道汇集，挂着的 session store 通过 `terrarium/session/coord.py:apply_merge` 合成一份)。`Terrarium.disconnect` 可能拆 graph (parent session 通过 `apply_split` 复制到两边)。`terrarium/graph/topology.py` 里的纯数据拓扑 mutator 返回 `TopologyDelta`，其 `kind in {"nothing", "merge", "split"}` 驱动这些 live 更新。

**Session 合并 / 分裂**。Session 的单位是 graph 的连通分量。不影响 graph 成员的拓扑变更会沿用既有的 store。`terrarium/session/coord.py` 实现两条分支并发出 `SESSION_FORKED` / `TOPOLOGY_CHANGED` 事件。

**事件 bus**。`terrarium/events.py:EngineEvent` 是统一的可观测面。kind 涵盖 text chunk、频道消息、拓扑变更、session fork、生物生命周期、processing start / end、error。`Terrarium.subscribe(filter)` 返回与 `EventFilter` 匹配的事件 async iterator。每个订阅者各有一个 queue；取消 iterator 会自动撤销订阅。

HTTP route 走 `api/deps.py:get_service()` 与 Studio 的 route / session 模块。

细节参考 [concepts/multi-agent/terrarium.md](../concepts/multi-agent/terrarium.md) 与 [concepts/multi-agent/privileged-node.md](../concepts/multi-agent/privileged-node.md)。

### 3.2 Channels

`core/channel.py` 定义了两个基础类型：

- `SubAgentChannel`：队列型，一个消息只会发送给一个 consumer，FIFO。支持 `send` / `receive` / `try_receive`。
- `AgentChannel`：广播型。每个订阅者都会通过 `ChannelSubscription` 拿到自己的队列。后订阅的消费者收不到历史消息。生物在接上监听的那一刻就订阅，即使之后才启动；启动后会读到这段时间的消息。

Channel 都保存在 `ChannelRegistry` 中，要么挂在 `environment.shared_channels` 下（整个生态瓶共用），要么挂在 `session.channels` 下（单只生物私有）。自动创建的 channel 包括每只生物一个广播频道，以及 `report_to_root`。`ChannelTrigger` 会把某个 channel 绑定到 agent 的事件流上，将收到的消息转换为 `channel_message` event。

相关文档见 [concepts/modules/channel.md](../concepts/modules/channel.md)。

### 3.3 Environment 和 Session 的区别

- `Environment`（`core/environment.py`）保存整个生态瓶级别的状态：`shared_channels`、可选的共享 context dict、session bookkeeping。
- `Session`（`core/session.py`）保存单只生物的状态：私有 channel registry（也可能直接别名到 environment 的）、`scratchpad`、`tui` 引用、`extra` dict。

每个 agent 实例都有一个 session。到了生态瓶中，environment 是所有生物共享的，session 则各自独立。生物之间不能直接访问彼此的 session。共享状态只能通过 `environment.shared_channels` 传递，不要绕过它。

相关文档见 [concepts/modules/session-and-environment.md](../concepts/modules/session-and-environment.md)。

### 3.4 Studio 与适配器层

`studio/` 是 Terrarium 引擎之上的管理门面。它拥有目录、身份 / 设置、活动会话、已保存会话的持久化、attach 策略与编辑器流程。`api/` 路由与 CLI 命令应该把这些策略委派给 Studio 的命名空间，而不是各自复制。

`api/deps.py:get_service()` 给 route handler 发出请求的账户的 `TerrariumService`；需要这台电脑的运行时图时使用它的引擎。Session 的聊天 / 控制路由走 Studio 的 session 模块与引擎支撑的 `Creature.chat()` 语义。

`serving/` 放启动辅助 (`web.py`、`desktop/`、`tunnel/`) 与进程的指标汇整 (`process_metrics.py`)。


### 3.5 Compose 代数内部实现

`compose/core.py` 定义了 `BaseRunnable.run(input)` 和 `__call__(input)`。运算符重载会把组合关系包装起来：

- `__rshift__`（`>>`）→ `Sequence`；如果右边是 dict，会变成 `Router`。
- `__and__`（`&`）→ `Product`（并行运行）。
- `__or__`（`|`）→ `Fallback`。
- `__mul__`（`*`）→ `Retry`。

普通 callable 会自动包装成 `Pure`。`agent()` 会创建持久化的 `AgentRunnable`（多次调用共享对话）；`factory()` 会创建 `AgentFactory`，每次调用都会新建一个 agent；`step()` 借用运行中引擎里的生物。三者每问一次就运行一个 `Creature.run_stream` 的轮次。`iterate(x)` 一次又一次运行整条 pipeline，每次的输出就是下一次的输入。

一个 context variable 记着值是不是调用者交进来的：只有这时生物才会把它当成斜杠命令。另一个放着正在记录的运行，每个函数和生物步骤会自己登记进去。

相关文档见 [concepts/python-native/composition-algebra.md](../concepts/python-native/composition-algebra.md)。

### 3.6 Package / extension 系统

安装：`packages/install.py:install_package(source, editable=False)`。三种模式：git clone、本地复制、或用 `.link` 指针做 editable。落点：`~/.kohakuterrarium/packages/<name>/`。

解析：`packages/resolve.py:resolve_package_path("@<pkg>/<sub>")` 会跟 `.link` 指针走、或沿文件夹走。设置加载器 (例如 `base_config: "@pkg/creatures/…"`) 与 CLI 命令都用这个。

`kohaku.yaml` manifest 声明一个包的 `creatures`、`terrariums`、`tools`、`plugins`、`io`、`triggers`、`skills`、`commands`、`user_commands`、`prompts` / `templates`、`framework_hints`、`llm_presets`、`python_dependencies`。

术语：

- **Extension**：包提供的一个 Python 模块 (tool / plugin / LLM preset)。
- **Plugin**：一个 lifecycle-hook 实现。
- **Package**：可安装的单位，里面可以装上面任何东西加上 config。

### 3.7 MCP 集成

`mcp/client.py:MCPClientManager.connect(cfg)` 开一个 stdio 或 HTTP MCP session、调用 `session.initialize()`、通过 `list_tools` 探索工具、结果缓存到 `self._servers[name]`。`disconnect(name)` 清理。

每台配置好的 server 连上后，会注册 meta 工具并刷新 prompt 块；第一个回合会等这些 server（`McpStart.wait`）。默认（`mcp_tool_listing: compact`）会建一段有界的「Available MCP Tools」块，只包含每台已连接 server 的名称、instructions 第一个非空行与探索指引；设为 `full` 则列出每个 server、工具与参数。运行时的 `mcp_connect` / `mcp_disconnect` 会同步刷新同一块。代理通过内置的 `mcp_call(server, tool, args)` meta 工具调用 MCP 工具，加上 `mcp_list` / `mcp_connect` / `mcp_disconnect`。`mcp_list_resources(server)` 与 `mcp_read_resource(server, uri)` 通过同一个 session 按需读取资源。

Transport：`stdio` (子进程走 stdin/stdout) 与 `streamable_http`、`http` / `sse`。

---

## 跨流程不变量

下面这些规则跨越上面的流程都适用。违反任何一条都会弄坏某个东西。

- **一只代理一个 `_processing_lock`。** 同时只会跑一个 LLM 回合。在 `core/agent/turn/event_loop.py` 强制。
- **工具并行派发。** 同一回合检测到的所有工具会一起开始跑。一个一个派发是 bug。
- **不安全工具的序列化。** 标记为不可并发的工具必须共享一把序列锁，否则会改动状态的操作会互相竞争。
- **略过 provider-native 工具。** Provider-native 工具绝不能进入 executor 运行。
- **非阻塞压缩。** 对话的替换是原子的，而且只发生在回合之间。控制器绝对不会在 LLM 调用中间看到消息消失。
- **事件可堆叠性。** 一连串同类的可堆叠事件会合并成一条 user message；不可堆叠事件永远会切断批次。
- **Backpressure。** 队列满时，`controller.push_event` 会 await。失控的触发器会被节流，而不是丢事件。
- **生态瓶的 session 隔离。** 生物绝不碰别人的 session。共享状态一律走 `environment.shared_channels`，没有例外。

如果你改了上面任何一条流程，请回头检查这些不变条件。
