---
title: Python API
summary: kohakuterrarium 的公开 Python 接口：errors、Agent、轮次结果、Terrarium 引擎、生物、会话、packages、browser、compose、validate 与 testing。
tags:
  - reference
  - python
  - api
---

# Python API

公开 Python 接口的参考。
`tests/unit/test_docs_python_reference.py` 会拿本页大部分的名称与参数对照源码。

日常需要的东西都可以从包根直接导入：

```python
import kohakuterrarium as kt

kt.Agent          # single-agent runtime
kt.Terrarium      # multi-agent engine
kt.Creature       # running-agent handle inside the engine
kt.Studio         # management facade (catalog / sessions / persistence)
kt.tool           # @kt.tool: plain function -> agent tool
kt.FunctionTool   # the class @kt.tool produces
kt.SessionReader  # read-only .kohakutr inspection
kt.SessionStore   # raw session persistence
kt.TurnResult, kt.TextChunk, kt.Activity, kt.TurnEnded   # turn surface
kt.EngineEvent, kt.EventKind, kt.EventFilter             # engine events
kt.ConnectionResult, kt.DisconnectionResult              # topology results
kt.errors         # typed exception hierarchy
kt.validate       # pre-flight validation helpers
kt.ContextSnapshot                                       # a copy of a conversation
kt.__version__    # the version of KT
```

`compose`、`packages`、`browser` 与 `testing` 是子包，要自己导入
(`from kohakuterrarium import packages`、
`from kohakuterrarium.compose import agent, factory, pure`、
`from kohakuterrarium.testing.llm import ScriptedLLM`)。

叙事性的讲解见：[编程式用法](../guides/programmatic-usage.md)、
[组合](../guides/composition.md)、[会话](../guides/sessions.md)、
[包](../guides/packages.md)。`Studio` 在
[Studio](../guides/studio.md) 和 [Studio](../concepts/studio.md) 中介绍。

---

## 错误与严格模式

模块：`kohakuterrarium.errors`。框架在程序化接口上抛出的每个错误都继承自
`KTError`，所以一个 `except` 就能全部接住。许多子类同时也继承同一种失败
过去抛出的内置异常 (`FileNotFoundError` / `ValueError` / `TimeoutError`)，
既有的 `except` 写法不用改。

- `KTError`：所有 KohakuTerrarium 错误的基类。
- 设置：
  - `ConfigError(KTError, ValueError)`：Agent / 生态瓶设置内容无效。
  - `ConfigNotFoundError(ConfigError, FileNotFoundError)`：设置路径或 `@pkg` 引用找不到。
  - `ClosedPathError(ConfigError, PermissionError)`：设置或它指到的文件位于不对生物开放的文件夹。
- 包：
  - `PackageError(KTError, RuntimeError)`：包系统错误的基类。
  - `PackageRefError(PackageError, ValueError)`：`@` 引用格式错误。
  - `PackageNotInstalledError(PackageError, FileNotFoundError)`：`@<pkg>/...` 指到未安装的包。
  - `PackagePathNotFoundError(PackageError, FileNotFoundError)`：包存在，但子路径不存在。
- LLM：
  - `LLMError(KTError)`：供应商构建或调用失败。
  - `LLMNotConfiguredError(LLMError, ValueError)`：解析不出可用的 LLM (缺密钥、profile 不存在)。
  - `ProviderMissingError(LLMNotConfiguredError)`：模型指明的供应商没有设置。
  - `NoModelYetError(LLMNotConfiguredError)`：还没有连接任何模型，也没有指明模型。
  - `UnusableResponseError(LLMError)`：供应商拒绝了请求，或返回了该轮无法使用的响应（始终不符合 schema，或在输出上限内没有写出回答）；带有 `reason`、`category`、`declined` 与 `keep_text`。
  - `ResponseStreamError(LLMError)`：响应失败，或没有确认完成就结束；`code` 是 `response_unconfirmed`、`response_failed` 或 `response_incomplete`。
  - `ForeignAnswerError(LLMError)`：那个地址回答的不是模型服务；带有 `address`、`body` 与 `status_code`。
  - `MediaReferenceError(LLMError)`：请求需要的图片或文件无法读取。
- 会话：
  - `SessionError(KTError)`：持久化 / 恢复失败。
  - `SessionNotResumableError(SessionError, ValueError)`：文件存在但无法恢复。
  - `SessionNotFoundError(SessionError, NotFoundError, FileNotFoundError)`：指名的会话不存在。
  - `SessionDamagedError(SessionNotResumableError, ConflictError)`：文件损坏；恢复时还能救回内容时 `damage` 是 `repairable`，否则是 `unreadable`。
  - `SessionLockedError(SessionError, ConflictError, RuntimeError)`：另一个写入者开着这个文件；知道是谁时有 `holder_pid`。
  - `GraphManifestError(SessionNotResumableError)`：保存的图无法使用。下面有 `GraphManifestVersionError` 与 `GraphManifestPersistenceError`。
