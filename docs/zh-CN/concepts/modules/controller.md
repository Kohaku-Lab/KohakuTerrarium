---
title: 控制器 (Controller)
summary: 推理循环：流式接收 LLM 输出，解析工具调用，再把结果派发回去。
tags:
  - concepts
  - module
  - controller
---

# 控制器

## 它是什么

**控制器**（controller）是生物的推理循环。它从队列里取事件，让 LLM 回应，派发返回的工具和子代理调用，收集结果，再决定要不要继续循环。

它*不是*“大脑”。大脑是 LLM。控制器是让 LLM 能持续干活的那层薄代码。

<a id="为什么要有它"></a>

## 为什么需要它

LLM 是无状态的：喂消息进去，吐更多消息出来。Agent 是有状态的：有正在跑的工具、创建出来的子代理、不断到来的事件、越积越多的轮次。两者之间得有个东西接起来。

没有控制器，一只生物要么退化成一次 LLM 往返（聊天机器人），要么每设计一个 Agent 都得专门写一套胶水代码。正是控制器把“LLM + 循环 + 工具”变成可复用的底层，而不是胶水。

## 我们怎么定义它

控制器的约定，简化后是这样：

```
loop:
    events = collect from queue (batch stackable, break on non-stackable)
    context = build turn input from events
    stream = LLM.chat(messages + context)
    for chunk in stream:
        output text chunks
        dispatch parsed tool / sub-agent / framework-command blocks
    wait for direct-mode tools and sub-agents
    feed their results back as new events
    loop or break
```

有几个设计选择值得单独说：

- **一把事件锁。** 每只生物同一时间只跑一个 LLM 轮次。触发器随时可以触发，但只是入队，不打断。
- **可合并事件攒批处理。** 扎堆到来的同类事件（比如两个工具在同一个 tick 完成）并成一轮。
- **干活时收到的消息。** 一轮进行中到达的任何东西（用户消息、直接消息或频道消息、触发器、跑完的后台任务），都在运行中的工具返回后，按到达顺序并进这一轮。已完成的后台任务结果排最前面，单独成一条消息，和用户、别人写的内容分开。收到用户消息时，模型还会读到一条简短附注，说手上的任务仍然有效。模型一次读到用户的多条消息时（不管是在一轮中途还是一轮开头），这些消息会编号，并注明是分开发的、每条都算数。“立即发送”之后，模型会读到是哪个请求被打断了。聊天、历史和导出里只显示用户实际打的字。被 `await` 的 `agent.run(...)` 单独占一轮，只有同一个发送方后来的事件排在它后面。
- **不管模型写出什么，历史都保持有效。** 没带 id、或 id 用过了的调用会换一个新 id，不能用的名字会被清理；参数不是 JSON 对象的调用不会丢掉参数硬跑，而是回一个错误。空回答不会再发给模型。停止之前回答里已经说出的内容留在对话里。旧版本存下的对话里有这类调用的，发送时用同样的办法修成有效的；文件本身不改。
- **工具同时跑。** 默认的 native 调用在回答写完时一起启动。用文本格式时，每个调用的块一闭合就启动，LLM 同时接着写。见[流式解析器](../impl-notes/stream-parser.md)。
- **可插拔的接缝。** 工具调用在执行器看到之前可以改写，assistant 文字在 LLM 说完之后可以改写，控制器命令的命名空间本身也能扩展。

## 我们怎么实现它

工作分成两部分。`Loop`（`core/loop/host.py`）持有队列、轮次和调用，并说出下一步做什么。`Controller`（`core/controller/controller.py`）负责一次请求：发出聊天记录、解析 LLM 的输出流、写成回答的消息；它认识生物的 `Registry`（工具）、`SubAgentManager`、`Executor` 和 `OutputRouter`。

控制器还有一个命令注册表。内置命令（`info`、`jobs`、`read_job`、`wait`）始终在；包和插件可以添加更多，带流程型技能的生物会自动接上一个 `skill` 控制器命令。

关键的不变条件：

- 一轮从“收集”走到结束之后，下一轮才开始。
- 不可合并的事件（错误、优先信号）会打断当前批次，单独占一轮。
- 控制器从不直接调用工具，而是交给 `Executor`，由它建 `asyncio.Task`。
- 供应商原生工具会声明给 LLM，但执行器不执行它们。
- 如果 `post_llm_call` 插件改写了最终的 assistant 消息，界面上看到的文字跟着更新，并发一个审计性质的活动事件。

<a id="于是你能做什么"></a>

## 所以你能做什么

- **对话中途换 LLM。** 用户命令 `/model` 或 `switch_model` API 原地换掉 LLM 供应商。控制器不在乎对面是哪家供应商。
- **动态系统提示词。** `update_system_prompt(...)` 追加或替换提示词，从下一次请求起生效。对话进行中时，模型在最新一条消息旁边读到追加的文字，提示词本身要到下次压缩之后才包含它，供应商的提示词缓存因此仍然有效。替换则立刻重建提示词：旧文字没了，缓存也没了（见[提示词聚合](../impl-notes/prompt-aggregation.md)）。
- **重新生成某一轮。** `regenerate_last_response()` 让控制器按当前状态重跑最后一次 LLM 调用。这一轮里那条回答之前的内容都保留，对话里和日志的新分支上都在：更早的回答和它们的工具、中途并进来的消息、后台任务送来的结果。
- **从任何地方注入事件。** 一切都走事件队列，所以插件、工具或外部 Python 代码都能调 `agent.inject_event(...)`，控制器按顺序处理。

## 不要被它框住

没有控制器的生物讲不通：没有循环就没有 Agent。但循环的*形状*可以商量。插件 hook（`pre_llm_call`、`post_llm_call`、`pre_tool_execute`……）让你从外面改写循环的每一步，不用碰控制器类。见[插件](plugin.md)。

## 延伸阅读

- [组合一个 Agent](../foundations/composing-an-agent.md)：控制器在整体里的位置。
- [流式解析器](../impl-notes/stream-parser.md)：一个回答里的工具什么时候启动。
- [提示词聚合](../impl-notes/prompt-aggregation.md)：控制器驱动的是一份什么样的提示词。
- [Python API](../../reference/python.md) 里的 Agent 和 Controller：函数签名。
