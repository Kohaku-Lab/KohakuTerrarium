---
title: 插件 hook
summary: 插件可注册的所有生命周期 hook、触发时机，以及会收到的 payload。
tags:
  - reference
  - plugin
  - hooks
---

# 插件 hooks

这份文档整理所有提供给插件的生命周期、LLM、工具、子代理与 callback hook。这些 hook 由 `kohakuterrarium.modules.plugin` 里的 `Plugin` protocol 定义；`BasePlugin` 提供默认的 no-op 实现。实际接线点在 `bootstrap/plugins.py`。

先了解[插件的概念](../concepts/modules/plugin.md)会更容易懂。怎么写，见[插件](../guides/plugins.md)和[自定义模块](../guides/custom-modules.md)。

## 返回值语义

- **转换型 hooks**（`pre_*`、`post_*`）：返回 `None` 代表保持原值不变；返回新值则会取代传入下一个插件或框架的值。
- **Callback hooks**（`on_*`）：返回值会被忽略；属于 fire-and-forget。

Hook 抛出异常，或返回的类型和表格所列不同，就算失败：结果不采用，轮次照常进行，会话会说一次是哪个插件的哪个 hook 失败、原因是什么（`kind` 为 `file_note` 的 `Activity`）。子代理里的失败会在父代理的会话里说。表格里是普通 `def` 的 hook 写成 `async def`，也算失败。

## 阻断

任何 `pre_*` hook 都可以抛出 `PluginBlockError` 来短路该操作。框架会把错误往外呈现，请求不再继续，且对应的 `post_*` hook **不会** 触发。Callback hooks 不能阻断。

---

## 生命周期 hooks

| Hook | 签名 | 触发时机 | 返回值 |
|---|---|---|---|
| `on_load` | `async on_load(ctx: PluginContext) -> None` | 插件被加载到 Agent 时。 | 忽略 |
| `on_unload` | `async on_unload() -> None` | 插件被卸载，或 Agent 停止时。 | 忽略 |
| `on_disable` | `def on_disable() -> None` | 运行时 `PluginManager.disable()` 生效后（状态确实改变、列表已刷新）；此时不会调用 `on_unload`。每次实际生效的停用只调用一次：未改变状态的停用与卸载时都不会调用。同步运行（`async def` 的 hook 不会被运行，只记录警告）且必须尽快返回。它只是生命周期通知，不是拆除屏障：管理器不会等待在此启动的清理，已在进行中的 hook 调用也可能仍在运行。重新启用会再次调用 `on_load`，此时清理可能尚未完成，因此持有资源的插件需自行安排清理与之后 `on_load` 的先后顺序，并在 `on_unload` 中等待清理完成。抛出的异常只记录日志，不会撤销停用。 | 忽略 |
| `should_apply` | `def should_apply(ctx: PluginContext) -> bool` | 每次调用 hook 之前。 | `False` 表示在这个上下文略过此插件。 |
| `contribute_commands` | `def contribute_commands() -> dict[str, BaseCommand]` | 加载之后，接上控制器时。 | 控制器命令名称的对应表。 |
| `contribute_termination_check` | `def contribute_termination_check() -> Callable[[TerminationContext], TerminationDecision \| None] \| None` | 接上终止条件时。 | 检查函数，或 `None`。 |

`context.working_dir`、`context.model` 与 `context.session_id` 是读取当下的值，切换之后也一样。`PluginContext` 让插件能访问所在的 Agent、会话存储、记忆（`context.scratchpad`）、registry、控制器、子代理管理器，以及 `switch_model(...)`、`inject_event(...)`、`inject_message_before_llm(...)` 等辅助方法。`inject_event(...)` 在返回前就把事件排进队列：运行中的轮次在下一个轮次边界取用，闲置的 Agent 则开始一轮。`inject_message_before_llm(...)` 只在下一次请求中，把一条消息放在最新一条旁边；请用 `user` 角色，因为多数供应商把 `system` 当作系统提示词的一部分，缓存就认不出它。插件也可以用 `applies_to = {agent_names, model_patterns}` 声明固定的筛选条件。

