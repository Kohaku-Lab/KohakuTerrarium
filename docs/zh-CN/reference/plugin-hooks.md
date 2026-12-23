---
title: 插件 Hook 参考
summary: 插件可注册的所有生命周期 Hook、触发时机，以及收到的 payload。
tags:
  - reference
  - plugin
  - Hooks
---

# 插件 Hook 参考

本文整理了所有暴露给插件的生命周期、LLM、工具、子代理和回调 Hook。这些 Hook 由 `kohakuterrarium.modules.plugin` 中的 `Plugin` protocol 定义；`BasePlugin` 提供默认的空操作实现。实际接入点位于 `bootstrap/plugins.py`。

如需先了解心智模型，请参见 [插件概念](../concepts/modules/plugin.md)。如需任务导向的说明，请参见 [插件指南](../guides/plugins.md) 和 [自定义模块指南](../guides/custom-modules.md)。

## 返回值说明

- **转换型 Hook**（`pre_*`、`post_*`）：返回 `None` 表示保持原值不变；返回新值则会替换传给下一个插件或框架的值。
- **回调 Hook**（`on_*`）：返回值会被忽略；采用 fire-and-forget 模式。

## 阻断

任何 `pre_*` Hook 都可以抛出 `PluginBlockError` 来中断该操作。框架会将错误向外暴露，请求不会继续执行，且对应的 `post_*` Hook **不会** 触发。回调 Hook 不能阻断流程。

---

## 生命周期 Hook

| Hook | 签名 | 触发时机 | 返回值 |
|---|---|---|---|
| `on_load` | `async on_load(ctx: PluginContext) -> None` | 插件加载到 Agent 时。 | 忽略 |
| `on_unload` | `async on_unload() -> None` | 插件卸载时，或 Agent 停止时。 | 忽略 |
| `on_disable` | `def on_disable() -> None` | 运行时 `PluginManager.disable()` 生效后（状态确实改变、清单已刷新）；此时不会调用 `on_unload`。每次实际生效的停用只调用一次：未改变状态的停用与卸载时都不会调用。同步执行（`async def` 的 Hook不会被执行，只记录警告）且必须尽快返回。它只是生命周期通知，不是拆除屏障：管理器不会等待在此启动的清理，已在进行中的 Hook 调用也可能仍在执行。重新启用会再次调用 `on_load`，此时清理可能尚未完成，因此持有资源的插件需自行安排清理与之后 `on_load` 的先后顺序，并在 `on_unload` 中等待清理完成。抛出的异常只记录日志，不会撤销停用。 | 忽略 |

`PluginContext` 允许插件访问 Agent、其配置、记忆（`context.scratchpad`）和 logger。详细结构请参见 `kohakuterrarium.modules.plugin.base`。

`add_slip(text, key=None, in_summary=False, meta=None)` 让模型在下一次请求时读到一段文本，用户看到的对话里不会出现；返回的 id 可以交给 `withdraw_slip(id)`，在放进对话之前收回。它不会开始新的回合。同一个 `key` 还在等待的纸条会被替换，离开分支时那个分支的纸条会丢掉。纸条随会话记录，下次压缩时离开上下文；`in_summary=True` 让摘要可以使用它。文本本身要说明它从哪里来。

在 Hook 中读取 `context.model_identity` 可获取宿主 Controller 当前选择的只读 `ModelIdentity`，包括仅切换变体的情况。它包含 `provider`（配置标识）、`provider_name`（配置的名称）、`preset`（预设名）、`model`（请求模型名）和 `selected_variations`（规范化的变体选择）。未知值为 `None`；空映射表示已知预设未选择变体。切换后请重新读取，之前取得的对象不会改变。此属性不代表独立子代理或压缩请求所用的模型。

没有预设配置的客户端可能只提供模型名。对于外部 Creature，即使外部运行器尚未确认切换，此属性也反映 KT 当前的选择。若运行器拒绝切换，再次读取时会得到恢复后的选择。

---

## 插件可以向生物要什么

`PluginContext` 也提供自带模型或文件的插件所需的东西。类型由 `kohakuterrarium.modules.plugin` 导出。

| 成员 | 给什么 |
|---|---|
| `await conversation()` | `list[ConversationRecord]`：生物当前分支上发生的事，由旧到新。session 没有保存时为空。 |
| `creature` | `CreatureInfo`：`name`（创建时的名字，改名不会变）、`config_ref`（创建时用的引用，没有就是配置的名字）、`project_key`、`working_dir`。 |
| `data_dir()` | 插件放文件的文件夹，比 session 活得久：`<账号数据>/plugins/<插件名>`，不存在就创建。没有账号时在配置目录里。UI owner 用 `context.data_dir` 拿到同一个文件夹。 |
| `background_model(selector="")` | `BackgroundModel`：`llm`、`name`、`is_own`、`parallel`；生物没有可用的模型时为 `None`。由调用者关闭 `llm`。 |
| `record_usage(role, usage)` | 把一次请求的 `prompt_tokens`、`completion_tokens`、`cached_tokens`、`total_tokens` 以 `role` 的名义算进 session 总量，不算作生物的上下文。 |

