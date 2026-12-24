---
title: 插件 (Plugin)
summary: 在不 fork 模块的前提下修改模块之间的连接方式。只有一个 BasePlugin 类：lifecycle hook 加可选的 prompt 贡献。
tags:
  - concepts
  - module
  - plugin
---

# Plugin

## 它是什么

**plugin** 改的是 *模块之间的连接*，不是模块本身。模块是积木；plugin 则是跑在接缝上的东西。

plugin 是一个 `BasePlugin` subclass，可以做其中一件或两件事：

- **挂进运行时事件**，例如 LLM 调用前后、工具调用前后、子代理产生前后。
- **贡献 prompt 文字**：控制器建构 system prompt 时，聚合器把它放进去。

plugin 是在 *不 fork 任何模块* 的前提下加行为的主要方式。

## 为什么它存在

大多数实用的 Agent 行为，既不是新工具，也不是新 LLM，而是一条跑在它们之间的规则。例如：

- 「每次 bash 调用前，都先用安全政策检查一次。」
- 「每次 LLM 调用后，都统计 token 方便计费。」
- 「每次 LLM 调用前，都把相关的历史事件捞出来注入消息里。」
- 「永远在 system prompt 前面加上一段专案专属指示。」

这些事情都可以靠 subclass 某个模块来做，但那样既侵入又脆弱：你 fork 了、上游改了、你就得 rebase。plugin 让你可以碰接缝，不必动积木。

## 我们怎么定义它

### Prompt 贡献

一个 `BasePlugin` subclass，具备：

- `name` 与 `priority`（数值越低，在插件贡献中越靠前）
- `get_prompt_content(context) → str | None`，返回一段 prompt 文字（若返回 `None`，代表不提供任何内容）
- 可选的 `presentation_contribution(context)`，贡献 `## Presenting your answer` 区段

聚合器（`prompt/aggregator.py`）向 plugin manager 按 priority 取得这些贡献，放进 system prompt。工具清单、工具指引、skills 与 group 区块是框架区段，不是 plugin。

### Lifecycle hook

一个 `BasePlugin` subclass，可以实现以下任意 hook：

- `on_load(context)`、`on_unload()`、`on_disable()`（运行期间被停用后调用；释放插件持有的资源）
- `should_apply(context) → bool`，或声明式的 `applies_to = {agent_names, model_patterns}`
- `contribute_commands()`：自定义的 `##command##` 处理函数
- `contribute_termination_check()`：可插拔的停止条件
- `pre_llm_call(messages, **kwargs) → list[dict] | None`
- `post_llm_call(messages, response, usage, **kwargs) → str | None`
- `pre_tool_dispatch(call, context) → ToolCallEvent | None`
- `pre_tool_execute(args, **kwargs) → dict | None`
- `post_tool_execute(result, **kwargs) → ToolResult | None`
- `pre_subagent_run(task, **kwargs) → str | None`
- `post_subagent_run(result, **kwargs) → Any | None`
- 只通知、不等结果的 callback，例如 `on_agent_start`、`on_agent_stop`、`on_event`、`on_interrupt`、`on_task_promoted`、`on_compact_start`、`on_compact_end`。

`pre_*` hook 可以抛出 `PluginBlockError("message")` 来中止操作，那段消息会成为该调用的结果，该轮会继续。`post_llm_call` 的改写比较特别：插件改了最终的助手文字时，运行时会发出 `assistant_message_edited` activity 标记，让界面能显示这段文字在生成之后被修改过。

## 我们怎么实现它

`PluginManager` 在每次调用 hook 之前，依启用状态与 `should_apply(context)` 筛选插件。`bootstrap/plugins.py` 会在 agent 启动时加载 config 声明的插件；包声明的插件可通过 `kohaku.yaml` 被发现。

hook 之外还有两个扩展点：

- **控制器命令。** 插件与包可以在控制器的命名空间注册自定义的 `##name##` 命令。
- **终止投票者。** 插件可以提供一个接收 `TerminationContext` 的检查函数；任何一个检查函数都能停止运行。

## 因此你可以做什么

- **安全护栏**。 用 `pre_tool_execute` plugin 拒绝危险指令。
- **Token 记帐**。 用 `post_llm_call` 统计 token 并写进外部储存。
- **无缝记忆**。 用 `pre_llm_call` 对历史事件做 embedding lookup，把相关上下文加在最后；本质上就是不透过工具调用，直接对 session history 做 RAG。
- **智慧护栏**。 用 `pre_tool_execute` plugin 跑一个小型的 *nested Agent*，判断某个动作能不能做。plugin 是 Python，Agent 也是 Python，所以这是合法的。参见 [patterns](../patterns.md)。
- **Prompt 组合**。 用 plugin 的 `get_prompt_content` 注入由生物的记忆或 session metadata 动态推导出的指示。指示改变时，模型会在最新消息旁读到新的。

## 不要被边界绑住

plugin 是可选的。没有 plugin 的生物也能正常运作。但当你开始觉得「我需要一种遍布整个回圈的新行为」，答案几乎总是 plugin，而不是新模块。

## 延伸阅读

- [Controller](controller.md)：hooks 在哪里触发。
- [Prompt aggregation](../impl-notes/prompt-aggregation.md)：plugin 贡献怎么插进去。
- [Patterns（smart guard、seamless memory）](../patterns.md)：plugin 里包 Agent。
- [reference/plugin-hooks.md 参考](../../reference/plugin-hooks.md)：每个 hook 的签章。