`add_slip(text, key=None, in_summary=False, meta=None)` 让模型在下一次请求时读到一段文字，用户看到的对话里不会出现；返回的 id 可以交给 `withdraw_slip(id)`，在放进对话之前收回。它不会开始新的轮次。同一个 `key` 还在等待的纸条会被取代，离开分支时那个分支的纸条会丢掉。纸条随会话记录，下次压缩时离开上下文；`in_summary=True` 让摘要可以使用它。文字本身要说明它从哪里来。

在 hook 中读取 `context.model_identity` 可取得宿主控制器当前选用的只读 `ModelIdentity`，包括只切换变体的情况。它包含 `provider`（设置识别码）、`provider_name`（设置的名称）、`preset`（预设名称）、`model`（请求的模型名称）和 `selected_variations`（正规化的变体选择）。未知值为 `None`；空映射表示已知预设未选择变体。切换后请重新读取，先前取得的对象不会改变。此属性不代表独立子代理或压缩请求所用的模型。

没有预设配置的客户端可能只提供模型名称。对于外部生物，即使外部运行器尚未确认切换，此属性也会反映 KT 当前的选择。若运行器拒绝切换，再次读取时会得到还原后的选择。

`context.room` 是同一个模型的上下文。少于 100,000 个 Token 时 `room.small` 为真，`room.tokens` 是大小（不知道时为 0），`room.of(limit)` 是你自己的上限按比例缩小后的值。会在提示里加入很多内容的插件应该照着它做。

---

## 插件可以向生物要什么

`PluginContext` 也提供自带模型或文件的插件所需的东西。类型由 `kohakuterrarium.modules.plugin` 导出。

