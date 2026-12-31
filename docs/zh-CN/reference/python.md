---
title: Python API
summary: kohakuterrarium 公开的 Python 接口：错误类型、Agent、轮次结果、生态瓶引擎、Creature、对话记录、扩展包、browser、compose、validate 和 testing。
tags:
  - reference
  - python
  - api
---

# Python API

公开 Python 接口的参考。本页上大部分名称和它们的参数，由 `tests/unit/test_docs_python_reference.py` 对照源码检查。

平时要用的东西都可以从包根导入：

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

`compose`、`packages`、`browser` 和 `testing` 是子包，要自己导入（`from kohakuterrarium import packages`、`from kohakuterrarium.compose import agent, factory, pure`、`from kohakuterrarium.testing.llm import ScriptedLLM`）。

按用法一步步讲的文档：[从 Python 使用](../guides/programmatic-usage.md)、[用 Python 编排流程](../guides/composition.md)、[对话与继续](../guides/sessions.md)、[扩展包](../guides/packages.md)。`Studio` 见 [Studio 指南](../guides/studio.md)和 [Studio 的概念](../concepts/studio.md)。

---

## 错误与严格模式

模块：`kohakuterrarium.errors`。框架在编程接口上抛出的错误全都继承自 `KTError`，一个 `except` 就能全部接住。很多子类同时还继承了同一种失败过去抛出的内置异常（`FileNotFoundError` / `ValueError` / `TimeoutError`），所以原来写的 `except` 照样有效。

- `KTError`：所有 KohakuTerrarium 错误的基类。
- `InstallNotWholeError(KTError, ImportError)`：KT 需要的库缺少或版本不合；消息会写出是哪一个，以及修复安装的命令。从 `kohakuterrarium` 本身取用名称时（`from kohakuterrarium import Agent`）才会抛出。
- 配置：
  - `ConfigError(KTError, ValueError)`：Agent / 生态瓶的配置内容无效。
  - `ConfigNotFoundError(ConfigError, FileNotFoundError)`：找不到配置路径或 `@pkg` 引用。
  - `ClosedPathError(ConfigError, PermissionError)`：配置本身，或它指到的某个文件，在不对生物开放的文件夹里。
- 扩展包：
  - `PackageError(KTError, RuntimeError)`：扩展包系统错误的基类。
  - `PackageRefError(PackageError, ValueError)`：`@` 引用格式不对。
  - `PackageNotInstalledError(PackageError, FileNotFoundError)`：`@<pkg>/...` 指的扩展包没有安装。
  - `PackagePathNotFoundError(PackageError, FileNotFoundError)`：扩展包在，子路径不存在。
- LLM：
  - `LLMError(KTError)`：供应商构建或调用失败。
  - `LLMNotConfiguredError(LLMError, ValueError)`：解析不出可用的 LLM（缺密钥、profile 不存在）。
  - `ProviderMissingError(LLMNotConfiguredError)`：模型指定的供应商没有配置。
  - `NoModelYetError(LLMNotConfiguredError)`：还没连接任何模型，也没有指定模型。
  - `UnusableResponseError(LLMError)`：供应商拒绝了请求，或者给出的响应这一轮用不了（始终不符合 schema，或在输出上限内没写出回答）；带 `reason`、`category`、`declined` 和 `keep_text`。
  - `CutCallError(UnusableResponseError)`：回答写到工具调用中途时被输出上限截断；`tool` 是调用的名字，`size` 是参数的字符数，`start` 和 `end` 是参数的开头和结尾。
  - `CutThoughtError(UnusableResponseError)`：还没写出任何文字或调用，整个输出上限就全花在思考上了。
  - `ResponseStreamError(LLMError)`：响应失败，或没确认结束就断了；`code` 是 `response_unconfirmed`、`response_failed` 或 `response_incomplete`。
  - `ForeignAnswerError(LLMError)`：那个地址上应答的不是模型服务；带 `address`、`body` 和 `status_code`。
  - `MediaReferenceError(LLMError)`：请求需要的图片或文件读不到。
- 对话记录：
  - `SessionError(KTError)`：保存或继续对话失败。
  - `SessionNotResumableError(SessionError, ValueError)`：文件在，但没法继续。
  - `SessionNotFoundError(SessionError, NotFoundError, FileNotFoundError)`：指名的对话不存在。
  - `SessionDamagedError(SessionNotResumableError, ConflictError)`：记录文件损坏；继续时还能救回一些内容，`damage` 就是 `repairable`，否则是 `unreadable`。
  - `SessionLockedError(SessionError, ConflictError, RuntimeError)`：另一个写入方正开着这个文件；知道是哪个进程时有 `holder_pid`。
  - `GraphManifestError(SessionNotResumableError)`：保存下来的团队结构用不了。它下面有 `GraphManifestVersionError` 和 `GraphManifestPersistenceError`。