- 轮次运行：
  - `TurnError(KTError)`：轮次失败 (供应商错误、工具无法恢复的崩溃)。
  - `TurnTimeoutError(TurnError, TimeoutError)`：轮次超出 `timeout=` 预算并被取消。
  - `HeldUpError(KTError, RuntimeError)`：包的代码一直运行而没有 `await`，直到 KT [结束它](../guides/serving.md#服务器停止响应时)；有 `seconds` 与它所在的那一行 `place`。
  - `FlowStoppedError(TurnError)`：有人停下了[流水线](#compose)其中一步的生物，整条流水线也跟着停。
  - `NotDoneError(TurnError)`：`.until()` 跑满了轮数；`last` 是最后一次的输出。
  - `AgentNotRunningError(KTError, RuntimeError)`：操作需要已启动的 Agent。
  - `WrongLoopError(KTError, RuntimeError)`：在另一个 event loop 里要求 Agent 做一轮。
  - `ShutdownIncompleteError(KTError, TimeoutError)`：`stop` 在所有 task 结束之前就返回；`report` 是 `ShutdownReport`。
  - `ConversationSealedError(KTError, RuntimeError)`：这样停止之后还有东西要写进对话。
  - `HistoryMutationConflictError(ConflictError)`：现在不能编辑、重新生成或切换分支，例如轮次正在进行；带有 `code` 与 `data`。
- MCP：
  - `MCPError(KTError)`：MCP 服务器条目与连接错误的基类。
  - `MCPConfigError(MCPError, ConfigError)`：条目无效（未知 transport、未设置的 `${VAR}`）。
  - `MCPConnectionError(MCPError, ConnectionError)`：服务器无法连上或拒绝握手；带有 `server`、`url`、`status`。
  - `MCPCommandNotFoundError(MCPConnectionError, FileNotFoundError)`：stdio 服务器的命令无法启动。
  - `MCPTimeoutError(MCPConnectionError, TimeoutError)`：握手没有在 `connect_timeout` 内完成。
- 请求形 (给 studio 层用；HTTP adapter 会对应到状态码)：
  `NotFoundError(KTError, KeyError)`、
  `InvalidRequestError(KTError, ValueError)`、`ConflictError(KTError)`。更细的有
  `ArtifactDeletedError(NotFoundError)`、带有 `code` 的 `ChannelRenameError(ConflictError)` 与
  `WorkspaceMoveError(ConflictError)`、带有 `code` 的 `WorkspaceFileError(KTError)`、
  `ProjectsFileError(KTError, RuntimeError)`，以及机器没有回答时的
  `UnansweredError(KTError, ConnectionError)` (`machine`、`code`)。
- 插件：`PluginToolConflictError(ConflictError, ValueError)`：插件贡献的工具名称已被注册。
- 外部生物 (由另一个程序运行的生物)：`ExternalCreatureError(KTError)`；下面有
  `ExternalCreatureUnsupportedError` (它做不到这件事)、
  `ExternalBackendBindingError(ExternalCreatureError, LLMNotConfiguredError)`
  (它的供应商被拿去当别的生物的模型) 与 `ModelSelectionRestrictedError` (它不允许这个模型)。
- 输出：`RendererUnavailable(KTError, RuntimeError)`：没有任何接上的输出能画出要求的 renderer。
- 插件用来拒绝调用的 `PluginBlockError` 在 `kohakuterrarium.modules.plugin`。

**默认严格。** 程序化构造函数 (`Agent.build`、`Agent.from_path`、
`Terrarium.add_creature`、`Terrarium.apply_recipe`)
都带 `strict: bool = True`：解析不出的 LLM、不认识的工具、坏掉的插件，
以及无法加载的触发器或子代理条目会直接抛错，而不是默默降级。交互式前端会传 `strict=False`。
`Agent.run` / `Creature.run` 失败时默认抛出
`TurnError` / `TurnTimeoutError`，除非你传 `raise_on_error=False`。

```python
import kohakuterrarium as kt

try:
    agent = await kt.Agent.build("@kt-biome/creatures/general")
except kt.errors.KTError as e:
    print(f"setup failed: {e}")
```

---

## Agent

模块：`kohakuterrarium.core.agent` (re-export 为
`kohakuterrarium.Agent`)。单 Agent 运行时：LLM 控制器、
工具、触发器、子代理、I/O。

构建：

- `await Agent.build(config, *, llm=None, pwd=None, io="config", strict=True, tools=None, plugins=None, subagents=None, outputs=None, user_commands=None, input_module=None, output_module=None, session=None, environment=None) -> Agent`：
  标准的程序化构造函数。
  - `config`：设置文件夹路径、`@pkg/...` 引用，或一个
    `AgentConfig` 实例。
  - `llm`：供应商实例 (例如 `ScriptedLLM`)、选择器字符串
    (profile / preset 名称、`provider/model[@variations]`，或代表用户
    默认模型的 `default`)、
    `LLMProfile`，或 `None` (从设置解析)。
  - `io`：`"config"` (按声明启动 I/O)、`"none"` (停用输入)、
    `"headless"` (停用输入且静音默认输出；批处理任务的默认)。
    明确指定的 `input_module` / `output_module` 优先于 `io`。
  - `pwd`：生物工作的文件夹；没有给就用进程当前的文件夹。文件夹不存在时
    生物照样启动，`MissingFolderWarning` 会说出是哪个文件夹。
  - `tools` / `plugins` / `subagents`：在系统提示词聚合之前注册的
    实例 (`kt.tool` adapter、`BasePlugin` 对象、`SubAgentConfig`)。
  - `outputs`：额外的具名输出 `{name: OutputModule}`；
    `user_commands`：额外的 slash 命令 `{name: UserCommand}`。
  - 返回已设置好、但**尚未启动**的 Agent。
- `Agent.from_path(config_path, *, input_module=None, output_module=None, session=None, environment=None, llm=None, pwd=None, strict=True, tools=None, plugins=None) -> Agent`：
  同步的低级构造函数；新代码请优先用 `build`。

生命周期：

- `async with agent:` 会启动它并在最后停止；也可以自己成对调用
  `await agent.start()` / `await agent.stop()`。
- `await agent.run_forever()`：自主主循环
  (由输入模块 + 触发器驱动 Agent，直到输入结束)。
  `kt run` 走的就是这条路；一次性脚本请改用 `run`。
- `await agent.stop(*, grace=None, force=False) -> ShutdownReport`：没有 `grace` 时等到
  一切结束。有 `grace` (秒) 时，时间到就取消还在运行的；`force=True` 立刻取消。
  被迫取消了什么，或有东西没有结束时，抛出 `ShutdownIncompleteError`。
- `agent.interrupt()`：取消进行中的轮次 (非阻塞)。加上 `send_now=True` 时，模型会随用户的下一条消息得知哪些请求被打断，以便回到那里。`send_now="<pending_id>"` 只发送那一条排队的消息，其他继续排队。
- `await agent.interrupt_and_wait(*, timeout=10.0, send_now=False)`：同上，并等到轮次结束。
- `agent.pause()` / `agent.resume()`，以 `agent.paused` 读取：暂停的 Agent 不开始任何轮次；
  收到的东西在队列里等。

轮次驱动 (见[轮次结果与事件](#轮次结果与事件))：

- `await agent.run(content, *, timeout=None, source="programmatic", raise_on_error=True, commands=False) -> TurnResult`：`commands=True` 会把 `/` 开头的文字当成斜线命令。不需要轮次的命令得到空的结果。
- `agent.run_stream(content, *, timeout=None, source="programmatic", commands=False) -> AsyncIterator[TurnEvent]`
- `await agent.run_until_settled(content, *, timeout=None, idle_timeout=None, on_wait=None, wait_notice_every=None, enough=None, source="programmatic", raise_on_error=True, commands=False) -> TurnResult`：
  这一轮，以及它的后台工作之后带回来的每一轮。`text` 是最后一段回复；
  有结果、消息或定时器加入这一轮时，前一段回复就结束。`await agent.wait_until_settled(...)` 只等待、不发送内容；
  `agent.settled` 表示是否没有剩下的事。只剩后台工作时，每隔几秒会调用一次 `enough`，返回 `True` 就不再等。
- `await agent.run_event(event, *, timeout=None, raise_on_error=False) -> TurnResult`：由一个 `TriggerEvent` 开始的轮次。

运行时扩展 (模型从下一次请求起知道每一项)：

- `agent.add_tool(tool, origin=None)`：registry + executor + 提示词一次搞定；对 `tool_name` 幂等（重新加入会取代工具及其来源）。`origin` 是 `ToolOrigin`，默认为 `runtime`。
- `agent.set_tool_enabled(name, enabled) -> bool`：为此 Agent 关闭或打开工具（对模型隐藏、调用时拒绝、随会话保存）；返回状态是否改变。未注册的名称会抛出 `NotFoundError`。以 `agent.is_tool_enabled(name)` 与 `agent.disabled_tools` 读取。
- `await agent.add_plugin(plugin, *, enabled=True)`：即使在 `start()` 之后加入，也会触发插件的 `on_load`。
- `agent.add_subagent(config)`：注册一个 `SubAgentConfig`；模型从下一轮起即可调用。同名设置会被取代。
- `agent.remove_subagent(name) -> bool`：删除一个子代理；运行中的任务会继续完成。返回该子代理先前是否已注册。
- `await agent.add_trigger(trigger, trigger_id=None) -> str` / `await agent.remove_trigger(id_or_trigger) -> bool`：加入并启动一个触发器，或停止并移除它。
- `agent.set_system_prompt_section(owner, content)`：由 `owner` 管理的一段提示词；`content` 为空就移除。`agent.update_system_prompt(content, replace=False)` 加进提示词，或取代全部。
- `agent.add_slip(text, *, source, key=None, in_summary=False, meta=None, lasting=False, any_branch=False) -> str`：随下一次请求给模型一段文字，用户在对话里看不到；还在等待时可用 `agent.withdraw_slip(id)` 收回。
- `agent.refresh_system_prompt()`：按现在成立的内容组合提示词。提示词已随请求发送过时，模型在最新一条消息旁边读到差异，提示词本身在下一次压缩时改变。
- `agent.get_system_prompt() -> str`：现在成立的提示词。`agent.prompt_changes() -> list[str]` 列出已发送的提示词还没有的部分。

其他运行时控制：

- `agent.post_event(event) -> asyncio.Future | None`：立刻把一个 `TriggerEvent` 排进队列，可从 Agent 事件循环中的任何 task 调用。取用该事件的一轮结束时，future 随之完成；Agent 不再接受事件时为 `None`。
- `agent.waiting_events -> list[dict]`：正在等待运行中（或已暂停）Agent 的事件，由旧到新：`id`、`kind`、`from`、`channel`、`preview`、`editable`；带文件的用户消息还有 `files`（文件名）和 `text`（文字）。
- `await agent.inject_input(content, source="programmatic", pending_id=None) -> bool`：推入输入但不消费输出。由运行中的轮次一并带走、没有自己的轮次时为 `False`。
- `agent.edit_pending(pending_id, content) -> bool` / `agent.cancel_pending(pending_id) -> bool`：修改或丢弃还在等待的消息。
- `await agent.regenerate_last_response(...)`、`await agent.edit_and_rerun(message_idx, new_content, ...) -> bool`、`await agent.rewind_to(message_idx)`、`await agent.select_branch(turn_index=None, branch_id=None) -> int`：在新分支上重新回答、改一条消息再重跑、丢掉之后的内容、从记录过的分支继续。Agent 忙碌时会抛出 `HistoryMutationConflictError`。
- `await agent.conversation_records() -> list[ConversationRecord]`：当前分支上发生的事，由旧到新（[字段](plugin-hooks.md#插件可以向生物要什么)）。
- `agent.turn_input_ids -> tuple[str, ...]`：当前这一轮已领取的新用户输入的 pending id，由旧到新排列；轮次中途并入的输入从被领取起就列出，即使它最后是空的。没有轮次在运行时为 `()`。重跑（regenerate / edit）与没有字符串 id 的输入不计入。
- `agent.switch_model(profile_name) -> str` / `agent.llm_identifier() -> str`
- `agent.attach_session_store(store, *, capture_activity=True)`：接上一个 `SessionStore` sink。
- `agent.set_output_handler(handler, replace_default=False)`
- 属性：`is_running`、`tools`、`subagents`、`conversation_history`。

```python
import kohakuterrarium as kt

agent = await kt.Agent.build("@kt-biome/creatures/general", io="headless")
await agent.start()
try:
    result = await agent.run("Summarize ./README.md", timeout=300)
    print(result.text)
finally:
    await agent.stop()
```

### 上下文快照

- `agent.capture_context() -> ContextSnapshot` 是**同步**的，不要 await。它截取有效对话分支的独立、不可变快照，不改变父代理。未完成的原生工具调用组会排除在外，让截取的前缀对供应商有效。
- `creature.capture_context() -> ContextSnapshot` 与 `engine.capture_context(creature) -> ContextSnapshot` 同步转交给该生物的 Agent。
- `ContextSnapshot` 由 `kohakuterrarium` 导出。`messages` 与 `provenance` 返回新解码的容器，改动它们不会影响快照或父代理。`to_dict()` / `ContextSnapshot.from_dict(data)` 提供可序列化的往返。`conversation()` 创建另一个独立的 `Conversation`。
- provenance 记录来源 Agent、分支路径与视图、轮次与分支 ID、事件水位、会话路径，以及可取得时的模型。它说明上下文从哪里来，不是指向来源分支的实时引用。

```python
from kohakuterrarium import ContextSnapshot

snapshot = agent.capture_context()
serialized = snapshot.to_dict()
restored = ContextSnapshot.from_dict(serialized)
side_context = restored.conversation()
```

截取快照本身不调用 LLM。默认启用的 `fork` 子代理在派发时使用一份快照，并要求隔离的供应商（沿用的模型以 `fork()` 返回不同实例）；没有这种隔离的供应商会被拒绝，不会重用。`/btw` 打开一个保留下来、给用户看的旁支对话；问题与回答都不会进入父代理的 LLM 输入。限制、接续、持久化与 `fork_enabled: false` 见[子代理指南](../guides/sub-agents.md#fork-与-btw)。

### `@kt.tool` / `FunctionTool`

模块：`kohakuterrarium.modules.tool.function`（重导出为
`kohakuterrarium.tool` / `kohakuterrarium.FunctionTool`）。把一个普通的
同步或异步函数变成 Agent 工具：名称取自函数名，描述取自 docstring 首行，
JSON-schema 参数取自类型注解。同步函数经 `asyncio.to_thread` 运行。
名为 `context` 的参数会收到 `ToolContext`。
函数的返回值会变成文本。要让模型看到图片，返回一个 `ImagePart`，
或一个含有它的列表（`["Here it is:", ImagePart(url=...)]`）。

- `tool(fn=None, *, name=None, description=None, execution_mode=ExecutionMode.DIRECT, url_arguments=(), network_hosts=(), network_access=False, changes_nothing=False) -> FunctionTool | decorator`：
  可写作 `@tool`、`@tool(name=..., description=...)`，或直接调用
  `tool(existing_fn)`。网络关键字设定 sandbox 插件据以管制的同名
  `BaseTool` 属性（见 [自定义模块](../guides/custom-modules.md#声明网络使用)）。
  `changes_nothing` 是 `True`，或以参数为输入的函数，表示哪些调用不需要询问。
- `FunctionTool(fn, *, name=None, description=None, execution_mode=..., url_arguments=(), network_hosts=(), network_access=False, changes_nothing=False)`：背后的类。

```python
import kohakuterrarium as kt

@kt.tool
def check_stock(item: str) -> str:
    """Look up how many units of an item are in stock."""
    return f"{item}: 3 in stock"

agent = await kt.Agent.build("@kt-biome/creatures/general", tools=[check_stock])
```

---

## 轮次结果与事件

模块：`kohakuterrarium.core.turn`（四个类型都从包根重导出）。
`run`、`run_stream` 和 `attach` 返回 / 产出的带类型观察接口。

- `TurnResult`：一个完整轮次的结果：
  - `status: str`：`"ok"` | `"error"` | `"timeout"` | `"interrupted"` |
    `"stopped"`（插件结束了该轮；`error` 写明原因）|
    `"rejected"`（这一轮没有运行：Agent 已停止或暂停）。
  - `ok: bool`：属性，即 `status == "ok"`。
  - `text: str`：生物说的全部文字，工具调用前后的话之间空一行。流里的 `TextChunk` 则是模型写出来的原样。
  - `error: str | None`：`status` 不是 ok 时，出了什么错。
  - `tool_calls: list[Activity]`：`tool_start` / `tool_done` / `tool_error` 活动。
  - `activities: list[Activity]`：该轮次的所有非文本事件。
  - `usage: dict | None`：供应商上报的 Token 用量（如果有）。
  - `duration_s: float`
  - `error_details: dict`：失败时除了 `error` 之外知道的事。`refusal` 是模型的服务拒绝了什么：
    `kind`（`key`、`credit`、`model`、`context` 等）与它的原话 `said`。
  - `interrupted_by_user: bool`：轮次是不是由人打断的。
  - `correlation_id: str | None`：这一轮回答的是哪个事件。
- `TextChunk`：`text: str`；流式输出的一段助手文本。
- `Activity`：`kind: str`、`detail: str`、`metadata: dict`；
  非文本事件（`tool_start`、`tool_done`、`tool_error`、
  `subagent_start`、`subagent_done`、`processing_start`、
  `processing_end`、`processing_error`、`session_info`、`ask_text`、
  带有 `url` 的 `assistant_image`、
  会话在回答之外要说的 `file_note`，例如某个插件失败了，等等）。
- `TurnEnded`：`result: TurnResult`；`run_stream` 的终结事件。
- `TurnEvent = TextChunk | Activity | TurnEnded`：流产出的联合类型。
- `AgentEventStream`：`Creature.attach()` 背后的观察者：
  既是异步上下文管理器，也是 `TurnEvent` 的异步迭代器；非破坏性、
  支持多消费者。生物停止时它就结束。

值得了解的语义：

- `run` 在 `"timeout"` 时抛 `TurnTimeoutError`，在 `"error"` 时抛 `TurnError`；其他结果会返回。
  传 `raise_on_error=False` 可以始终拿到 `TurnResult`，自己根据 `result.status` 分支。
- `timeout=` 会真正**中断**轮次（控制器循环被取消并收尾），
  不是放任一个还在烧的轮次不管。它从调用时开始算，包括排在运行中轮次后面的时间；
  收尾最多可能再花十秒。等待有人能回答的问题的时间不计入。
- `run_stream` 在迭代过程中绝不抛错：错误会以
  `Activity(kind="processing_error")` 浮现，并出现在最后的
  `TurnEnded(result)`。要提早离开循环，请用 `contextlib.aclosing` 包住它，轮次才会立刻中断。

```python
async with await kt.Agent.build("@kt-biome/creatures/general", io="headless") as agent:
    async for ev in agent.run_stream("Refactor utils.py"):
        match ev:
            case kt.TextChunk(text=t):
                print(t, end="", flush=True)
            case kt.Activity(kind="tool_start", detail=d):
                print(f"\n[tool] {d}")
            case kt.TurnEnded(result=r):
                print(f"\n[done: {r.status}]")
```

---

## Terrarium 引擎

模块：`kohakuterrarium.terrarium.engine.engine` (re-export 为
`kohakuterrarium.Terrarium`)。多代理运行时引擎：托管进程内
所有运行中的生物 (creature)；独立 Agent 就是一张单生物图。

构建：

- `Terrarium(*, pwd=None, session_dir=None, drive_config=None, drive_registrations=None, drive_store=None, host_resources=True, data_dir=None, limits=None, served=False)`：裸引擎。
  - `session_dir` 会开启 **autosession**：每张新图在那里得到一个 `.kohakutr` 文件。单独加入的生物以自己的 id
    命名 (`<creature_id>.kohakutr`)；配方的图，以及合并或分割产生的图，以图命名 (`<graph_id>.kohakutr`)。
  - `data_dir`：其中生物的插件存放文件的地方，这些文件比会话活得久；没有时使用设置目录。
  - `drive_config`、`drive_registrations`、`drive_store`：见
    [编程式 Drive](../guides/programmatic-drive.md)。`from_recipe`、`resume` 与 `with_creature` 也接受它们。
  - `host_resources=False`：其中的生物不能使用属于整台电脑的东西，例如已安装的浏览器
    (见 [UI 扩展](../guides/ui-extensions.md))。
  - `limits`：一个 `kohakuterrarium.utils.limits.Limits`，也就是账号可以做什么。`None` 表示没有限制。
  - `served=True`：有人看得到生物的提问，所以问题会等人回答。
- `await Terrarium.from_recipe(recipe, *, pwd=None, llm=None, io="config", session=None) -> Terrarium`：
  应用配方的引擎 (`TerrariumConfig` 或 YAML 路径 / `@pkg` 引用)；
  参数与 `apply_recipe` 相同。
- `await Terrarium.resume(store, *, pwd=None, workspace_overrides=None, llm=None, io="none", missing_images="warn", image_repair_confirmation=None, use_all_parts=False) -> Terrarium`：
  新引擎 + 认领一个已保存的会话 (`SessionStore` 或路径；
  `llm` 是选择器字符串或供应商)。`io` 与 `add_creature` 相同；默认不启动
  已保存设置里的输入。`workspace_overrides` 给个别生物另一个文件夹，不能和 `pwd` 一起用
  (见[会话](../guides/sessions.md))。图片文件不见时的做法由 `missing_images` 决定：
  `"warn"`、`"ignore"` 或 `"error"`。`use_all_parts=True` 会使用只有
  [从别处来的会话](../guides/sessions.md#从别处来的会话)的文件提到的内容；
  不写时不使用它们，并发出 `LeftOutWarning`。
- `await Terrarium.with_creature(config, *, pwd=None, io=None) -> tuple[Terrarium, Creature]`：
  一次建好引擎 + 一只生物；`io` 与 `add_creature` 相同。
- `async with Terrarium() as engine: ...`：`__aexit__` 会调用 `shutdown()`。

生物的 CRUD：

- `await engine.add_creature(config, *, graph=None, creature_id=None, llm=None, pwd=None, start=True, is_privileged=None, parent_creature_id=None, spawn_limit=None, io=None, strict=True, session=None, name=None, tools=None, plugins=None) -> Creature`
  - `config`：路径 / `@pkg/...` 引用、`AgentConfig`、`CreatureConfig`，
    或一个已建好的 `Creature` (对已建好的生物传构建期 kwargs 会抛错)。
  - `session`：持久化控制：传路径就在那个文件创建 store；
    `True` 在默认会话目录创建
    (`session_dir`，否则 `KT_SESSION_DIR`，否则设置目录里的 `sessions`)；`False` 即使在 autosession 下
    也停用持久化；传 `SessionStore` 直接挂上；`None` (默认)
    跟随引擎 (autosession / 图既有的 store / 不持久化)。
  - `is_privileged`：这只生物用 `group_*` 工具变更整张图，而不只是自己的团队。
    `None` (默认) 表示是，除非 `parent_creature_id` 指明了生成它的生物。
    不会把已建好的生物降权。
  - `spawn_limit`：它底下可以活着多少生物；只能降低它在这条线的位置与设置给它的数字。
  - `io`：路径或 `AgentConfig` 默认为 `"config"` (运行声明的输入与输出)，
    `CreatureConfig` 默认为 `"none"`，传 `io="config"` 才使用它声明的输入。`"hosted"` 等于 `"none"`，
    但不把内容印到终端：`Studio` 与服务器用的就是它。
  - `llm` / `strict` / `tools` / `plugins`：契约同 `Agent.build`。
  - `name`：生成时的显示名称覆盖。
- `await engine.remove_creature(creature, *, split=True, subtree=False)`：停止 + 移除；可能触发
  图的自动分割 (`split=False` 让它保持一张图)。它的孩子与频道交给它的创建者；`subtree=True`
  会把它下面的全部一起移除。
- `await engine.bud(creature, *, name="", turn=None, branch=None, folder="", task="", word="") -> Creature`：
  在同一张图里分化出第二只生物，对话、设置和笔记都一样；原来那只不会被打断。需要有会话。
  从 `turn` 之后开始，不给就是到现在为止的一切。`folder` 是 `"own"`（Git 项目的 worktree）、
  `"same"`，或空字符串（能有副本就用副本）。`task` 对新的那只说，`word` 对原来那只说。见
  [一只生物分化成两只](../guides/become-two.md)。
- `await engine.give_back(bud) -> Creature`：它写下原来那只该知道的事，然后离开。返回原来那只，
  不等那一轮结束。
- `await engine.set_spawn_budget(creature, *, limit=..., first=..., ratio=...)`：变更它
  底下可以活着多少生物 (`limit`)，或整条线每一只的规则 (`first`、`ratio`)。
  `"unlimited"` 表示不限，`"default"` 清除设置。
- `engine.get_creature(creature_id) -> Creature` / `engine.list_creatures() -> list[Creature]`
- Pythonic 访问：`engine[id]`、`id in engine`、`for c in engine`、`len(engine)`。

频道与拓扑 (图层的所有频道都是广播，每个监听者都收到每一条消息)：

- `await engine.add_channel(graph, name, description="", *, direct=False, creator=None, closed=None) -> ChannelInfo`
- `await engine.update_channel(graph, name, *, description=None, closed=None) -> ChannelInfo`：
  `None` 表示不变。关闭的频道只有创建者那一方与特权生物能加入成员。
- `await engine.rename_channel(graph, old, new) -> str`
- `await engine.remove_channel(graph, name) -> TopologyDelta`：可能触发自动分割。
- `await engine.connect(sender, receiver, *, channel=None) -> ConnectionResult`：
  跨图连接会自动合并 (环境取联集、会话存储合并)。
- `await engine.disconnect(sender, receiver, *, channel=None) -> DisconnectionResult`：
  接收方不再听；没有别的听众时，发送方也离开频道。可能触发自动分割 (两侧各拿到一份 store 副本)。
- `engine.environment(graph) -> Environment`：图的实时环境公开
  handle (不认识的图会抛 `KeyError`)。
- `engine.channel(graph, name)`：实时的广播频道 handle (或
  `None`)：`await ch.send(ChannelMessage(...))` 可以替一张图播种，
  `ch.history` 可以观察流量。
- `engine.get_graph(graph_id) -> GraphTopology` / `engine.list_graphs() -> list[GraphTopology]`
- `await engine.assign_root(creature, *, report_channel="report_to_root") -> RootAssignment`：
  把一只生物升为其所属图的特权节点，并接好报告频道。

配方与恢复进引擎：

- `await engine.apply_recipe(recipe, *, graph=None, pwd=None, llm=None, strict=True, start=True, session=None, session_name="", creature_builder=None, created_ids=None, io="config", on_applied=None) -> GraphTopology`：
  `io` 取 `"config"` (每只生物声明的输入都会运行，读终端的除外)、
  `"none"`、`"hosted"` 或 `"headless"`，意义同 `add_creature`。
  `session` 遵循 `add_creature` 的契约，但会替整张图创建一个
  生态瓶型的 store；`session_name` 不为空时，它从第一条记录起就叫这个名字。
- `await engine.adopt_session(store, *, pwd=None, workspace_overrides=None, llm=None, io="none", missing_images="warn", image_repair_confirmation=None, use_all_parts=False, graph_id=None, closed_members=()) -> str`：
  把已保存的会话恢复进这个运行中的引擎；返回 `graph_id`。保存的 id 只要
  没被运行中的生物或图占用就会保留，见[恢复后的 id](../guides/sessions.md#恢复后的-id)。
- `await engine.attach_session(graph, store)`：把一个
  `SessionStore` 挂到图上 (传路径则就地创建)。
- `engine.successor_of(graph_id) -> str | None`：被合并的图现在属于哪张运行中的图。
- `await engine.checkpoint_graph(graph) -> bool`：保存图现在的样子。

生命周期与输出接线：

- `await engine.start(creature)` / `await engine.stop(creature)` / `await engine.stop_graph(graph)`
- `await engine.wake(creature) -> bool`：生物没在运行时启动它（开始关闭之后不做任何事）；有启动时返回 True。
  来自网页聊天的用户输入（WebSocket、HTTP、laboratory worker）以及 `TerrariumService.inject_input` / `chat`
  都经过它，所以传消息给已停止（未删除）的生物会让它重新运行。
- `await engine.shutdown()`：停止一切、关闭引擎创建的每个 store、
  终结所有订阅者；幂等。
- `await engine.wire_output(creature, target) -> str` / `await engine.unwire_output(creature, edge_id) -> bool`
- `engine.list_output_wiring(creature) -> list[dict]`
- `engine.set_limits(limits)` / `engine.set_host_resources(allowed)`：更改构建时的设置。
- `engine.drives`：它的 [从 Python 使用驱力](../guides/programmatic-drive.md)；Drive 关闭时为 `None`。
- `await engine.wire_output_sink(creature, sink) -> str` / `await engine.unwire_output_sink(creature, sink_id) -> bool`

可观测性：

- `engine.subscribe(filter=None) -> AsyncIterator[EngineEvent]`：
  订阅者在调用当下就注册 (`subscribe()` 到第一次 `await` 之间的
  事件会被缓冲)；跳出循环即解除注册；`shutdown()` 会终结它。
- `engine.status()` (整体) / `engine.status(creature)` (单生物 dict)。

凡是接受 `CreatureRef` / `GraphRef` 的地方，传对象本身或其字符串 id 都行。

### 引擎事件

模块：`kohakuterrarium.terrarium.events`（从包根重导出）。
引擎总线只承载**结构**事件；单只生物的内容（文本、工具活动）
走带类型的轮次接口。

- `EventKind`（`str` 枚举）：`CHANNEL_MESSAGE`、`TOPOLOGY_CHANGED`、
  `SESSION_KIND_CHANGED`、`CREATURE_ADDED`、`CREATURE_STARTED`、
  `CREATURE_STOPPED`、`CREATURE_TURN`（轮次开始或结束；`payload` 有 `is_processing` 与 `turn`）、
  `OUTPUT_WIRE_ADDED`、`OUTPUT_WIRE_REMOVED`、`PARENT_LINK_CHANGED`；Drive 有
  `DRIVE_CREATED`、`DRIVE_UPDATED`、`DRIVE_ASSIGNED`、`DRIVE_UNASSIGNED`、
  `DRIVE_STATUS_CHANGED`、`DRIVE_PROPOSAL_PENDING`、`DRIVE_PROGRESS`、`DRIVE_READY`、
  `DRIVE_DELIVERY_ADMITTED`、`DRIVE_DELIVERY_ACKNOWLEDGED`、`DRIVE_DELIVERY_RETRYING`、
  `DRIVE_DELIVERY_DEAD_LETTERED`、`DRIVE_REGISTRATION_CHANGED`、
  `DRIVE_RUNTIME_RECONFIGURE_REQUIRED`、`DRIVE_ORPHANED`、`DRIVE_RETIRED`。
- `EngineEvent`：`kind`、`creature_id`、`graph_id`、`channel`、
  `payload: dict`、`ts: float`。
- `EventFilter(kinds=None, creature_ids=None, graph_ids=None, channels=None)`：
  各字段按 AND 组合；`None` 表示“任意”；`matches(ev) -> bool`。
- `ConnectionResult`：`channel`、`trigger_id`、`delta_kind`
  （`"nothing"` | `"merge"`）、`graph_id`。
- `DisconnectionResult`：`channels: list[str]`、`delta_kind`
  （`"nothing"` | `"split"`）。

```python
import kohakuterrarium as kt

async with kt.Terrarium(session_dir="runs/") as engine:
    alice = await engine.add_creature("@kt-biome/creatures/general", name="alice")
    bob = await engine.add_creature("@kt-biome/creatures/general", name="bob")

    # 先订阅再改动：subscribe() 到第一个 await 之间的事件会先存着，
    # 不会漏掉。
    events = engine.subscribe(kt.EventFilter(kinds={kt.EventKind.TOPOLOGY_CHANGED}))
    result = await engine.connect(alice, bob, channel="alice_to_bob")
    assert result.delta_kind == "merge"   # 两张图合而为一
    ev = await anext(events)
    print(ev.kind, ev.payload)
```

---

## Creature

模块：`kohakuterrarium.terrarium.creature.host`（重导出为
`kohakuterrarium.Creature`）。引擎对一个运行中 Agent 的句柄。
由 `add_creature` / `with_creature` 返回；不直接构造。

属性：`creature_id`、`name`、`agent: Agent`、`graph_id`、
`listen_channels`、`send_channels`、`is_privileged`、
`parent_creature_id`、`is_running`、`status`（取值为 `"not_started"`、
`"error"`、`"busy"`、`"idle"`、`"stopped"` 之一）。

轮次驱动（委托给底层 `Agent`）：

- `await creature.run(content, **kwargs) -> TurnResult`：
  `timeout=` / `raise_on_error=` 语义与 `Agent.run` 相同。
- `creature.run_stream(content, **kwargs) -> AsyncIterator[TurnEvent]`
- `creature.attach() -> AgentEventStream`：非破坏性、多消费者的
  观察者；带外轮次（触发器、频道消息）也能捕获：

  ```python
  async def listen(creature):
      async with creature.attach() as stream:
          async for ev in stream:
              print(ev)
  ```

- `creature.chat(message) -> AsyncIterator[str]`：只有文字 (`async for piece in
  creature.chat("...")`)；新代码请优先用 `run` / `run_stream`。
- `await creature.inject_event(event, *, correlation_id=None, timeout=None, raise_on_error=False) -> TurnResult`：
  由一个 `TriggerEvent` 开始的轮次；轮次开始之前可用
  `creature.withdraw_event(correlation_id) -> bool` 收回。
- `await creature.inject_input(message, *, source="chat")`：只推入
  输入、不消费输出。

生命周期 / 自省：

- `await creature.start()` / `await creature.stop()`：幂等。
- `creature.pause()` / `creature.resume()`：同它的 Agent。
- `creature.get_status() -> dict`：model、provider、session_id、
  工具、subagents、pwd、频道、特权状态。
- `creature.get_log_entries(last_n=20)` / `creature.get_log_text(last_n=10)`：配方里写了 [`output_log: true`](configuration.md) 的成员最近的条目（`timestamp`、`content`、`entry_type`、`metadata`）与最近的文字；其他生物是空的。

---

## 会话

### `SessionReader`：只读检视

模块：`kohakuterrarium.session.readonly.reader`（重导出为
`kohakuterrarium.SessionReader`）。`.kohakutr` 文件的一站式只读接口。
经 `SessionStore.open_readonly` 打开，读取绝不会更新 `last_active`
或改写 `status`。支持上下文管理器。

- `SessionReader(path)`：文件不存在时抛 `FileNotFoundError`；
  `~` 会展开。
- 属性：`path: Path`、`meta: dict`（session_id、config_type /
  config_path、status 等）、`agents: list[str]`。
- `reader.events(agent=None) -> list[dict]`：追加式事件日志；
  `None` 则拼接所有 Agent 的事件。
- `reader.conversation(agent=None) -> list[dict]`：最终的对话
  快照 (OpenAI message dict)；`None` 表示第一个 Agent 的。
- `reader.channel_messages(channel) -> list[dict]`：某个生态瓶
  频道的历史。
- `reader.turns(agent=None) -> list[TurnView]`：从事件日志重组出的
  活动分支轮次。`TurnView`：`index`、`user_text`、
  `assistant_text`、`tool_calls: list[dict]`、`source`、`ts`。
- `reader.search(query, *, mode="fts", k=10, agent=None) -> list[SearchResult]`：
  `mode` 是 `"fts"` (文字)、`"semantic"` (向量，建过才有)、`"hybrid"` (两者) 或
  `"auto"`；没有索引的会话不会有结果。
- `reader.index() -> int`：临时为 `search` 构建 FTS 索引，写在会话旁边
  `.kt-search` 里单独的文件。
- `reader.close()`：或者用 `with SessionReader(...) as r:`。

```python
import kohakuterrarium as kt

async with kt.Terrarium() as engine:
    creature = await engine.add_creature(
        "@kt-biome/creatures/general", session="runs/student-42.kohakutr", io="headless"
    )
    await creature.run("Hello")

with kt.SessionReader("runs/student-42.kohakutr") as r:
    print(r.meta["status"], r.agents)
    for turn in r.turns():
        print(turn.user_text, "->", turn.assistant_text[:80])
```

### 引擎持有的持久化与恢复

持久化是引擎特性，不需要手动走 `SessionStore` +
`init_meta` + `attach_session` 那套仪式：

- `Terrarium(session_dir="runs/")`：每张图自动开启会话。
- `engine.add_creature(..., session="runs/x.kohakutr")`：单生物存储
  （路径 | `True` | `False` | `SessionStore` | `None`）。
- `engine.apply_recipe(..., session=...)`：配方图共用一个存储。
- `await Terrarium.resume(store_or_path, ...)`：
  从已保存的会话起一个新引擎。
- `await engine.adopt_session(store_or_path, ...) -> str`：
  把会话恢复进运行中的引擎。
- `await engine.shutdown()` 会关闭引擎创建的所有存储
  （文件不再卡在 `status: "running"`）。

`SessionStore`（模块 `kohakuterrarium.session.store`，从包根重导出）
仍是底层原始接口：

- `SessionStore(path, *, flush_every_n_events=None, flush_every_n_seconds=None, writer_lock=False, read_only=False)`：
  以读写模式打开。事件累积到这么多个或这么多秒后一起写入磁盘；`None` 采用一般的数字。
  `writer_lock=True` 会以 `SessionLockedError` 拒绝第二个写入者。
- `SessionStore.open_readonly(path)`：`close()` 绝不修改元数据；
  所有列表 / 预览类消费者都应该用它。
- `store.close(update_status=True)`：幂等；`update_status=True`
  把会话标记为已暂停并更新 `last_active`（只读存储上忽略）。
- 事件 / 对话 / 状态 / 频道 / 任务访问器：见[会话指南](../guides/sessions.md)。

---

## 包

模块：`kohakuterrarium.packages`，一个惰性门面（PEP 562）：名称在首次
属性访问时才解析，导入它本身很便宜。

安装生命周期：

- `ensure(spec, *, deps="auto") -> str`：幂等安装；已安装则立即返回
  包名（不做版本检查，即使 spec 锁定了版本）。批处理脚本开头就该
  调它。
- `install_package_spec(spec, editable=False, name_override=None, *, deps="auto") -> str`：
  `@name` / `@name@version` / `@source/name` 经市场解析；
  git URL 和本地路径直接放行。
- `install_package(source, editable=False, name_override=None, ref=None, *, deps="auto") -> str`：
  git URL 或本地目录。
- `update_package(name, *, deps="auto") -> str`：从市场安装且没有指定版本的包会换成最新版；
  一般的 git clone 会快进更新。锁定版本的、可编辑安装的，以及不是 git clone 的都会被拒绝。
- `untried_note(name) -> str | None`：安装的版本没有在这个 KT 上试过时，要显示的那句话。
- `uninstall_package(name) -> bool`

`deps` 是 Python 依赖策略：`"auto"` 通过
`sys.executable -m pip` 安装清单的 `python_dependencies` +
`requirements.txt`；`"never"` 跳过。未知策略或安装失败抛
`PackageError`。

引用解析与布局：

- `is_package_ref(path) -> bool`：这是不是 `@pkg/...` 路径引用？
- `resolve_package_path(ref) -> Path` / `resolve_any_path(path) -> Path`
- `packages_dir() -> Path`：当前的包目录；遵循
  `KT_CONFIG_DIR`（默认 `~/.kohakuterrarium/packages`）。
- `get_package_root(name) -> Path | None` / `find_package_root_for_path(path) -> Path | None`
- `list_packages()` / `get_package_modules(...)`

清单槽位解析器：`resolve_package_tool`、`resolve_package_io`、
`resolve_package_trigger`、`resolve_package_command`、
`resolve_package_user_command`、`resolve_package_prompt`、
`resolve_package_skills`、`get_package_framework_hints`、
`resolve_package_drive_registration`、`list_package_drive_registrations`。

重导出的类型化错误：`PackageError`、`PackageRefError`、
`PackageNotInstalledError`、`PackagePathNotFoundError`。

```python
from kohakuterrarium import packages

packages.ensure("@kt-biome")                  # idempotent install
path = packages.resolve_package_path("@kt-biome/creatures/swe")
for pkg in packages.list_packages():
    print(pkg["name"], pkg["version"])
```

---

## Browser

模块：`kohakuterrarium.browser`，一个惰性门面（PEP 562）：导入它不会加载
任何子模块，也绝不会导入 Playwright。它是 `browser` 插件背后的运行时，可以
单独使用；见
[浏览器](../guides/browser.md#在你自己的工具或代码里使用浏览器)。

会话与读取：

- `BrowserSession(options, *, downloads_dir=None, driver=None, external_check=None, ...)`：
  一个惰性启动、位于过滤代理之后的 Chromium。操作逐个执行；空闲
  `options.idle_close_s` 后关闭浏览器，下次调用时重新启动；
  `await session.close()` 之后不可再用。
  `async with BrowserSession(...) as session:` 在退出时关闭它。
  没有 `downloads_dir` 时下载会被取消。
  每个连接都会询问 `external_check(host, port) -> str | None`（返回原因即拒绝）。
  `reach() -> Reach` 说明网页以外还能打开什么；不给时全部可以。
- `await session.read_page(url, *, max_chars=1_000_000) -> PageRead`：
  在一个会话其他操作看不到的临时标签页中加载 `url`，并以数据形式返回。
  URL 检查、Agent 与网络策略都与 `navigate` 相同。这不是隔离的读取：这个标签页与会话共用
  cookie、存储、缓存和 service worker。
- `await read_page(url, options=None, *, external_check=None, max_chars=1_000_000, driver=None) -> PageRead`：
  同上，但使用自己的浏览器，并在返回前关闭它。与 `BrowserSession` 一样，除了 `external_check`
  之外不应用任何框架策略。
- `await read_page_for(context, url, options=None, *, max_chars=1_000_000, driver=None) -> PageRead`
  （模块 `kohakuterrarium.builtins.plugins.browser.reading`，不在门面中）：给框架工具用的读取。
  它接收工具的 `ToolContext`，无论插件是否加载，都应用浏览器插件对自身调用所做的检查：
  sandbox 要求 OS 级隔离，或 `options` 要求该生物不能使用的主机资源时，在启动任何东西之前
  抛出 `BrowserUnavailableError`；这样的生物只用自带的 Chromium；每个连接都按 sandbox 的
  网络规则判断；不写入任何下载。所用的 sandbox 是调用开始时上下文 runtime services 中的那个：
  它的 options 变更在读取期间生效，之后才加入或移除的服务不生效。
- `PageRead`：冻结的 dataclass。`url`（跟随重定向后的最终 URL）、
  `status`（`int | None`）、`title`、`html`（脚本运行后序列化的 DOM）、
  `text`（`document.body.innerText`）、`html_truncated`、`text_truncated`。
  `options.secrets` 中配置的密钥以及页面密码框的值会从每一项中脱敏；除此之外内容都是不可信的
  页面文字。
- `BrowserOptions`：插件 options 的冻结 dataclass；
  `BrowserOptions.from_mapping(dict)` 校验普通数据。
- `BrowserResult`：面向 Agent 的操作（`navigate`、`snapshot`、`act`、
  `screenshot`、`evaluate`、`tab_*`）的返回值；`text` 是为模型排好版的文本。

Agent 共享的会话：

- `BROWSER_SERVICE`：插件发布时使用的 `runtime_services` 键（`"browser"`）。
- `BrowserAccess`：带有 `session` 与
  `await prepare(context) -> BrowserSession` 的协议，`prepare` 会执行发布者
  的逐次调用检查。
- `browser_access(context) -> BrowserAccess | None`
- `await agent_session(context) -> BrowserSession | None`：一次工具调用所用的
  Agent 会话；没有加载 browser 插件时为 `None`。

类型化错误（都是 `BrowserError(KTError)`）：`BrowserUnavailableError`
（缺少 Playwright 或 Chromium）、`BrowserLaunchError`、`BrowserClosedError`、
`BrowserTimeoutError`（同时是 `TimeoutError`）、`BrowserStateLostError`、
`NavigationBlockedError`（同时是 `PermissionError`）、`NavigationError`、
`PageNavigatingError`。

<!-- kt-docs: not run: opens example.com -->
```python
from kohakuterrarium import browser

page = await browser.read_page(
    "https://example.com/",
    browser.BrowserOptions(allow_hosts=("example.com",)),
)
print(page.status, page.title, len(page.html))
```

---

## Compose

模块：`kohakuterrarium.compose`。作用于 Agent 和普通可调用对象的
流水线代数。导出：`agent`、`factory`、`step`、`AgentRunnable`、
`AgentFactory`、`ResidentStep`、`CreatureStep`、`BaseRunnable`、`Runnable`、
`Pure`、`pure`、`Sequence`、`Product`、`Fallback`、`FailsWhen`、`Retry`、
`Router`、`Each`、`Until`、`First`、`first`、`Within`、`PipelineIterator`、
`Trace`、`StepRecord`、`StepEvent`、`FlowEnded`。

Agent 包装器：

- `await agent(config, *, engine=None, pwd=None, llm=None, io="none") -> AgentRunnable`：
  持久 Agent（对话跨调用累积）；异步上下文管理器。`config` 是
  `AgentConfig`、路径或 `@pkg/...` 引用；`llm` 遵循标准选择器语法。
  `io` 与 `add_creature` 相同，默认为 `"none"`：管线中的一环不读键盘。
  `engine=None` 时会创建一个私有 `Terrarium` 并随 runnable 一起销毁；
  传入共享引擎可以摊薄启动成本（此时关闭只移除该生物）。
- `factory(config, *, engine=None, pwd=None, llm=None, io="none") -> AgentFactory`：
  临时型：每次调用新建一个 Agent，用完即毁。
  两者也接受 `Terrarium` 的 `drive_*` 参数，用于私有的引擎。
- `step(creature) -> ResidentStep`：生态瓶里的一只生物。不会被关闭，
  保有自己的对话和会话。
- `.returns(kind, *, tries=3)`：这三种和以它们结尾的顺序都有。答案读成
  `kind`，也就是 pydantic 模型或 pydantic 能检查的类型。格式不对时请生物重答；
  答了 `tries` 次还不行就抛 `TurnError`。

生物读到的文本照原样，元组和列表变成分段的文本，模型、dataclass 和 dict
变成 JSON。`/` 开头的文本只有在流水线的调用者自己交进去时才是命令。

运算符（都返回 `BaseRunnable`）：

- `a >> b`：顺序；输出接到下一个的输入。普通可调用对象自动包成
  `Pure`；右侧是 dict 则变成 `Router`。
- `a & b`：并行积；返回元组。首个失败发生时，存活的兄弟会先被
  **取消并 await 完毕**，然后异常才向外传播。
- `a | b`：回退；出异常时用原始输入运行 `b`。回退也失败时，
  主分支的异常作为 `__cause__` 链上。
- `a * N`：最多重试 `N` 次 (立即重试)。`FlowStoppedError` 会穿过 `|` 与 `*`：
  人停下的事不会再试。
- `.retry(max_attempts, *, backoff=0.0, max_backoff=30.0)`：带指数
  退避的重试（每次睡眠翻倍，有上限）。
- `.iterate(initial_input)`：异步迭代器，把输出回喂为下一次输入
  （`it.feed(value)` 可覆盖下一次输入）。
- `.map(fn)` / `.contramap(fn)`：后置 / 前置变换。
- `.fails_when(predicate)`：输出命中谓词时抛 `ValueError`
  （把“坏的成功”变成回退触发条件）。
- `.each(limit=None)`：接受列表或异步可迭代对象，返回列表；
  首个失败会停下其他的。
- `.until(done, limit=None)`：至少运行一轮；`done` 可以是异步的。
- `first(*steps)`：最先出来的结果；全部失败时抛最后一个失败。
- `.within(seconds)`：抛 `TurnTimeoutError`；等人回答的时间不算。

带记录的运行：

- `await flow.trace(x) -> Trace`：`value`（失败时抛出原因）、`ok`、`error`、
  `steps`、`tokens`、`usage`（Token 与花费，含子代理）、`duration_s`；
  `str(trace)` 每一步一行。
- `flow.stream(x)`：产出 `StepEvent(step, event)`，`event` 是 `TurnEvent`，
  最后是 `FlowEnded(trace)`。
- `StepRecord`：`name`、`input`、`output`、`error`、`turns`（每个轮次一个
  `TurnResult`；函数则是空的）、`usage`、`duration_s`。

```python
from kohakuterrarium.compose import agent, factory, pure

async with await agent("@kt-biome/creatures/swe", llm="default") as swe:
    pipeline = swe >> pure(str.strip) >> (lambda t: f"Review:\n{t}")
    result = await (pipeline.retry(3, backoff=1.0))("Implement the feature")
```

---

## Validate

模块：`kohakuterrarium.validate`（重导出为
`kohakuterrarium.validate`）。遇到第一个问题就抛类型化错误的
预检；`kt doctor` 是它的 CLI 包装。

- `validate.config(path) -> AgentConfig`：验证 Agent 配置文件夹 /
  `@pkg` 引用能以完全严格模式解析。
- `validate.terrarium_config(path) -> TerrariumConfig`：验证生态瓶
  配方能解析。
- `validate.llm(selector=None) -> str`：验证选择器能解析且供应商能构造
  （凭据检查，不走网络）；返回规范的
  `provider/name[@variations]` 标识。抛
  `LLMNotConfiguredError` / `ValueError`。
- `validate.creature(path, *, llm_binding=None) -> ValidationReport`：
  完整的干跑构建（`strict=True`、headless IO、从不启动）。
  `ValidationReport`：`name`、`config_path`、`model_identifier`、
  `tools`、`plugins`、`subagents`、`warnings`（配置里写了但 KT 不会用到的内容）。
- `await validate.terrarium(path, *, llm_binding=None) -> TeamReport`：
  对配方的整个团队做同样的检查，接线与实际运行时相同。`TeamReport`：`name`、
  `config_path`、`creatures`（每个成员一份 `ValidationReport`）、`channels`、`warnings`。
- `validate.package(path=".") -> Checked`：包文件夹，连同它列出的每个部分、生物和配方；
  不必先安装，代码会被导入。有错误时抛出 `PackageError`，每个错误一行。`Checked`：`name`、
  `parts`（每种各有几个）、`faults`、`warnings`（各有 `file`、`line`、`text`）。
- `await validate.ping(selector_or_provider=None, *, timeout=30.0) -> str`：
  跑一次最小的 LLM 往返；返回回复文本。
- `await validate.answers(selector, *, timeout=20.0) -> str`：发送一个短请求，返回最先收到的文字；
  比 `ping` 快。会触网的就是这两个。

```python
import kohakuterrarium as kt

kt.validate.config("@kt-biome/creatures/general")
kt.validate.llm("openai/gpt-6.2-sol@reasoning=high")
report = kt.validate.creature("@kt-biome/creatures/general")
await kt.validate.ping("openai/gpt-6.2-sol")
```

---

## Testing

模块：`kohakuterrarium.testing`。

- `ScriptedLLM(script: list[ScriptEntry] | list[str] | None = None)`
  （模块 `kohakuterrarium.testing.llm`）：确定性的供应商。
  **优先直接注入**：每个构造入口都接受实例形式的 `llm=`：
  `Agent.build(cfg, llm=ScriptedLLM([...]))`、
  `engine.add_creature(path, llm=...)`、`compose.agent(cfg, llm=...)`。
  断言接口：`call_count`、`call_log`、`last_messages`、`last_user_message`。
  `ScriptEntry(response="", match=None, delay_per_chunk=0, chunk_size=10, usage=None, breaks=False, find=None, calls=())`。
- `OutputRecorder`（`testing.output`）：捕捉 `writes`（整段文字）、`streams`
  （流式的片段）与 `activities`；`all_text` 与 `stream_text` 把它们接起来。
  `reset()` / `clear_all()`、`assert_text_contains(...)`、`assert_no_text()`、`assert_activity_count(...)`。
- `EventRecorder`（`testing.events`）：`record`、`events`、`of_type`、
  `of_source`、`types_in_order`、`sources_in_order`、`count`、`clear`、`assert_order`、`assert_before`。
- `TestAgentBuilder`（`testing.agent`）：流畅式的单元测试 harness
  （`with_llm_script`、`with_llm`、`with_builtin_tools`、`with_tool`、`with_system_prompt`、
  `with_session`、`with_output`、`with_named_output`、`with_ephemeral`、`build()`）。
  `TestTerrariumBuilder` 对引擎做同样的事。
- `install_llm_seam`、`real_llm_providers`、`LLM_FACTORY_TARGETS`、`RealProviderBlocked`：
  把测试里的每个供应商换成 `ScriptedLLM`。

`bootstrap.llm.create_llm_provider` +
`bootstrap.agent_init.create_llm_provider` 这个 monkeypatch 接缝只为
框架内部构造 Agent 的路径保留（配置文件、恢复、配方）。

```python
import kohakuterrarium as kt
from kohakuterrarium.testing.llm import ScriptedLLM

agent = await kt.Agent.build(
    "@kt-biome/creatures/general", llm=ScriptedLLM(["Hello!"]), io="headless"
)
await agent.start()
result = await agent.run("hi")
assert result.text == "Hello!"
await agent.stop()
```

---

## 另请参阅

- 指南：[编程式用法](../guides/programmatic-usage.md)、
  [组合](../guides/composition.md)、
  [会话](../guides/sessions.md)、[包](../guides/packages.md)、
  [Studio](../guides/studio.md)、[自定义模块](../guides/custom-modules.md)、
  [插件](../guides/plugins.md)。
- 教程：[第一次从 Python 使用](../tutorials/first-python-embedding.md)。
- 参考：[命令行参考](cli.md)、[HTTP API](http.md)、
  [配置文件参考](configuration.md)、[内置功能参考](builtins.md)、
  [插件 hook](plugin-hooks.md)。
- 可运行脚本：[`examples/code/`](https://github.com/Kohaku-Lab/KohakuTerrarium/tree/main/examples/code)：
  `batch_grading.py` 是批处理的范式示例。