`ConversationRecord` 的字段：

| 字段 | 意思 |
|---|---|
| `event_id`、`time`、`turn` | 在 session 中的位置。 |
| `kind` | `message`、`tool`、`slip`、`memory` 或 `compaction`。 |
| `sender` | `user`、`creature` 或另一只生物的名字。不是谁写的（例如计时器）则为空。 |
| `text` | 消息、工具的主要参数，或记忆条目的新内容。绝不含工具输出。 |
| `name` | 工具、记忆条目，或 slip 的 key。 |
| `source` | slip 是谁加的：插件或 KT 某部分的名字。记忆条目则是它的位置：`session`、`team`（整个 graph 共用的笔记）或 `kept`（以后的会话也有的笔记）；各处可以各有一条同名的。Creature 的记录里只有它自己或它的用户改过的团队笔记。用户的消息则是从哪里来：`chat`、`cli`、`mcp`、`programmatic`，或其他前端给的名字。没有记录的 session 为 `unknown`。 |
| `ok` | 调用失败或被停止时为 `False`。 |
| `visible` | 生物的上下文里是否还有它：没有被压缩掉，也没有被清除。 |

其他生物的消息就是这只生物读到的原文。KT 3.0 之前记录的 session 只有缩短过的内容。

同一个项目的所有子文件夹与 Git worktree 的 `project_key` 都相同，可以当文件夹名。

把用户在选项里选的 `provider/model` 交给 `background_model()`，它就用那一个，不能用时会抛出错误。没有给的时候只用生物自己的供应商，所以内容不会送给还没看过它的人。顺序是：你标了 `background: true` 的模型（[配置](configuration.md)）、KT 所知该供应商与厂商的小模型、生物自己的模型并用最少的推理（`is_own`）。`parallel` 为 `False` 表示服务器不该同时收到另一个请求，请等回合结束。

`examples/plugins/turn_journal.py` 用到全部五项。

---

## LLM Hook

| Hook | 签名 | 触发时机 | 返回值 |
|---|---|---|---|
| `pre_llm_call` | `async pre_llm_call(messages: list[dict], **kwargs) -> list[dict] \| None` | 每次 LLM 请求前触发（controller、sub-agent、compact 都会经过这里）。 | `None` 保留原消息；返回新的 list 则替换。可抛出 `PluginBlockError`。 |
| `post_llm_call` | `async post_llm_call(response: ChatResponse) -> ChatResponse \| None` | LLM 响应组装完成后。 | `None` 保留原响应；返回新的 `ChatResponse` 则替换。 |

---

## 工具可见性贡献

插件可以在不修改 registry 的前提下，按请求裁剪暴露给模型的原生工具目录。多个插件的限制按类别取交集。

| Hook | 签名 | 触发时机 | 返回值 |
|---|---|---|---|
| `get_tool_visibility` | `def get_tool_visibility(context: PluginContext) -> ToolVisibility \| None` | 每次构建原生请求的工具 schema 与 provider-native 工具前。 | `None` 不限制；返回 `ToolVisibility(allowed_tools=..., allowed_subagents=...)` 只保留指定名称，空 `frozenset` 隐藏整个类别。 |

---

## 工具 Hook

| Hook | 签名 | 触发时机 | 返回值 |
|---|---|---|---|
| `pre_tool_execute` | `async pre_tool_execute(name: str, args: dict) -> dict \| None` | 工具送入 executor 前。 | `None` 保留 `args`；返回新的 dict 则替换。可抛出 `PluginBlockError`。 |
| `post_tool_execute` | `async post_tool_execute(name: str, result: ToolResult) -> ToolResult \| None` | 工具完成后触发（包含错误结果）。 | `None` 保留结果；返回新的 `ToolResult` 则替换。 |
| `on_call_end` | `async on_call_end(call: CallEnd) -> StopTurn \| None` | 工具或子代理调用结束后触发（包含被拒绝的调用），在下一次请求模型之前。 | `None` 不改变任何东西；`StopTurn(reason)` 结束该轮：不再请求模型，用户会看到 `Stopped: <reason>`，agent 等待下一个输入。 |

`CallEnd` 与 `StopTurn` 来自 `kohakuterrarium.modules.plugin`。`CallEnd` 包含
`kind`（`"tool"` 或 `"subagent"`）、`name`、`args`、`ran`（调用被拒绝或无法启动时为
false）、`success` 与 `error`。被取消的调用不会通知。有外部新输入加入该轮时会忽略
`StopTurn`，让该输入得到回答。在子代理中，这个 hook 会结束该次执行，父代理会在结果中
读到原因。`StopTurn(reason, parts={"code": ..., ...})` 会一并送出组成原因的各部分：网页有该
`code` 的文本时，会以用户的语言显示，否则显示 `reason`。

---

## 子代理 Hook