- 轮次执行：
  - `TurnError(KTError)`：这一轮失败了（供应商出错、工具崩溃且无法恢复）。
  - `TurnTimeoutError(TurnError, TimeoutError)`：这一轮超过了 `timeout=` 给的时间，已被取消。
  - `HeldUpError(KTError, RuntimeError)`：某个扩展包的代码一直跑、中间没有 `await`，直到 KT [把它结束掉](../guides/serving.md#服务器停止响应时)；有 `seconds`，以及当时停在哪一行 `place`。
  - `FlowStoppedError(TurnError)`：有人停掉了[流水线](#compose)某一步里的生物，整条流水线跟着停了。
  - `NotDoneError(TurnError)`：`.until()` 把轮数用完了；`last` 是最后一次输出。
  - `AgentNotRunningError(KTError, RuntimeError)`：这个操作要求 Agent 已经启动。
  - `WrongLoopError(KTError, RuntimeError)`：从别的事件循环（不是 Agent 运行所在的那个）要求它跑一轮。
  - `ShutdownIncompleteError(KTError, TimeoutError)`：`stop` 返回时还有任务没收尾；`report` 是 `ShutdownReport`。
  - `ConversationSealedError(KTError, RuntimeError)`：这样停止之后，又有东西往对话里写。
  - `HistoryMutationConflictError(ConflictError)`：现在不能编辑、重新生成或切换分支，比如一轮正在跑；带 `code` 和 `data`。
- MCP：
  - `MCPError(KTError)`：MCP 服务器条目错误和连接错误的基类。
  - `MCPConfigError(MCPError, ConfigError)`：条目无效（transport 不认识、`${VAR}` 没设置）。
  - `MCPConnectionError(MCPError, ConnectionError)`：服务器连不上，或拒绝握手；带 `server`、`url`、`status`。
  - `MCPCommandNotFoundError(MCPConnectionError, FileNotFoundError)`：stdio 服务器的命令启动不了。
  - `MCPTimeoutError(MCPConnectionError, TimeoutError)`：握手没在 `connect_timeout` 内完成。
- 请求类错误（studio 层使用；HTTP adapter 把它们映射成状态码）：`NotFoundError(KTError, KeyError)`、`InvalidRequestError(KTError, ValueError)`、`ConflictError(KTError)`。更细的有 `ArtifactDeletedError(NotFoundError)`、带 `code` 的 `ChannelRenameError(ConflictError)` 和 `WorkspaceMoveError(ConflictError)`、带 `code` 的 `WorkspaceFileError(KTError)`、`ProjectsFileError(KTError, RuntimeError)`，以及机器没有回应时的 `UnansweredError(KTError, ConnectionError)`（`machine`、`code`）。
- 插件：`PluginToolConflictError(ConflictError, ValueError)`：插件提供的工具，名字已经被注册了。
- 外部生物（由另一个程序运行的生物）：`ExternalCreatureError(KTError)`；它下面有 `ExternalCreatureUnsupportedError`（它做不了这件事）、`ExternalBackendBindingError(ExternalCreatureError, LLMNotConfiguredError)`（它的供应商被拿去给别的生物当模型用了）和 `ModelSelectionRestrictedError`（它不允许用这个模型）。
- 输出：`RendererUnavailable(KTError, RuntimeError)`：接着的输出里，没有一个画得出所要的 renderer。
- 插件用来拒绝调用的 `PluginBlockError` 在 `kohakuterrarium.modules.plugin`。

**默认严格。** 代码里用的构造入口（`Agent.build`、`Agent.from_path`、`Terrarium.add_creature`、`Terrarium.apply_recipe`）都带 `strict: bool = True`：LLM 解析不出、工具不认识、插件是坏的，或者某个触发器、子代理条目加载不了，都会直接抛错，不会悄悄降级。交互式前端传 `strict=False`。`Agent.run` / `Creature.run` 失败时抛 `TurnError` / `TurnTimeoutError`，除非你传 `raise_on_error=False`。

```python
import kohakuterrarium as kt

try:
    agent = await kt.Agent.build("@kt-biome/creatures/general")
except kt.errors.KTError as e:
    print(f"setup failed: {e}")
```

---

## Agent

模块：`kohakuterrarium.core.agent`（以 `kohakuterrarium.Agent` 重导出）。单 Agent 运行时：LLM 控制器、工具、触发器、子代理、I/O。

构建：

- `await Agent.build(config, *, llm=None, pwd=None, works_at=None, package_tools_here=None, io="config", strict=True, tools=None, plugins=None, subagents=None, outputs=None, user_commands=None, input_module=None, output_module=None, session=None, environment=None) -> Agent`：在代码里构造 Agent 的标准方式。
  - `config`：配置文件夹路径、`@pkg/...` 引用，或 `AgentConfig` 实例。
  - `llm`：供应商实例（如 `ScriptedLLM`）、选择器字符串（profile / preset 名称、`provider/model[@variations]`，或表示用户默认模型的 `default`）、`LLMProfile`，或 `None`（按配置解析）。
  - `works_at`、`package_tools_here`：让工具[在另一个地方工作](../guides/work-elsewhere.md)，和配置里的同名字段一样。
  - `io`：`"config"`（按声明启动 I/O）、`"none"`（关掉输入）、`"headless"`（关掉输入，默认输出也静音；批处理的默认值）。显式传的 `input_module` / `output_module` 优先于 `io`。
  - `pwd`：生物的工作目录；不传就用进程所在的文件夹。文件夹不存在时生物照样启动，`MissingFolderWarning` 会指出是哪个文件夹。
  - `tools` / `plugins` / `subagents`：在系统提示词组装之前注册的实例（`kt.tool` 适配器、`BasePlugin` 对象、`SubAgentConfig`）。
  - `outputs`：额外的具名输出 `{name: OutputModule}`；`user_commands`：额外的斜杠命令 `{name: UserCommand}`。
  - 返回配置好的 Agent，它**还没开始**运行。
- `Agent.from_path(config_path, *, input_module=None, output_module=None, session=None, environment=None, llm=None, pwd=None, strict=True, tools=None, plugins=None) -> Agent`：同步的底层构造函数；新代码优先用 `build`。

生命周期：

- `async with agent:` 启动它，结束时停掉；也可以自己成对调用 `await agent.start()` / `await agent.stop()`。
- `await agent.run_forever()`：自主运行的主循环（输入模块和触发器驱动 Agent，直到输入结束）。`kt run` 走的就是它；一次性脚本用 `run`。
- `await agent.stop(*, grace=None, force=False) -> ShutdownReport`：不传 `grace` 时，等一切都结束。传了 `grace`（秒），到时间就取消还在跑的东西；`force=True` 则立即取消。如果不得不强行终止什么，或有东西没能结束，抛 `ShutdownIncompleteError`。
- `agent.interrupt()`：取消当前这一轮（不阻塞）。传 `send_now=True` 时，用户的下一条消息会告诉模型哪些请求被打断了，让它回去接着做。`send_now="<pending_id>"` 只把排队中的那一条消息发出去，其他的继续排队。
- `await agent.interrupt_and_wait(*, timeout=10.0, send_now=False)`：同上，并且等这一轮结束。
- `agent.pause()` / `agent.resume()`，用 `agent.paused` 读状态：暂停的 Agent 不开始任何一轮；收到的东西排队等着。

驱动轮次的方法（见[轮次结果与事件](#轮次结果与事件)）：

- `await agent.run(content, *, timeout=None, source="programmatic", raise_on_error=True, commands=False) -> TurnResult`：`commands=True` 时，以 `/` 开头的文字按斜杠命令处理。不需要跑一轮的命令返回空结果。
- `agent.run_stream(content, *, timeout=None, source="programmatic", commands=False) -> AsyncIterator[TurnEvent]`
- `await agent.run_until_settled(content, *, timeout=None, idle_timeout=None, on_wait=None, wait_notice_every=None, enough=None, source="programmatic", raise_on_error=True, commands=False) -> TurnResult`：先跑这一轮，再跑它的后台工作随后带回来的每一轮。`text` 是最后一条回复；有结果、消息或定时器并进这一轮时，一条回复就到此为止。`await agent.wait_until_settled(...)` 只等待，什么也不发；`agent.settled` 表示是不是什么事都不剩了。只剩后台任务在跑时，每隔几秒问一次 `enough`，返回 `True` 就结束这两种等待。
- `await agent.run_event(event, *, timeout=None, raise_on_error=False) -> TurnResult`：由一个 `TriggerEvent` 发起的一轮。

运行时扩展（模型从下一次请求起知道每一项变化）：

- `agent.add_tool(tool, origin=None)`：一次调用完成 registry + executor + 提示词；按 `tool_name` 幂等（重复添加会替换工具和它的来源）。`origin` 是 `ToolOrigin`，默认为 `runtime`。
- `agent.set_tool_enabled(name, enabled) -> bool`：为这个 Agent 停用或启用一个工具（停用后对模型隐藏、调用时拒绝，并随对话保存）；返回状态是否改变。名称没注册时抛 `NotFoundError`。用 `agent.is_tool_enabled(name)` 和 `agent.disabled_tools` 查询。
- `await agent.add_plugin(plugin, *, enabled=True)`：在 `start()` 之后添加，也会触发插件的 `on_load`。
- `agent.add_subagent(config)`：注册一个 `SubAgentConfig`；模型从下一轮起可以调用它。同名配置会被替换。
- `agent.remove_subagent(name) -> bool`：撤掉一个子代理；它正在跑的任务会跑完。返回它之前是否注册过。
- `await agent.add_trigger(trigger, trigger_id=None) -> str` / `await agent.remove_trigger(id_or_trigger) -> bool`：添加并启动一个触发器，或停止并移除它。
- `agent.set_system_prompt_section(owner, content)`：提示词里归 `owner` 管理的一段；`content` 为空就删掉。`agent.update_system_prompt(content, replace=False)` 追加到提示词里；`replace=True` 时用它替换整个提示词。
- `agent.add_slip(text, *, source, key=None, in_summary=False, meta=None, lasting=False, any_branch=False) -> str`：随下一次请求给模型一段文字，用户在对话里看不到；还在等待时，可以用 `agent.withdraw_slip(id)` 撤回。
- `agent.refresh_system_prompt()`：按现在的实际情况重新组装提示词。如果提示词已经随请求发出去过，模型会在最新消息旁读到差异，提示词本身到下一次压缩时才改。
- `agent.get_system_prompt() -> str`：现在应有的提示词。`agent.prompt_changes() -> list[str]` 列出已发出的提示词里还没有的部分。

其他运行时控制：

- `agent.post_event(event) -> asyncio.Future | None`：立即把一个 `TriggerEvent` 排进队列，Agent 事件循环里的任何任务都可以调用。接走这个事件的那一轮结束时，future 随之完成；Agent 不再接收事件时返回 `None`。
- `agent.controller.conversation.change(message, **fields) -> Message`：把 `message` 换成改过这些字段（例如 `content`）的一条，并返回新的那条。`Message` 本身不会改变，直接给字段赋值会抛出 `FrozenInstanceError`。`get_messages()` 列出现有的消息。
- `agent.waiting_events -> list[dict]`：等着运行中（或暂停中）的 Agent 处理的内容，从旧到新：`id`、`kind`、`from`、`channel`、`preview`、`editable`；带文件的用户消息还有 `files`（文件名）和 `text`（文字内容）。
- `await agent.inject_input(content, source="programmatic", pending_id=None) -> bool`：推入输入，但不读取输出。如果它被正在跑的那一轮顺带处理，没有单独开一轮，返回 `False`。
- `agent.edit_pending(pending_id, content) -> bool` / `agent.cancel_pending(pending_id) -> bool`：修改或丢掉一条还在等待的消息。
- `await agent.regenerate_last_response(...)`、`await agent.edit_and_rerun(message_idx, new_content, ...) -> bool`、`await agent.rewind_to(message_idx)`、`await agent.select_branch(turn_index=None, branch_id=None) -> int`：在新分支上重新回答、改一条消息再重跑、丢掉后面的内容、从记录过的某个分支接着走。Agent 忙的时候抛 `HistoryMutationConflictError`。
- `await agent.conversation_records() -> list[ConversationRecord]`：当前分支上发生过的事，从旧到新（[字段](plugin-hooks.md#插件可以向生物要什么)）。
- `agent.turn_input_ids -> tuple[str, ...]`：正在跑的这一轮认领的新用户输入的 pending id，从旧到新；中途并进来的输入从认领那一刻起就列出，即使最后发现它是空的。没有轮次在跑时为 `()`。重跑（regenerate / edit）和没有字符串 id 的输入不算在内。
- `agent.switch_model(profile_name) -> str` / `agent.llm_identifier() -> str`
- `agent.attach_session_store(store, *, capture_activity=True)`：接上一个 `SessionStore` 作为写入端。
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

- `agent.capture_context() -> ContextSnapshot` 是**同步**的：不要 await 它。它给当前生效的对话分支拍一份独立、不可变的快照，父级不受影响。还没完成的原生工具调用组会被排除，保证截下来的前缀供应商能接受。
- `creature.capture_context() -> ContextSnapshot` 和 `engine.capture_context(creature) -> ContextSnapshot` 同步转给那只生物的 Agent。
- `ContextSnapshot` 从 `kohakuterrarium` 导出。`messages` 和 `provenance` 每次返回新解码出来的容器，改它们影响不到快照和父级。`to_dict()` / `ContextSnapshot.from_dict(data)` 可以序列化再还原。`conversation()` 另建一个独立的 `Conversation`。
- provenance 记录来源 Agent、分支路径/视图、轮次和分支 ID、事件水位、记录文件路径，以及能拿到时的模型。它说明上下文从哪里来，并不是指向源分支的实时引用。

```python
from kohakuterrarium import ContextSnapshot

snapshot = agent.capture_context()
serialized = snapshot.to_dict()
restored = ContextSnapshot.from_dict(serialized)
side_context = restored.conversation()
```

拍快照本身不调用 LLM。默认开启的 `fork` 子代理派发时用一份快照，并且要求隔离的供应商（沿用父级模型时，`fork()` 返回另一个实例）。做不到这种隔离的供应商会被拒绝，不会复用。`/btw`（顺便问）开一段单独保留、给用户看的旁路对话；它的问题和回答都不进入父级的 LLM 输入。限制、接着问、持久化和 `fork_enabled: false` 见[子代理](../guides/sub-agents.md#fork-与-btw)。

### `@kt.tool` / `FunctionTool`

模块：`kohakuterrarium.modules.tool.function`（以 `kohakuterrarium.tool` / `kohakuterrarium.FunctionTool` 重导出）。把普通的同步或异步函数变成 Agent 工具：名称取函数名，描述取 docstring 第一行，JSON schema 参数按类型注解生成。同步函数通过 `asyncio.to_thread` 运行。名为 `context` 的参数会收到 `ToolContext`。函数返回的内容会变成文本。想让模型看到图片，就返回一个 `ImagePart`，或者返回里面带它的列表（`["Here it is:", ImagePart(url=...)]`）。

- `tool(fn=None, *, name=None, description=None, execution_mode=ExecutionMode.DIRECT, url_arguments=(), network_hosts=(), network_access=False, changes_nothing=False) -> FunctionTool | decorator`：可以写成 `@tool`、`@tool(name=..., description=...)`，或直接调用 `tool(existing_fn)`。几个网络相关的关键字参数设置同名的 `BaseTool` 属性，沙箱插件据此拦截（见[自定义模块](../guides/custom-modules.md#声明网络使用)）。`changes_nothing` 是 `True`，或一个以调用参数为输入的函数，表示哪些调用不需要先问你。
- `FunctionTool(fn, *, name=None, description=None, execution_mode=..., url_arguments=(), network_hosts=(), network_access=False, changes_nothing=False)`：它背后的类。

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

模块：`kohakuterrarium.core.turn`（四个类型都从包根重导出）。`run`、`run_stream` 和 `attach` 返回或产出的带类型观察接口。

- `TurnResult`：完整一轮的结果：
  - `status: str`：`"ok"` | `"error"` | `"timeout"` | `"interrupted"` | `"stopped"`（插件结束了这一轮；`error` 说明原因）| `"rejected"`（这一轮根本没跑：Agent 已停止或暂停）。
  - `ok: bool`：属性，即 `status == "ok"`。
  - `text: str`：生物说的全部内容，工具调用前后的话之间隔一个段落。流里的 `TextChunk` 则按模型写出来的原样给。
  - `error: str | None`：status 不是 ok 时的失败详情。
  - `tool_calls: list[Activity]`：`tool_start` / `tool_done` / `tool_error` 这几种活动。
  - `activities: list[Activity]`：这一轮所有非文字的事件。
  - `usage: dict | None`：Token 用量，供应商报了才有。
  - `duration_s: float`
  - `error_details: dict`：除了 `error` 之外关于失败还知道些什么。`refusal` 是模型服务拒绝了什么：它的 `kind`（`key`、`credit`、`model`、`context` 等）和对方的原话 `said`。
  - `interrupted_by_user: bool`：这一轮是不是被人打断的。
  - `correlation_id: str | None`：这一轮回应的是哪个事件。
- `TextChunk`：`text: str`；流式返回的一段 assistant 文字。
- `Activity`：`kind: str`、`detail: str`、`metadata: dict`；一个非文字事件（`tool_start`、`tool_done`、`tool_error`、`subagent_start`、`subagent_done`、`processing_start`、`processing_end`、`processing_error`、`session_info`、`ask_text`、带 `url` 的 `assistant_image`、表示对话在回答之外要告诉你的事（比如某个插件失败了）的 `file_note`，等等）。
- `TurnEnded`：`result: TurnResult`；`run_stream` 的结束事件。
- `TurnEvent = TextChunk | Activity | TurnEnded`：流产出的联合类型。
- `AgentEventStream`：`Creature.attach()` 背后的观察者：既是异步上下文管理器，也是 `TurnEvent` 的异步迭代器；不干扰原有流程，支持多个消费者。生物停止时它结束。

几条要知道的语义：

- `run` 遇到 `"timeout"` 抛 `TurnTimeoutError`，遇到 `"error"` 抛 `TurnError`；其他结果直接返回。传 `raise_on_error=False`，就总能拿到 `TurnResult`，自己按 `result.status` 分支。
- `timeout=` 会真的**打断**这一轮（控制器循环被取消并展开收尾），不会丢下一个还在烧 Token 的轮次不管。它从调用时开始计时，排在正在跑的轮次后面等待的时间也算，收尾可能最多再花十秒。花在等待某个有人能回答的问题上的时间不算。
- `run_stream` 迭代途中绝不抛错：错误以 `Activity(kind="processing_error")` 的形式出现，也在最后的 `TurnEnded(result)` 里。想提前跳出循环，用 `contextlib.aclosing` 包住流，这一轮会立刻被打断。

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

<a id="terrarium-引擎"></a>

## 生态瓶引擎

模块：`kohakuterrarium.terrarium.engine.engine`（以 `kohakuterrarium.Terrarium` 重导出）。多 Agent 运行时引擎。进程里运行的所有生物都由它托管；单独一个 Agent 就是只有一只生物的团队（代码里叫 graph）。

构建：

- `Terrarium(*, pwd=None, session_dir=None, drive_config=None, drive_registrations=None, drive_store=None, host_resources=True, data_dir=None, limits=None, served=False)`：只有引擎本身。
  - `session_dir` 开启 **autosession**：每个新团队在那里得到一个 `.kohakutr` 记录文件。单独添加的生物，文件以它的 id 命名（`<creature_id>.kohakutr`）；配方建出的团队，以及合并或拆分产生的团队，以团队的 id 命名（`<graph_id>.kohakutr`）。
  - `data_dir`：引擎里生物的插件把比对话活得久的文件放在这里；不传就用配置目录。
  - `drive_config`、`drive_registrations`、`drive_store`：见[从 Python 使用 Drive](../guides/programmatic-drive.md)。`from_recipe`、`resume` 和 `with_creature` 也接受它们。
  - `host_resources=False`：引擎里的生物不能使用属于整台电脑的东西，比如已安装的浏览器（见[主机级资源](../guides/ui-extensions.md#主机级资源)）。
  - `limits`：一个 `kohakuterrarium.utils.limits.Limits`，表示账号能做什么。`None` 表示没有限制。
  - `served=True`：生物提的问题有人看得到，所以问题会一直等回答。
- `await Terrarium.from_recipe(recipe, *, pwd=None, llm=None, io="config", session=None) -> Terrarium`：应用了配方的引擎（`TerrariumConfig`，或 YAML 路径 / `@pkg` 引用）；参数和 `apply_recipe` 的相同。
- `await Terrarium.resume(store, *, pwd=None, workspace_overrides=None, llm=None, io="none", missing_images="warn", image_repair_confirmation=None, use_all_parts=False) -> Terrarium`：新建引擎，并接上一个保存好的对话（`SessionStore` 或路径；`llm` 是选择器字符串或供应商）。`io` 同 `add_creature`；默认不启用保存下来的配置里的输入。`workspace_overrides` 给个别生物换一个文件夹，不能和 `pwd` 同时用（[对话](../guides/sessions.md#在命令行继续)）。图片文件已经不在时，`missing_images` 取 `"warn"`、`"ignore"` 或 `"error"`。对于[从别处来的对话](../guides/sessions.md#从别处来的记录)，有些内容只由它的记录文件指定，`use_all_parts=True` 才会使用；不传时这些内容被略过，并发出 `LeftOutWarning`。
- `await Terrarium.with_creature(config, *, pwd=None, io=None) -> tuple[Terrarium, Creature]`：一次调用建好引擎和一只生物；`io` 同 `add_creature`。
- `async with Terrarium() as engine: ...`：`__aexit__` 会调用 `shutdown()`。

添加、移除和查询生物：

- `await engine.add_creature(config, *, graph=None, creature_id=None, llm=None, pwd=None, works_at=None, package_tools_here=None, start=True, is_privileged=None, parent_creature_id=None, spawn_limit=None, io=None, strict=True, session=None, name=None, tools=None, plugins=None) -> Creature`
  - `config`：路径 / `@pkg/...` 引用、`AgentConfig`、`CreatureConfig`，或一个建好的 `Creature`（给建好的生物传构建参数会抛错）。
  - `session`：控制持久化：传路径，就在这个文件上新建 store；`True` 在默认记录目录里新建（`session_dir`，否则 `KT_SESSION_DIR`，否则配置目录里的 `sessions`）；`False` 即使开着 autosession 也不保存；传 `SessionStore` 就直接挂上；`None`（默认）跟随引擎（autosession / 团队已有的 store / 不保存）。
  - `is_privileged`：这只生物能用 `group_*` 工具改整个团队，而不只是它自己和它的帮手。`None`（默认）表示是，除非 `parent_creature_id` 指明了创建它的生物。不会把建好的生物降级。
  - `spawn_limit`：它下面最多能活着几只生物；只能在它所处的层级和配置给出的数字基础上调低。
  - `io`：路径或 `AgentConfig` 默认为 `"config"`（声明的输入和输出都运行），`CreatureConfig` 默认为 `"none"`，要传 `io="config"` 才使用它声明的输入。`"hosted"` 是去掉终端打印输出的 `"none"`：`Studio` 和服务器用的就是它。
  - `llm` / `strict` / `tools` / `plugins`：约定同 `Agent.build`。
  - `works_at`、`package_tools_here`：让工具[在另一个地方工作](../guides/work-elsewhere.md)，和配置里的同名字段一样。
  - `name`：创建时覆盖显示名称。
- `await engine.remove_creature(creature, *, split=True, subtree=False)`：停止并移除；团队可能因此自动拆分（`split=False` 让它保持为一个）。它的帮手和频道交给创建它的生物；`subtree=True` 把它下面的全部一起移除。
- `await engine.bud(creature, *, name="", turn=None, branch=None, folder="", task="", word="") -> Creature`：在同一个团队里分化出第二只生物，对话、设置和记忆笔记都一样；原来那只不会被打断。需要对话记录（session）。它从 `turn` 之后接着走，不给就带上到现在为止的全部内容。`folder` 是 `"own"`（Git 项目的一个 worktree）、`"same"`，或空字符串（能用第一种就用第一种）。`task` 说给新的那只，`word` 说给原来那只。见[一只生物分化成两只](../guides/become-two.md)。
- `await engine.give_back(bud) -> Creature`：芽体写下原来那只应该知道的事，然后离开。返回原来那只，不等那一轮结束。
- `await engine.set_spawn_budget(creature, *, limit=..., first=..., ratio=...)`：改它下面最多能活着几只生物（`limit`），或它整条线上每一只下面能活几只（`first`、`ratio`）。`"unlimited"` 取消限制，`"default"` 清掉设置过的值。
- `engine.get_creature(creature_id) -> Creature` / `engine.list_creatures() -> list[Creature]`
- Python 风格的访问方式：`engine[id]`、`id in engine`、`for c in engine`、`len(engine)`。

频道与拓扑（团队里的频道都是广播：每个收听者都收到每一条发言）：

- `await engine.add_channel(graph, name, description="", *, direct=False, creator=None, closed=None) -> ChannelInfo`
- `await engine.update_channel(graph, name, *, description=None, closed=None) -> ChannelInfo`：`None` 表示该字段不变。关闭的频道，只有创建者那一方和特权生物能往里加成员。
- `await engine.rename_channel(graph, old, new) -> str`
- `await engine.remove_channel(graph, name) -> TopologyDelta`：可能触发自动拆分。
- `await engine.connect(sender, receiver, *, channel=None) -> ConnectionResult`：跨团队连接会自动合并（环境取并集，对话记录合并）。
- `await engine.join_channel_graph(creature, graph_id, channel) -> str`：把一只生物所在的团队并到某个频道所在的团队里，好在那里接线；返回团队的 id。
- `await engine.enroll_members(graph) -> str`：让一个团队现有的成员一直留在一起，没有共同的频道也一样，直到移除某一只。
- `await engine.disconnect(sender, receiver, *, channel=None) -> DisconnectionResult`：接收方不再收听；没有别人收听这个频道时，发送方也离开它。可能触发自动拆分（两边各拿一份 store 副本）。
- `engine.environment(graph) -> Environment`：团队实时环境的公开句柄（团队不存在时抛 `KeyError`）。
- `engine.channel(graph, name)`：实时广播频道的句柄（或 `None`）：用 `await ch.send(ChannelMessage(...))` 给团队投入第一条消息，用 `ch.history` 观察往来内容。
- `engine.get_graph(graph_id) -> GraphTopology` / `engine.list_graphs() -> list[GraphTopology]`
- `await engine.assign_root(creature, *, report_channel="report_to_root") -> RootAssignment`：把一只生物提升为它所在团队的特权生物，并接好汇报频道。

应用配方、把对话接进来继续：

- `await engine.apply_recipe(recipe, *, graph=None, pwd=None, llm=None, strict=True, start=True, session=None, session_name="", creature_builder=None, created_ids=None, io="config", on_applied=None) -> GraphTopology`：`io` 取 `"config"`（每只生物声明的输入都运行，读终端的除外）、`"none"`、`"hosted"` 或 `"headless"`，含义同 `add_creature`。`session` 遵循 `add_creature` 的约定，但为整个团队建一个 terrarium 类型的 store；`session_name` 非空时，从第一条记录起就用这个名字。
- `await engine.adopt_session(store, *, pwd=None, workspace_overrides=None, llm=None, io="none", missing_images="warn", image_repair_confirmation=None, use_all_parts=False, graph_id=None, closed_members=()) -> str`：在这个运行中的引擎里继续一个保存好的对话；返回 `graph_id`。保存的 id 只要没被运行中的生物或团队占用，就沿用；见[继续后的 id](../guides/session-files.md#继续之后的-id)。
- `await engine.attach_session(graph, store)`：给团队挂上 `SessionStore`（传路径则在那里新建）。
- `engine.successor_of(graph_id) -> str | None`：被合并掉的团队现在并入了哪个运行中的团队。
- `await engine.checkpoint_graph(graph) -> bool`：把团队现在的状态保存下来。

生命周期与输出转发：

- `await engine.start(creature)` / `await engine.stop(creature)` / `await engine.stop_graph(graph)`
- `await engine.wake(creature) -> bool`：生物没在运行就启动它（开始关闭之后什么也不做）；确实启动了返回 True。网页聊天（WebSocket attach、HTTP chat、lab worker）来的用户输入，以及 `TerrariumService.inject_input` / `chat` 都经过它，所以给已停止（没移除）的生物发消息，会让它重新跑起来。
- `await engine.shutdown()`：停掉一切，关闭引擎建的所有 store，结束订阅者；幂等。
- `await engine.wire_output(creature, target) -> str` / `await engine.unwire_output(creature, edge_id) -> bool`
- `engine.list_output_wiring(creature) -> list[dict]`
- `engine.set_limits(limits)` / `engine.set_host_resources(allowed)`：修改构造时设的这两项。
- `engine.drives`：它的 [Drive 运行时](../guides/programmatic-drive.md)；Drive 关闭时为 `None`。
- `await engine.wire_output_sink(creature, sink) -> str` / `await engine.unwire_output_sink(creature, sink_id) -> bool`

观察引擎：

- `engine.subscribe(filter=None) -> AsyncIterator[EngineEvent]`：调用的当下就完成订阅（`subscribe()` 到第一次 `await` 之间的事件会缓冲起来）；跳出循环即取消订阅；`shutdown()` 会结束它。
- `engine.status()`（整体汇总）/ `engine.status(creature)`（单只生物的 dict）。

凡是接受 `CreatureRef` / `GraphRef` 的地方，传对象本身或它的字符串 id 都行。

### 引擎事件

模块：`kohakuterrarium.terrarium.events`（从包根重导出）。引擎总线只传**结构**事件；单只生物的内容（文字、工具活动）走带类型的轮次接口。

- `EventKind`（`str` 枚举）：`CHANNEL_MESSAGE`、`TOPOLOGY_CHANGED`、`SESSION_KIND_CHANGED`、`CREATURE_ADDED`、`CREATURE_STARTED`、`CREATURE_STOPPED`、`CREATURE_TURN`（一轮开始或结束；`payload` 里有 `is_processing` 和 `turn`）、`CREATURE_LOOK`、`CREATURE_PLACE`（生物换了工作地点，或者到那里的连接断开、恢复）、`OUTPUT_WIRE_ADDED`、`OUTPUT_WIRE_REMOVED`、`PARENT_LINK_CHANGED`；Drive 相关的有 `DRIVE_CREATED`、`DRIVE_UPDATED`、`DRIVE_ASSIGNED`、`DRIVE_UNASSIGNED`、`DRIVE_STATUS_CHANGED`、`DRIVE_PROPOSAL_PENDING`、`DRIVE_PROGRESS`、`DRIVE_READY`、`DRIVE_DELIVERY_ADMITTED`、`DRIVE_DELIVERY_ACKNOWLEDGED`、`DRIVE_DELIVERY_RETRYING`、`DRIVE_DELIVERY_DEAD_LETTERED`、`DRIVE_REGISTRATION_CHANGED`、`DRIVE_RUNTIME_RECONFIGURE_REQUIRED`、`DRIVE_ORPHANED`、`DRIVE_RETIRED`。
- `EngineEvent`：`kind`、`creature_id`、`graph_id`、`channel`、`payload: dict`、`ts: float`。
- `EventFilter(kinds=None, creature_ids=None, graph_ids=None, channels=None)`：各字段之间是 AND 关系；`None` 表示“不限”；`matches(ev) -> bool`。
- `ConnectionResult`：`channel`、`trigger_id`、`delta_kind`（`"nothing"` | `"merge"`）、`graph_id`。
- `DisconnectionResult`：`channels: list[str]`、`delta_kind`（`"nothing"` | `"split"`）。

```python
import kohakuterrarium as kt

async with kt.Terrarium(session_dir="runs/") as engine:
    alice = await engine.add_creature("@kt-biome/creatures/general", name="alice")
    bob = await engine.add_creature("@kt-biome/creatures/general", name="bob")

    # Subscribe BEFORE mutating: events emitted between subscribe()
    # and the first await are buffered, so none are lost.
    events = engine.subscribe(kt.EventFilter(kinds={kt.EventKind.TOPOLOGY_CHANGED}))
    result = await engine.connect(alice, bob, channel="alice_to_bob")
    assert result.delta_kind == "merge"   # two graphs became one
    ev = await anext(events)
    print(ev.kind, ev.payload)
```

---

## Creature

模块：`kohakuterrarium.terrarium.creature.host`（以 `kohakuterrarium.Creature` 重导出）。引擎里一个运行中 Agent 的句柄。由 `add_creature` / `with_creature` 返回；不直接构造。

属性：`creature_id`、`name`、`agent: Agent`、`graph_id`、`listen_channels`、`send_channels`、`is_privileged`、`parent_creature_id`、`is_running`、`status`（`"not_started"`、`"error"`、`"busy"`、`"idle"`、`"stopped"` 之一）。

驱动轮次的方法（转给底层的 `Agent`）：

- `await creature.run(content, **kwargs) -> TurnResult`：`timeout=` / `raise_on_error=` 的语义同 `Agent.run`。
- `creature.run_stream(content, **kwargs) -> AsyncIterator[TurnEvent]`
- `creature.attach() -> AgentEventStream`：不干扰原有流程、支持多个消费者的观察者；旁路发起的轮次（触发器、频道消息）也看得到：

  ```python
  async def listen(creature):
      async with creature.attach() as stream:
          async for ev in stream:
              print(ev)
  ```

- `creature.chat(message) -> AsyncIterator[str]`：只给文字（`async for piece in creature.chat("...")`）；新代码优先用 `run` / `run_stream`。
- `await creature.inject_event(event, *, correlation_id=None, timeout=None, raise_on_error=False) -> TurnResult`：由一个 `TriggerEvent` 发起的一轮；这一轮还没开始时，`creature.withdraw_event(correlation_id) -> bool` 可以把它撤回。
- `await creature.inject_input(message, *, source="chat")`：推入输入，但不读取输出。

生命周期和状态查询：

- `await creature.start()` / `await creature.stop()`：幂等。
- `creature.pause()` / `creature.resume()`：就是它 Agent 的那两个。
- `creature.get_status() -> dict`：model、provider、session_id、工具、子代理、pwd、频道、是否特权。
- `creature.get_log_entries(last_n=20)` / `creature.get_log_text(last_n=10)`：配方里设了 [`output_log: true`](configuration.md#生态瓶配置-terrariumyaml) 的成员最新的条目（`timestamp`、`content`、`entry_type`、`metadata`）和最新的文字；其他生物返回空。

---

<a id="会话"></a>

## 对话记录

### `SessionReader`：只读查看

模块：`kohakuterrarium.session.readonly.reader`（以 `kohakuterrarium.SessionReader` 重导出）。读 `.kohakutr` 记录文件的一站式只读接口。它通过 `SessionStore.open_readonly` 打开，读取绝不会刷新 `last_active`，也不会改 `status`。支持上下文管理器。

- `SessionReader(path)`：文件不存在时抛 `FileNotFoundError`；`~` 会展开。
- 属性：`path: Path`、`meta: dict`（session_id、config_type / config_path、status 等）、`agents: list[str]`。
- `reader.events(agent=None) -> list[dict]`：只追加的事件日志；`None` 把所有 Agent 的事件拼在一起。
- `reader.conversation(agent=None) -> list[dict]`：最终的聊天记录快照（OpenAI 消息 dict）；`None` 表示第一个 Agent 的。
- `reader.channel_messages(channel) -> list[dict]`：某个生态瓶频道的历史。
- `reader.turns(agent=None) -> list[TurnView]`：从事件日志里重组出的当前分支上的各轮。`TurnView`：`index`、`user_text`、`assistant_text`、`tool_calls: list[dict]`、`source`、`ts`。
- `reader.search(query, *, mode="fts", k=10, agent=None) -> list[SearchResult]`：`mode` 是 `"fts"`（按词）、`"semantic"`（按向量，建过向量才有）、`"hybrid"`（两者都用）或 `"auto"`；没有索引的记录搜不出任何结果。
- `reader.index() -> int`：临时为 `search` 建 FTS 索引，写在记录文件旁 `.kt-search` 里的单独文件中。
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

### 引擎自带的保存与继续

保存由引擎负责，不用手动走 `SessionStore` + `init_meta` + `attach_session` 那一套：

- `Terrarium(session_dir="runs/")`：每个团队自动建记录。
- `engine.add_creature(..., session="runs/x.kohakutr")`：按生物指定 store（路径 | `True` | `False` | `SessionStore` | `None`）。
- `engine.apply_recipe(..., session=...)`：配方建出的团队共用一个 store。
- `await Terrarium.resume(store_or_path, ...)`：从保存好的对话起一个新引擎。
- `await engine.adopt_session(store_or_path, ...) -> str`：在运行中的引擎里继续。
- `await engine.shutdown()` 关闭引擎建的所有 store（文件不会再卡在 `status: "running"`）。

`SessionStore`（模块 `kohakuterrarium.session.store`，从包根重导出）仍然是底层接口：

- `SessionStore(path, *, flush_every_n_events=None, flush_every_n_seconds=None, writer_lock=False, read_only=False)`：以读写方式打开。事件攒到一定条数或过了一定秒数后一起写盘；`None` 采用常规数值。`writer_lock=True` 会用 `SessionLockedError` 拒绝第二个写入方。
- `SessionStore.open_readonly(path)`：`close()` 绝不改元数据；凡是做列表或预览的代码都用它。
- `store.close(update_status=True)`：幂等；`update_status=True` 把对话标为已暂停，并刷新 `last_active`（只读 store 上忽略）。
- 读取事件 / 对话 / 状态 / 频道 / 任务的方法：见[对话与继续](../guides/sessions.md)。

---

## 扩展包

模块：`kohakuterrarium.packages`，一个惰性门面（PEP 562）：名称到第一次访问属性时才解析，所以导入它开销很小。

安装与卸载：

- `ensure(spec, *, deps="auto") -> str`：幂等安装；已经装过就立即返回扩展包名（不检查版本，即使 spec 固定了版本）。批处理脚本开头就该调它。
- `install_package_spec(spec, editable=False, name_override=None, *, deps="auto") -> str`：`@name` / `@name@version` / `@source/name` 通过市场解析；git URL 和本地路径不经市场，按原样安装。
- `install_package(source, editable=False, name_override=None, ref=None, *, deps="auto") -> str`：git URL 或本地目录。
- `update_package(name, *, deps="auto") -> str`：从市场安装、当时没指定版本的扩展包，会换成最新版；普通的 git clone 做 fast-forward。固定了版本的、可编辑安装的，以及不是 git clone 的扩展包，都会拒绝更新。
- `untried_note(name) -> str | None`：装的版本没在当前这个 KT 上试过时，要显示给你的那句话。
- `uninstall_package(name) -> bool`

`deps` 决定怎么处理 Python 依赖：`"auto"` 用 `sys.executable -m pip` 安装清单里的 `python_dependencies` 和 `requirements.txt`；`"never"` 跳过。策略不认识或安装失败时抛 `PackageError`。

引用解析与目录布局：

- `is_package_ref(path) -> bool`：这是不是一个 `@pkg/...` 路径引用？
- `resolve_package_path(ref) -> Path` / `resolve_any_path(path) -> Path`
- `packages_dir() -> Path`：当前使用的扩展包目录；遵循 `KT_CONFIG_DIR`（默认 `~/.kohakuterrarium/packages`）。
- `get_package_root(name) -> Path | None` / `find_package_root_for_path(path) -> Path | None`
- `list_packages()` / `get_package_modules(...)`

清单各项的解析器：`resolve_package_tool`、`resolve_package_io`、`resolve_package_trigger`、`resolve_package_command`、`resolve_package_user_command`、`resolve_package_prompt`、`resolve_package_skills`、`get_package_framework_hints`、`resolve_package_drive_registration`、`list_package_drive_registrations`。

这里也重导出了带类型的错误：`PackageError`、`PackageRefError`、`PackageNotInstalledError`、`PackagePathNotFoundError`。

```python
from kohakuterrarium import packages

packages.ensure("@kt-biome")                  # idempotent install
path = packages.resolve_package_path("@kt-biome/creatures/swe")
for pkg in packages.list_packages():
    print(pkg["name"], pkg["version"])
```

---

## Browser

模块：`kohakuterrarium.browser`，一个惰性门面（PEP 562）：导入它不会加载任何子模块，更不会导入 Playwright。它是 `browser` 插件背后的运行时，也可以单独使用；见[浏览器](../guides/browser.md#在你自己的工具或代码里使用浏览器)。

session 与页面读取：

- `BrowserSession(options, *, downloads_dir=None, driver=None, external_check=None, ...)`：一个用到时才启动的 Chromium，前面挂着做过滤的网络代理。操作一次执行一个；空闲超过 `options.idle_close_s` 后浏览器关闭，下次调用时重启；`await session.close()` 则是彻底关掉。`async with BrowserSession(...) as session:` 在退出时关闭它。没有 `downloads_dir` 时，下载会被取消。每个连接都会询问 `external_check(host, port) -> str | None`（返回原因就拒绝）。`reach() -> Reach` 说明网页之外还能打开什么；不给的话什么都能打开。
- `await session.read_page(url, *, max_chars=1_000_000) -> PageRead`：在一个临时标签页里加载 `url`，session 的其他操作看不到这个标签页，内容以数据形式返回。URL 检查、网络代理和网络策略都和 `navigate` 一样。它并不是隔离的：这个标签页和 session 共用 cookie、存储、缓存和 service worker。
- `await read_page(url, options=None, *, external_check=None, max_chars=1_000_000, driver=None) -> PageRead`：同样的读取，但单开一个浏览器，返回前关掉。和 `BrowserSession` 一样，除了 `external_check` 不套用任何框架策略。
- `await read_page_for(context, url, options=None, *, max_chars=1_000_000, driver=None) -> PageRead`（在模块 `kohakuterrarium.builtins.plugins.browser.reading` 里，不在门面上）：给框架工具用的读取。它接收工具的 `ToolContext`，不管插件有没有加载，都做浏览器插件对自己的调用做的那些检查：沙箱要求 OS 级隔离，或 `options` 要用这只生物无权使用的主机资源时，在启动任何东西之前就抛 `BrowserUnavailableError`；这样的生物只用自带的 Chromium；每个连接都按沙箱的网络规则判断；不写任何下载文件。用的是调用开始时上下文 runtime services 里的那个沙箱：它的选项在读取过程中改变会生效，之后才加入或移除的服务不生效。
- `PageRead`：frozen dataclass。`url`（跟随重定向后的最终地址）、`status`（`int | None`）、`title`、`html`（脚本执行后序列化出的 DOM）、`text`（`document.body.innerText`）、`html_truncated`、`text_truncated`。`options.secrets` 里配置的密钥，以及页面上密码框的值，会从所有字段里抹掉；除此之外，内容就是不可信的网页文字。
- `BrowserOptions`：插件选项的 frozen dataclass；`BrowserOptions.from_mapping(dict)` 校验普通数据。
- `BrowserResult`：面向 Agent 的操作（`navigate`、`snapshot`、`act`、`screenshot`、`evaluate`、`tab_*`）的返回值；`text` 已经排成给模型看的格式。

Agent 共用的 session：

- `BROWSER_SERVICE`：插件发布服务时用的 `runtime_services` 键（`"browser"`）。
- `BrowserAccess`：一个协议，带 `session` 和 `await prepare(context) -> BrowserSession`，后者套用发布方对每次调用做的检查。
- `browser_access(context) -> BrowserAccess | None`
- `await agent_session(context) -> BrowserSession | None`：这次工具调用可用的 Agent session；没加载浏览器插件时为 `None`。

带类型的错误（都是 `BrowserError(KTError)`）：`BrowserUnavailableError`（缺少 Playwright 或 Chromium）、`BrowserLaunchError`、`BrowserClosedError`、`BrowserTimeoutError`（同时是 `TimeoutError`）、`BrowserStateLostError`、`NavigationBlockedError`（同时是 `PermissionError`）、`NavigationError`、`PageNavigatingError`。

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

模块：`kohakuterrarium.compose`。把 Agent 和普通可调用对象组合成流水线的代数。导出：`agent`、`factory`、`step`、`AgentRunnable`、`AgentFactory`、`ResidentStep`、`CreatureStep`、`BaseRunnable`、`Runnable`、`Pure`、`pure`、`Sequence`、`Product`、`Fallback`、`FailsWhen`、`Retry`、`Router`、`Each`、`Until`、`First`、`first`、`Within`、`PipelineIterator`、`Trace`、`StepRecord`、`StepEvent`、`FlowEnded`。

Agent 包装器：

- `await agent(config, *, engine=None, pwd=None, llm=None, io="none") -> AgentRunnable`：常驻的 Agent（对话在多次调用间累积）；异步上下文管理器。`config` 是 `AgentConfig`、路径或 `@pkg/...` 引用；`llm` 按标准的选择器语法写。`io` 和 `add_creature` 的一样，默认为 `"none"`：流水线里的一环不读键盘。`engine=None` 时会建一个私有的 `Terrarium`，并随这个 runnable 一起销毁；传一个共享引擎可以分摊启动开销（这时关闭只移除这只生物）。
- `factory(config, *, engine=None, pwd=None, llm=None, io="none") -> AgentFactory`：一次性的。每次调用新建一个 Agent，用完销毁。这两个也接受 `Terrarium` 的 `drive_*` 参数，用在私有引擎上。
- `step(creature) -> ResidentStep`：生态瓶里的一只生物。它不会被关闭，保留自己的对话和记录。
- `.returns(kind, *, tries=3)`：上面三个有，以它们之一结尾的顺序组合也有：把回答读成 `kind`，即一个 pydantic 模型，或 pydantic 能校验的类型。不合要求的回答会退给生物重答；答了 `tries` 次还不行，抛 `TurnError`。

交给生物的值里，文字照原样读，元组和列表读成分段文字，模型、dataclass 和 dict 读成 JSON。以 `/` 开头的文字，只有当它是流水线的调用者亲手传进来的时候，才算命令。

运算符（都返回 `BaseRunnable`）：

- `a >> b`：顺序执行；前者的输出接到后者的输入。普通可调用对象自动包成 `Pure`；右边是 dict 就变成 `Router`。
- `a & b`：并行；返回元组。一旦有一个失败，其余还在跑的会先被**取消并 await 完毕**，然后异常才往外抛。
- `a | b`：兜底；`a` 抛异常时，用原始输入运行 `b`。`b` 也失败时，`a` 的异常会挂在 `__cause__` 上。
- `a * N`：最多尝试 `N` 次（立即重试）。`FlowStoppedError` 会直接穿过 `|` 和 `*`：被人叫停的事不会再试。
- `.retry(max_attempts, *, backoff=0.0, max_backoff=30.0)`：按指数退避重试（每次等待时间翻倍，有上限）。
- `.iterate(initial_input)`：异步迭代器，把输出喂回去当下一次输入（`it.feed(value)` 可以覆盖下一次输入）。
- `.map(fn)` / `.contramap(fn)`：后处理 / 预处理。
- `.fails_when(predicate)`：输出满足条件时抛 `ValueError`（让“成功但结果不对”也能触发兜底）。
- `.each(limit=None)`：接收列表或异步可迭代对象，返回列表；第一个失败会让其余的停下。
- `.until(done, limit=None)`：至少跑一轮；`done` 可以是异步的。
- `first(*steps)`：取最先出来的结果；全部失败时抛最后一个失败。
- `.within(seconds)`：超时抛 `TurnTimeoutError`；等人的时间不算。

带记录地运行：

- `await flow.trace(x) -> Trace`：`value`（失败时抛出失败原因）、`ok`、`error`、`steps`、`tokens`、`usage`（Token 和费用，含子代理）、`duration_s`；`str(trace)` 每一步一行。
- `flow.stream(x)`：产出 `StepEvent(step, event)`，其中 `event` 是 `TurnEvent`，最后产出 `FlowEnded(trace)`。
- `StepRecord`：`name`、`input`、`output`、`error`、`turns`（每一轮一个 `TurnResult`；普通函数则为空）、`usage`、`duration_s`。

```python
from kohakuterrarium.compose import agent, factory, pure

async with await agent("@kt-biome/creatures/swe", llm="default") as swe:
    pipeline = swe >> pure(str.strip) >> (lambda t: f"Review:\n{t}")
    result = await (pipeline.retry(3, backoff=1.0))("Implement the feature")
```

---

## Validate

模块：`kohakuterrarium.validate`（以 `kohakuterrarium.validate` 重导出）。运行前的预检，遇到第一个问题就抛带类型的错误；命令行上对应 `kt doctor`。

- `validate.config(path) -> AgentConfig`：Agent 配置文件夹 / `@pkg` 引用能按完全严格模式解析。
- `validate.terrarium_config(path) -> TerrariumConfig`：生态瓶配方能解析。
- `validate.llm(selector=None) -> str`：选择器能解析，并且供应商构造得出来（检查凭据，不走网络）；返回规范形式的标识 `provider/name[@variations]`。抛 `LLMNotConfiguredError` / `ValueError`。
- `validate.creature(path, *, llm_binding=None) -> ValidationReport`：完整试构建一次（`strict=True`、headless IO、从不启动）。`ValidationReport`：`name`、`config_path`、`model_identifier`、`tools`、`plugins`、`subagents`、`warnings`（配置里写了、但 KT 不会用的内容）。
- `await validate.terrarium(path, *, llm_binding=None) -> TeamReport`：对配方的整个团队做同样的检查，按实际运行的方式连好。`TeamReport`：`name`、`config_path`、`creatures`（每只一个 `ValidationReport`）、`channels`、`warnings`。
- `validate.package(path=".") -> Checked`：检查一个扩展包文件夹，连同它列出的所有内容、它的生物和配方；不必先安装，代码会被导入。有问题时抛 `PackageError`，每个问题一行。`Checked`：`name`、`parts`（每一类有多少个）、`faults`、`warnings`（每条有 `file`、`line`、`text`）。
- `await validate.ping(selector_or_provider=None, *, timeout=30.0) -> str`：做一次最小的 LLM 往返，返回回复的文字。
- `await validate.answers(selector, *, timeout=20.0) -> str`：发一个很短的请求，返回最先回来的文字；比 `ping` 快。只有这两个会访问网络。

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

- `ScriptedLLM(script: list[ScriptEntry] | list[str] | None = None)`（模块 `kohakuterrarium.testing.llm`）：行为确定的供应商。**优先直接注入**：所有构造入口都接受用 `llm=` 传实例：`Agent.build(cfg, llm=ScriptedLLM([...]))`、`engine.add_creature(path, llm=...)`、`compose.agent(cfg, llm=...)`。用来断言的接口：`call_count`、`call_log`、`last_messages`、`last_user_message`。`ScriptEntry(response="", match=None, delay_per_chunk=0, chunk_size=10, usage=None, breaks=False, find=None, calls=())`。
- `OutputRecorder`（`testing.output`）：记录 `writes`（整段文字）、`streams`（流式片段）和 `activities`；`all_text` 和 `stream_text` 把它们拼起来。`reset()` / `clear_all()`、`assert_text_contains(...)`、`assert_no_text()`、`assert_activity_count(...)`。
- `EventRecorder`（`testing.events`）：`record`、`events`、`of_type`、`of_source`、`types_in_order`、`sources_in_order`、`count`、`clear`、`assert_order`、`assert_before`。
- `TestAgentBuilder`（`testing.agent`）：链式写法的测试 harness，给单元测试式的 Agent 测试用（`with_llm_script`、`with_llm`、`with_builtin_tools`、`with_tool`、`with_system_prompt`、`with_session`、`with_output`、`with_named_output`、`with_ephemeral`、`build()`）。`TestTerrariumBuilder` 对引擎做同样的事。
- `ScriptedExternalCreature`（`testing.external`）：按脚本走轮次、不驱动真实程序的[外部生物](../guides/external-creatures.md)：`queue(...)`、`release()`、`is_parked`。
- `FakeChatApp` 和 `FakeChat`（`testing.chat_app`）：内存版[聊天应用](../guides/custom-modules.md#聊天应用)。`FakeChat` 是人这一侧：`bot`、`place`、`write`、`react`、`edit`、`cut`（连接断开）、`texts(place)`。
- `FakeClock(start)`（`testing.clock`）：只有测试能拨动的时钟，测定时器和时间用：`await advance(seconds, settled)`、`set(now)`、`sleep(seconds)`（模拟电脑睡眠）、`waiters`。
- `install_llm_seam`、`real_llm_providers`、`LLM_FACTORY_TARGETS`、`RealProviderBlocked`（`testing.llm_seam`）：在一次测试运行里，把所有供应商都换成 `ScriptedLLM`。`install_llm_seam` 返回 `LLMSeam`，它的 `built` 列出发出去过的模型；`real_llm_providers` 是一个上下文，里面允许创建真实的供应商。
- `FakeLLMProvider`（`testing.fake_llm_provider`）：给要走 profile 和密钥的测试用：照 `script_path` 指的文件回答，每一轮重新读一次，并记下拿到的 `api_key`。

`bootstrap.llm.create_llm_provider` + `bootstrap.agent_init.create_llm_provider` 这处 monkeypatch 接缝，只留给框架在内部自己构造 Agent 的路径（配置文件、继续对话、配方）。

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

- 指南：[从 Python 使用](../guides/programmatic-usage.md)、[用 Python 编排流程](../guides/composition.md)、[对话与继续](../guides/sessions.md)、[扩展包](../guides/packages.md)、[Studio](../guides/studio.md)、[自定义模块](../guides/custom-modules.md)、[插件](../guides/plugins.md)。
- 教程：[第一次从 Python 使用](../tutorials/first-python-embedding.md)。
- 参考：[命令行参考](cli.md)、[HTTP API](http.md)、[配置文件参考](configuration.md)、[内置功能](builtins.md)、[插件 hook](plugin-hooks.md)。
- 可直接运行的脚本：[`examples/code/`](https://github.com/Kohaku-Lab/KohakuTerrarium/tree/main/examples/code)；批处理的标准写法看 `batch_grading.py`。