| 成员 | 给什么 |
|---|---|
| `await conversation()` | `list[ConversationRecord]`：生物当前分支上发生的事，由旧到新。会话没有保存时为空。 |
| `creature` | `CreatureInfo`：`name`（创建时的名字，改名不会变）、`config_ref`（创建时用的引用；路径会写成完整的，KT 知道文件夹搬过家时也不变；没有就是设置的名字）、`project_key`、`working_dir`、`called`（现在的名字）。 |
| `await memory()` | `list[MemoryNote]`：生物现在有的笔记，包括会话的、团队的和保留的，各有 `name`、`text`、`where`、`changed`、`whole`。`whole` 为 `False` 表示在会话开始和压缩之后，生物只拿到笔记的名字或开头。 |
| `await sessions(ids)` | `dict[str, SessionInfo]`：插件记着的那些会话后来怎么样了，每个 id 一项。见[下文](#插件记着的会话)。 |
| `await drives()` | `list[DriveInfo]`：生物正在做的目标与其他 Drive，由旧到新，已结束的也在内。各有 `drive_id`、`kind`（目标为 `goal`）、`title`、`status`、`objective`（目标要达成什么）、`stopped`（进行中或受阻的为什么没有下一轮，否则为空）、`created`、`changed`。 |
| `data_dir()` | 插件放文件的文件夹，比会话活得久：`<账户数据>/plugins/<插件名>`，不存在就创建。没有账号时在设置目录里。UI owner 用 `context.data_dir` 拿到同一个文件夹。 |
| `background_model(selector="")` | `BackgroundModel`：`llm`、`name`、`is_own`、`parallel`；生物没有可用的模型时为 `None`。由调用者关闭 `llm`。 |
| `await build_agent(config, role="child", ...)` | 插件在生物旁边运行的 `Agent`，还没启动。参数与 `Agent.build` 相同。会话会留下[它的记录](#生物旁边的代理)。 |
| `record_usage(role, usage, llm=None)` | 把一次请求的 `prompt_tokens`、`completion_tokens`、`cached_tokens`、`total_tokens` 以 `role` 的名义算进会话总量，不算作生物的上下文。`llm` 是所问的模型：给了它，这些 Token 才有费用。 |

`ConversationRecord` 的字段：

| 字段 | 意思 |
|---|---|
| `event_id`、`time`、`turn` | 在会话中的位置。 |
| `kind` | `message`、`tool`、`slip`、`memory` 或 `compaction`。 |
| `sender` | `user`、`creature` 或另一只生物的名字。不是谁写的（例如计时器）则为空。 |
| `text` | 消息、工具的主要参数，或记忆条目的新内容。绝不含工具输出。 |
| `name` | 工具、记忆条目，或 slip 的 key。 |
| `source` | slip 是谁加的：插件或 KT 某部分的名字。记忆项目则是它的位置：`session`、`team`（整个图共享的笔记）或 `kept`（以后的会话也有的笔记）；各处可以各有一条同名的。生物的记录里只有它自己或它的用户改过的团队笔记。用户的消息则是从哪里来：`chat`、`cli`、`mcp`、`programmatic`，或其他前端给的名字。没有记录的会话为 `unknown`。 |
| `ok` | 调用失败或被停止时为 `False`。 |
| `visible` | 生物的上下文里是否还有它：没有被压缩掉，也没有被清除。 |
| `written_by` | `sender` 为 `user` 的消息：写的人不是这里的用户，而是把会话送给他的人时，是那个人的名字；否则为空。 |
| `pearls` | 一次工具调用做出或修改的珍珠，各是一个 `PearlRef`：`pearl_id`、`number`（版本，和页面上显示的一样）、`kind`、`title`。用户删掉的不在内。KT 3.0 之前记录的调用只有当时显示的图片。 |

其他生物的消息就是这只生物读到的原文。KT 3.0 之前记录的会话只有缩短过的内容。

### 生物旁边的代理

要分好几步做的事，用 `build_agent()` 做一个插件自己的代理：

```python
async def watch(context, llm):
    agent = await context.build_agent(
        AgentConfig(name="watcher", system_prompt=PROMPT, tool_format="native"),
        role="watcher",
        llm=llm,
        tools=[look_up],
        io="headless",
    )
    async with agent:
        result = await agent.run("What matters in this?")
```

- 从第一轮起，它看到、想到、调用和回答的一切都记在生物的会话里。用户在页面的 Debug > 轨迹，或已保存会话的轨迹标签页里读；在终端则是 Debug 页按 `w`。生物什么都不会察觉，`conversation()` 里也没有。
- 每做一个代理就有一份自己的记录，同一个 `role` 依次编号。属于同一件事的工作请留用同一个代理。
- 它和它的子代理用掉的，以插件的名字算进会话。不要再用 `record_usage()` 报告一次。
- 恢复会话时不会再启动它：请做一个新的。分叉会带走到那里为止的记录。送给别人或下载的会话里没有这些记录，搜索也找不到。
- 只有内容属于这个会话的工作才放在这里。其他的请用不留记录的 `Agent.build()`，并自己报告 Token。
- 会话没有保存时什么都不记。不在运行中的生物里调用会抛出 `RuntimeError`。

### 插件记着的会话

在 `data_dir()` 里有文件的插件，可能比用户更久地记得一个会话。引用之前先问：

```python
from kohakuterrarium.modules.plugin import BasePlugin, PluginContext

class Diary(BasePlugin):
    name = "diary"

    def __init__(self, options=None):
        super().__init__()
        self.notes = {}                 # 它记下的 id，按会话

    async def on_load(self, context: PluginContext) -> None:
        for session_id, info in (await context.sessions(self.notes)).items():
            if info.state == "deleted":
                del self.notes[session_id]
```

生物所在会话的 id 是 `context.session_store.load_meta()["session_id"]`。`SessionInfo` 的字段：

| 字段 | 意思 |
|---|---|
| `session_id` | 你问的 id。 |
| `state` | `saved`；`deleted`：用户删掉了，请忘掉从它知道的一切；或 `unknown`。 |
| `hidden` | 用户是否在列表里把它收起来了。这时不要主动提起它；用户可能再把它放回来，所以留着你知道的。 |
| `given_by` | 把副本送给用户的人的名字，否则为空。那个人写的消息在对话里有 `written_by`。 |

`unknown` 不代表已删除。以下情况 KT 都会这样回答：会话是在文件管理器里或 KT 3.0 之前删掉的、放在 KT 不列出的文件夹里，以及工作节点连不到主机时的每一个会话。与别的会话合并过或拆分过的会话，只要还有一个带着它内容的会话在，就是 `saved`。分叉是独立的会话：分叉还是 `saved` 时，原来的可以是 `deleted`。在工作节点上由主机回答，因为列表在主机上。从别的电脑拿来、不是通过 KT 赠送的会话文件，不会说明是谁写的。

同一个项目的所有子文件夹与 Git worktree 的 `project_key` 都相同，可以当文件夹名。

把用户在选项里选的 `provider/model` 交给 `background_model()`，它就用那一个，不能用时会抛出错误。没有给的时候只用生物自己的供应商，所以内容不会送给还没看过它的人。顺序是：你标了 `background: true` 的模型（[设置](configuration.md)）、KT 所知该供应商与厂商的小模型、生物自己的模型并用最少的推理（`is_own`）。`parallel` 为 `False` 表示服务器不该同时收到另一个请求，请等轮次结束。

生物[分化成两只](../guides/become-two.md)时，新的那只一开始就有插件用 `set_state` 存在会话里的数据副本。只属于原来那只的 key（例如它花了多少），写在类属性 `not_for_buds = frozenset({"spent"})` 里。

`examples/plugins/turn_journal.py` 用到 `build_agent()`、`memory()`、`sessions()`、`drives()` 以外的全部。

---

## LLM hooks

| Hook | 签名 | 触发时机 | 返回语义 |
|---|---|---|---|
| `pre_llm_call` | `async pre_llm_call(messages: list[dict], **kwargs) -> list[dict] \| None` | 每次 LLM 请求前（控制器、子代理、compact 都会走）。 | `None` 保留原消息；返回新 list 则取代。可抛出 `PluginBlockError`。 |
| `post_llm_call` | `async post_llm_call(messages: list[dict], response: str, usage: dict, **kwargs) -> str \| None` | 最后的 assistant 消息组装完成后。 | `None` 保留文字；返回的字符串会改写它，再交给下一个插件或最终输出。 |

`pre_llm_call` 把文字加在哪里，决定这次请求的费用。供应商从对话的开头开始缓存，所以加在前面或写进较早消息里的文字，每次一变，它后面的全部内容就都没有缓存。请加在最后：写进最后一条消息，或在它后面加一条 `user` 消息。多数情况有比这个 hook 更简单的做法：

| 文字 | 用什么给 |
|---|---|
| 一直有效，偶尔改变 | `get_prompt_content(context)`：KT 在每次请求前询问，把差异放在最新消息旁告诉模型 |
| 说一次，留在对话里 | `context.add_slip(text)` |
| 每次请求都不同，例如时间 | `context.inject_message_before_llm("user", text)`：只在下一次请求中 |

`post_llm_call` 改变最后的 assistant 文字时，运行时会发送 `assistant_message_edited` 活动标记，让 UI 能查核这次改写。

---

## 工具可见性贡献

插件可以在不动 registry 的前提下，缩小提供给模型的工具目录。`PluginManager` 会按类别取各贡献的交集，所以每个插件只能让目录变小。

| Hook | 签名 | 触发时机 | 返回语义 |
|---|---|---|---|
| `get_tool_visibility` | `def get_tool_visibility(context: PluginContext) -> ToolVisibility \| None` | 每次构建原生请求的 tool schemas 与 provider-native tools 之前，以及组装系统提示词时。 | `None` 不限制。`ToolVisibility(allowed_tools=..., allowed_subagents=...)` 只保留指定名称；空的 `frozenset` 隐藏整个类别。 |

`ToolVisibility` 的字段：

- `allowed_tools: frozenset[str] | None`：`None` 表示不限制。
- `allowed_subagents: frozenset[str] | None`：`None` 表示不限制。
- `hidden_tools: frozenset[str]`：按名称隐藏的工具。它和 `allowed_tools` 不同，不影响其他工具，适合用来隐藏插件自己的工具。

得到的目录还会与 renderer 的可用性取交集：声明了 `requires_renderers` 的工具，在没有任何已接上的输出报告那些 renderer 时会隐藏。它同时决定原生 schema，以及每个会提到工具的提示词区段：`## Available Functions`、`## Function Documentation`、`## Tool guidance`、调用示例与 `{{ tools }}` 模板变量。提示词在构建时与刷新时组装，所以每次请求都不同的贡献，要等下一次刷新才会反映在提示词里。

## 工具贡献

| Hook | 签名 | 触发时机 | 返回语义 |
|---|---|---|---|
| `contribute_tools` | `def contribute_tools() -> list[BaseTool]` | 每个插件实例一次：构建 Agent 时，或插件被加入、启用或加载时。 | 插件启用期间工具保持注册，停用或取消注册时移除。名称已被使用时抛出 `PluginToolConflictError`。 |
| `contribute_subagents` | `def contribute_subagents(folders: list[Path]) -> list[SubAgentConfig]` | 构建 Agent 时、工作文件夹改变时，以及每次问模型之前（这时在线程里）。 | 只要有返回而且插件启用，这些子代理就存在。`folders` 是项目的文件夹，仓库根目录在最前、工作文件夹在最后；`project_subagents: false` 时是空的。名称相同时，配置里和 `.kt/subagents` 的子代理优先；Agent 没有的工具会略过。 |

---

## 工具 hooks

| Hook | 签名 | 触发时机 | 返回语义 |
|---|---|---|---|
| `pre_tool_dispatch` | `async pre_tool_dispatch(call: ToolCallEvent, context: PluginContext) -> ToolCallEvent \| None` | 解析之后、交给 executor 之前。 | `None` 保留调用；返回的事件会改写工具名称或参数。可抛出 `PluginBlockError`。 |
| `pre_tool_execute` | `async pre_tool_execute(args: dict, **kwargs) -> dict \| None` | 即将运行工具时。 | `None` 保留 `args`；返回新 dict 则取代。可抛出 `PluginBlockError`。`kwargs` 包含 `tool_name`、`job_id`。 |
| `post_tool_execute` | `async post_tool_execute(result: ToolResult, **kwargs) -> ToolResult \| None` | 工具完成后（包含错误结果）。 | `None` 保留结果；返回新 `ToolResult` 则取代。`kwargs` 包含 `tool_name`、`job_id`、`args`。 |
| `on_call_end` | `async on_call_end(call: CallEnd) -> StopTurn \| None` | 工具或子代理调用结束后（包含被拒绝的调用），在下一次请求模型之前。 | `None` 不改变任何东西；`StopTurn(reason)` 结束该轮：不再请求模型，用户会看到 `Stopped: <reason>`，Agent 等待下一个输入。 |
| `on_request` | `async on_request() -> StopTurn \| None` | 每次请求模型之前，子代理的也一样；外部代理则在每一轮之前。生物的驱力等着下一轮时，两轮之间也会问：在返回 `None` 之前驱力都停着。 | `None` 放行；`StopTurn(reason)` 改为结束该轮，即使用户写了新的内容。 |
| `allow_more` | `allow_more() -> bool` | 用户让生物超过结束该轮的上限继续做。`StopTurn` 的 `parts` 里有 `more` 时才会提供。 | 这个插件有这样的上限并且提高了，就返回 `True`；生物接着做下去。 |
| `money_limit` | `money_limit() -> dict \| None` | 每当这只生物生出的生物要请求模型时，以及组成它的系统提示时。 | `{"hard": 美元, "soft": 美元}`，包含用户提高的部分：这只生物和它生出的合计到 `hard` 时，那些生物的这一轮也结束。没有上限时返回 `None`。 |

`CallEnd` 与 `StopTurn` 来自 `kohakuterrarium.modules.plugin`。`CallEnd` 包含
`kind`（`"tool"` 或 `"subagent"`）、`name`、`args`、`ran`（调用被拒绝或无法启动时为
false）、`success` 与 `error`。被取消的调用不会通知。有外部新输入加入该轮时会忽略
`StopTurn`，让该输入得到回答。在子代理中，这个 hook 会结束该次运行，父代理会在结果中
读到原因。`StopTurn(reason, parts={"code": ..., ...})` 会一并发送组成原因的各部分：网页有该
`code` 的文字时，会以用户的语言显示，否则显示 `reason`。

---

## 子代理 hooks

| Hook | 签名 | 触发时机 | 返回语义 |
|---|---|---|---|
| `pre_subagent_run` | `async pre_subagent_run(task: str, **kwargs) -> str \| None` | 子代理被创建并启动前。 | `None` 保留任务；返回字符串则替换。可抛出 `PluginBlockError`。`kwargs` 包含 `name`、`job_id`、`is_background`。 |
| `post_subagent_run` | `async post_subagent_run(result: Any, **kwargs) -> Any \| None` | 子代理完成后（其结果即将送到父生物），或被取消后：用户取消时 `result.cancelled` 为真，Agent 停止时 `result.interrupted` 为真。 | `None` 保留结果；返回值则取代，但已取消的结果不会被取代。`kwargs` 包含 `name`、`job_id`。 |

---

### 子代理的授权策略

父代理的插件不会自动成为子代理的插件。插件设 `inherit_fork_policy = True`（默认 `False`），就会为每个子代理提供一个工具调用前的授权检查。`fork_tool_policy() -> Callable[..., Any]` 返回某一次子代理运行所用的检查，默认返回 `self.pre_tool_execute`；有状态的策略应覆盖它，为该次运行配置私有状态。检查会收到 `args`、`tool_name`、`subagent`（子代理名称）与运行参数；返回 `None` 或未改动的参数表示放行，抛出 `PluginBlockError` 表示拒绝。

运行时会在每次子代理的工具调用时，于子代理自己的参数转换之后，依父代理当下启用且适用的插件检查。检查可以是同步或异步。改动参数、改写返回值与未预期的异常都会阻断该次调用：继承来的检查只负责授权，不负责转换。异步批准还在等待时，如果适用的父代理策略或其选项改变，该次调用会以要求重试的错误被阻断，不会依过时的批准运行。父代理的预算计算、上下文 hook 与生命周期 hook 不会继承。

负责检查的插件设 `guards_calls = True`，`sandbox` 与 `permgate` 都设了。它抛出 `PluginBlockError` 以外的异常时，调用会怎样由 `refuses_unchecked` 决定：

- `False`（默认，`permgate` 也是）：生物自己的调用会继续，而每一次这样的调用，用户都会读到它没有经过检查。子代理的调用会被拒绝。
- `True`（会阻止调用的 `sandbox`）：所有调用都以 `GuardFailedError` 拒绝。生物会读到是检查本身出错，再试也没有用；用户会看到生物的警告，直到它恢复正常或被关掉。KT 每隔几秒会再问一次出错的检查。

其他插件在 hook 里抛出异常时，用户会被告知，调用照常继续。

内置的 `sandbox` 与 `permgate` 采用这个机制。`permgate` 遵守父代理当下的策略，“这个会话都允许”对整个会话有效：父代理、子代理，以及同一张图里的其他生物。

`copied_to_subagents = False`（默认 `True`）让父代理 `default_plugins` 里的插件不在每个子代理中再建一份。`permgate` 设了它，因为只有父代理有可以提问的输出。

用 `group_add_node` 衍生的生物有自己的插件。`options_for_child(configured, working_dir, *, active) -> dict | None` 返回它运行此插件时必须使用的选项，在它启动前应用并存进它的会话；`configured` 是子生物设置里的项目，`active` 表示该设置是否启用此插件。默认的 `None` 不传递任何设置。`sandbox` 与 `permgate` 实现了它。

这是针对检查函数所理解的工具的授权约定，不是操作系统层级的沙盒，也不会自动限制任意的自定义工具代码。

---

## Callback hooks

所有 callback 都是 fire-and-forget，返回值会被忽略；例外写在表中。

| Hook | 签名 | 触发时机 |
|---|---|---|
| `on_agent_start` | `async on_agent_start() -> None` | `agent.start()` 完成。 |
| `on_agent_stop` | `async on_agent_stop() -> None` | `agent.stop()` 已经结束正在进行的回合（它的 `on_turn_end` 在此之前）和后台子代理。接着是 `on_unload`。 |
| `on_event` | `async on_event(event: TriggerEvent) -> None` | 任何事件被注入控制器。 |
| `on_turn_end` | `async on_turn_end(event: TriggerEvent, interrupted: bool) -> None` | `event` 开始的轮次已结束，在发送 `processing_end` 之前。用户提前中断时 `interrupted` 为 true。 |
| `on_interrupt` | `async on_interrupt() -> None` | 用户中断 Agent。 |
| `on_session_attach` | `async on_session_attach() -> None` | 事件循环运行时间接上会话存储（引擎可能在 `start()` 之后才接上）。 |
| `on_task_promoted` | `async on_task_promoted(job_id: str, tool_name: str) -> None` | 直接运行的任务转为后台。 |
| `on_compact_start` | `async on_compact_start(context_length: int) -> bool \| None` | 压缩之前；子代理自己的插件也会收到子代理的压缩。返回 `False` 会否决这一次压缩。 |
| `on_compact_end` | `async on_compact_end(summary: str, messages_removed: int) -> None` | 压缩完成之后。 |

---

## Prompt 贡献

`BasePlugin`（位于 `kohakuterrarium.modules.plugin.base`）也可以向 `prompt/aggregator.py` 组装的系统提示词贡献文字：

```python
from kohakuterrarium.modules.plugin.base import BasePlugin, PluginContext

class HouseRules(BasePlugin):
    name = "house_rules"
    priority = 50                      # 越小越靠前
    prompt_renderers = frozenset()     # 这些 renderer 出现或离开时，文字会变

    def get_prompt_content(self, context: PluginContext) -> str | dict[str, str] | None:
        return "Answer in short sentences."

    def presentation_contribution(self, context: PluginContext) -> str | None:
        return None
```

- `get_prompt_content(context) -> str | dict[str, str] | None`：返回要插入的文字块；返回 `None` 代表不提供内容。KT 在生物的每次请求前询问；与模型手上的不同时，新文字放在最新消息旁告诉它，系统提示词则从下一次重建起包含它。没有改变时请返回相同的文字，并且要快：这个 hook 不是 async。`dict` 是好几个有名称的部分，哪个改变就只告诉模型那一个；每个部分的开头请写自己的标题。
- `presentation_contribution(context) -> str | None`：返回此插件在 `## Presenting your answer` 中的部分，或 `None`。
- `priority`：插件贡献之间的排序键。

框架自己的区段请看 [内置功能参考：提示词区段](builtins.md#prompt-区段)。自定义插件一样通过生物 config 的 `plugins` 字段注册。

---

## 编写插件

最小的插件：

```python
from kohakuterrarium.modules.plugin import BasePlugin, PluginBlockError

class GuardPlugin(BasePlugin):
    async def pre_tool_execute(self, args, **kwargs):
        if kwargs.get("tool_name") == "bash" and "rm -rf" in args.get("command", ""):
            raise PluginBlockError("unsafe command")
        return None  # 保持 args 不变
```

在生物 config 中注册：

```yaml
plugins:
  - name: guard
    type: custom
    module: ./plugins/guard.py
    class: GuardPlugin
```

运行时可通过 `/plugin toggle guard`（见 [内置功能参考：User commands](builtins.md#用户命令)）或 HTTP 的插件切换端点启用／停用。

---

## 延伸阅读

- 概念：[插件](../concepts/modules/plugin.md)、[用法模式](../concepts/patterns.md)
- 指南：[插件](../guides/plugins.md)、[自定义模块](../guides/custom-modules.md)
- 参考：[Python API](python.md)、[配置文件](configuration.md)、[内置功能](builtins.md)