| Hook | 签名 | 触发时机 | 返回值 |
|---|---|---|---|
| `pre_subagent_run` | `async pre_subagent_run(name: str, ctx: SubAgentContext) -> dict \| None` | 子代理创建并启动前。 | `None` 保留启动上下文；返回 dict 会 merge 为覆盖值。可抛出 `PluginBlockError`。 |
| `post_subagent_run` | `async post_subagent_run(name: str, output: str) -> str \| None` | 子代理完成后触发（其输出即将以 `subagent_output` 事件送回）。 | `None` 保留输出；返回新字符串则替换。 |

---

### 子代理的授权策略

父代理的插件不会自动成为子代理的插件。插件设 `inherit_fork_policy = True`（默认 `False`），就会为每个子代理提供一个工具调用前的授权检查。`fork_tool_policy() -> Callable[..., Any]` 返回某一次子代理运行所用的检查，默认返回 `self.pre_tool_execute`；有状态的策略应覆盖它，为该次运行分配私有状态。检查会收到 `args`、`tool_name`、`subagent`（子代理名称）与执行参数；返回 `None` 或未改动的参数表示放行，抛出 `PluginBlockError` 表示拒绝，改动参数会使调用被阻止。

`copied_to_subagents = False`（默认 `True`）让父代理 `default_plugins` 里的插件不在每个子代理中再建一份。`permgate` 设了它，因为只有父代理有可以提问的输出。

用 `group_add_node` 派生的 creature 有自己的插件。`options_for_child(configured, working_dir, *, active) -> dict | None` 返回它运行此插件时必须使用的选项，在它启动前套用并存进它的 session；`configured` 是子 creature 配置里的设置，`active` 表示该配置是否启用此插件。默认的 `None` 不传递任何设置。`sandbox` 与 `permgate` 实现了它。

---

## 回调 Hook

所有回调都采用 fire-and-forget 模式。返回值会被忽略。它们由插件调度器并行执行；慢速回调不会阻塞 agent。

| Hook | 签名 | 触发时机 |
|---|---|---|
| `on_tool_start` | `async on_tool_start(name: str, args: dict) -> None` | 工具即将开始执行。 |
| `on_tool_end` | `async on_tool_end(name: str, result: ToolResult) -> None` | 工具执行完成。 |
| `on_llm_start` | `async on_llm_start(messages: list[dict]) -> None` | LLM 请求送出时。 |
| `on_llm_end` | `async on_llm_end(response: ChatResponse) -> None` | LLM 响应返回时。 |
| `on_processing_start` | `async on_processing_start() -> None` | Agent 进入处理回合。 |
| `on_processing_end` | `async on_processing_end() -> None` | Agent 离开处理回合。 |
| `on_startup` | `async on_startup() -> None` | Agent `start()` 完成后。 |
| `on_shutdown` | `async on_shutdown() -> None` | Agent `stop()` 执行过程中。 |
| `on_compact_start` | `async on_compact_start(reason: str) -> None` | 开始 compact 时。 |
| `on_compact_complete` | `async on_compact_complete(summary: str) -> None` | compact 完成后。 |
| `on_event` | `async on_event(event: TriggerEvent) -> None` | 任意事件注入 controller 时。 |

---

## Prompt 贡献

`BasePlugin`（位于 `kohakuterrarium.modules.plugin.base`）也可以向 `prompt/aggregator.py` 组装的 system prompt 贡献文本：

```python
priority: int       # 越小越早
name: str
prompt_renderers: frozenset[str]   # 其附加/移除会改变文本的 renderer id
def get_prompt_content(self, context: PluginContext) -> str | None
def presentation_contribution(self, context: PluginContext) -> str | None
```

- `get_prompt_content(context) -> str | None`：返回要插入的文本块；返回 `None` 表示不提供内容。
- `presentation_contribution(context) -> str | None`：返回此插件在 `## Presenting your answer` 中的部分，或 `None`。
- `priority`：插件贡献之间的排序键。

框架自己的区段请参见 [内置模块参考](builtins.md#prompt-区段)。自定义插件同样通过 creature config 的 `plugins` 字段注册。

---

## 编写插件

最小生命周期插件示例：

```python
from kohakuterrarium.modules.plugin import BasePlugin, PluginBlockError

class GuardPlugin(BasePlugin):
    async def pre_tool_execute(self, args, **kwargs):
        if kwargs.get("tool_name") == "bash" and "rm -rf" in args.get("command", ""):
            raise PluginBlockError("unsafe command")
        return None  # 保持 args 不变
```

在 creature config 中注册：

```yaml
plugins:
  - name: guard
    type: custom
    module: ./plugins/guard.py
    class: GuardPlugin
```

运行时可通过 `/plugin toggle guard`（参见 [内置模块参考](builtins.md#用户命令)）或 HTTP 的插件切换端点启用或停用。

---

## 延伸阅读

- 概念：[插件概念](../concepts/modules/plugin.md)、[模式概念](../concepts/patterns.md)
- 指南：[插件指南](../guides/plugins.md)、[自定义模块指南](../guides/custom-modules.md)
- 参考：[Python API 参考](python.md)、[配置参考](configuration.md)、[内置模块参考](builtins.md)
