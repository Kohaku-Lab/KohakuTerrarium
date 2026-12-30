---
title: 插件
summary: 不用 fork 模块，就能改模块之间连接处的行为。只有一个 BasePlugin 类：生命周期 hook 加可选的提示词内容。
tags:
  - concepts
  - module
  - plugin
---

# 插件

## 它是什么

**插件**改的是*模块之间的连接处*，不是模块本身。模块是积木，插件是跑在接缝上的代码。

一个插件就是一个 `BasePlugin` 子类，做下面两件事里的一件或两件：

- **挂运行时事件**：LLM 调用前后、工具派发和执行前后、创建子代理前后，以及压缩、中断这类生命周期节点。
- **贡献提示词文字**：控制器构建系统提示词时，聚合器把这段文字放进去。

插件是*不 fork 任何模块*就能加行为的主要办法。

<a id="为什么要有它"></a>

## 为什么需要它

大多数实用的 Agent 行为，既不是新工具，也不是新 LLM，而是夹在它们之间执行的一条规则。比如：

- “每次调 bash 之前，按安全策略查一遍。”
- “每次 LLM 调用之后，数一下 Token 用来计费。”
- “每次 LLM 调用之前，找出相关的历史事件，注入到消息里。”
- “系统提示词前面总是加一段项目专属的说明。”

这些都能靠继承某个模块来做，但那样侵入性强又脆弱：你 fork 了，上游一改，你就得 rebase。插件让你在接缝上挂钩子，不动积木。

## 我们怎么定义它

### 提示词内容

一个 `BasePlugin` 子类，带有：

- `name` 和 `priority`（数值越小，在插件内容里排得越前），
- `get_prompt_content(context) → str | None`，返回一段提示词文字（返回 `None` 表示什么都不加），
- 可选的 `presentation_contribution(context)`，给 `## Presenting your answer` 那一节加内容。

聚合器（`prompt/aggregator.py`）按优先级向插件管理器要这些内容，放进系统提示词。工具清单、工具指引、技能和组这几块是框架自己的段落，不是插件。

### 生命周期 hook

一个 `BasePlugin` 子类，实现下面任意几个 hook：

- `on_load(context)`、`on_unload()`、`on_disable()`（运行中被停用之后调用；在这里释放插件占的资源）
- `should_apply(context) -> bool`，或声明式的 `applies_to = {agent_names, model_patterns}`
- `contribute_commands()`：自定义的 `##command##` 处理器
- `contribute_termination_check()`：可插拔的停止条件
- `pre_llm_call(messages, **kwargs) → list[dict] | None`
- `post_llm_call(messages, response, usage, **kwargs) → str | None`
- `pre_tool_dispatch(call, context) → ToolCallEvent | None`
- `pre_tool_execute(args, **kwargs) → dict | None`
- `post_tool_execute(result, **kwargs) → ToolResult | None`
- `pre_subagent_run(task, **kwargs) → str | None`
- `post_subagent_run(result, **kwargs) → Any | None`
- 只发通知、不等结果的回调，比如 `on_agent_start`、`on_agent_stop`、`on_event`、`on_interrupt`、`on_task_promoted`、`on_compact_start`、`on_compact_end`。

`pre_*` hook 可以抛 `PluginBlockError("message")` 中止操作；这句话成为该调用的结果，轮次继续。`post_llm_call` 的改写比较特殊：插件改了最终的 assistant 文字时，运行时发出一个 `assistant_message_edited` 活动标记，界面可以据此提示这段文字在生成之后被改过。

## 我们怎么实现它

`PluginManager` 在每次调 hook 之前，按启用/停用状态和 `should_apply(context)` 过滤插件。`bootstrap/plugins.py` 在 Agent 启动时加载配置里声明的插件；扩展包里声明的插件通过 `kohaku.yaml` 被发现。

hook 之外还有两个扩展点：

- **控制器命令。** 插件和扩展包可以在控制器的命名空间里注册自定义的 `##name##` 命令。
- **终止投票者。** 插件可以提供一个接收 `TerminationContext` 的检查函数；任何一个检查函数都能让运行停下。

<a id="于是你能做什么"></a>

## 所以你能做什么

- **安全守卫。** 用 `pre_tool_execute` 插件拒绝危险命令。
- **Token 记账。** 在 `post_llm_call` 里数 Token，写到外部存储。
- **无缝记忆。** `pre_llm_call` 对历史事件做 embedding 检索，把相关内容加在末尾，相当于不经工具调用对对话历史做 RAG。
- **智能守门员。** `pre_tool_execute` 插件里跑一个小的*嵌套 Agent*，判断这个动作能不能做。插件是 Python，Agent 也是 Python，所以这么做完全可以。见[用法模式](../patterns.md)。
- **提示词组合。** 插件的 `get_prompt_content` 注入根据生物的记忆或对话元数据动态生成的指示。指示变了，模型会在最新一条消息旁边读到新的。

## 不要被它框住

插件是可选的。没有插件的生物照样正常工作。但当你觉得“我需要一种贯穿整个循环的新行为”时，答案几乎总是插件，而不是新模块。

## 延伸阅读

- [控制器](controller.md)：hook 在哪里触发。
- [提示词聚合](../impl-notes/prompt-aggregation.md)：插件内容怎么插进去。
- [用法模式](../patterns.md)里的智能守门员和无缝记忆：插件里放 Agent。
- [插件 hook](../../reference/plugin-hooks.md)：每个 hook 的签名。
