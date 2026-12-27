---
title: 组合一个 Agent
summary: 生物的六个模块在运行时怎么靠同一种 TriggerEvent 信封互动。
tags:
  - concepts
  - foundations
  - runtime
---

# 组合一个 Agent

[什么是 Agent](what-is-an-agent.md) 介绍了六个模块。这一页讲它们实际怎么拼成一只跑起来的生物。

## 同一种信封：`TriggerEvent`

控制器外面来的一切，都以 `TriggerEvent` 的形式到达：

- 用户打字 → `TriggerEvent(type="user_input", content=...)`
- 定时器到点 → `TriggerEvent(type="timer", ...)`
- 工具跑完 → `TriggerEvent(type="tool_complete", job_id=..., content=...)`
- 子代理返回 → `TriggerEvent(type="tool_complete", ...)`
- 频道消息 → `TriggerEvent(type="channel_message", ...)`
- 上下文注入 → `TriggerEvent(type="context_update", ...)`
- 出错 → `TriggerEvent(type="error", stackable=False, ...)`

所有东西装进同一种信封。控制器不用给每种来源单写一条代码路径，它只问：“这一轮我手上有哪些事件？”架构上的简化就在这里。

## 事件队列

```
        +-----------+  +---------+  +-----------+  +----------+
        | input.get |  | trigger |  | tool done |  | sub done |
        +-----+-----+  +----+----+  +-----+-----+  +-----+----+
              \             \             /             /
               \             \           /             /
                +------------ event queue ------------+
                              |
                              v
                        +------------+
                        | Controller |
                        +------------+
```

每个唤醒来源都往同一个队列推事件。“同时”到达的多个事件可以是**可合并的**（stackable）：控制器把它们并成一轮里的一条用户消息，一波事件就不会变成一波 LLM 调用。

不可合并的事件（错误、优先信号）会打断批次，单独占一轮处理。

事件一产生就进队列，有轮次在跑时也一样。正在跑的轮次在每个轮次边界取走等着的事件：工具返回之后、下一次 LLM 调用之前。在那之前，客户端把它显示为“等待中”；它在对话里出现的位置，就是这一轮取走它的地方，绝不会插进还没写完的回复中间。

## 一轮是怎么走的

```
  +---- collect events from queue (batch stackable)
  |
  |   +- build turn context (job status + event content, multimodal-aware)
  |
  |   +- call LLM in streaming mode
  |
  |       during stream:
  |         - text chunks -> output
  |         - text formats: tool or sub-agent block closed -> asyncio.create_task
  |         - framework commands (info, jobs, wait) -> inline
  |
  |       at its end:
  |         - native calls (default) -> asyncio.create_task, all together
  |
  |   +- await direct-mode tools + sub-agents
  |
  |   +- feed their results back as new events
  |
  |   +- decide: loop or break
  +---- back to event queue
```

几个值得注意的不变条件：

1. **调用一能读到，工具就启动。** 默认的 native 调用在回答写完时一起启动。用文本格式时，每个调用的块一闭合就启动，LLM 同时接着写。同一个回答里的工具并行跑。细节见[流式解析器](../impl-notes/stream-parser.md)。
2. **同一时间只有一个 LLM 轮次。** 每只生物一把锁，保证控制器不会被重入。触发器随时能触发，但只是排队。
3. **direct、background、stateful** 是派发模式，不是三套系统。见[工具](../modules/tool.md)。

## 其他模块在哪

- **输入**往队列里推事件，此外没什么特别。
- **触发器**各自有一个后台任务，条件满足时往队列推事件。
- **工具和子代理**经执行器或子代理管理器运行。它们完成后又成为新事件，循环就闭合了。
- **输出**消费控制器的文字和工具活动流，送到一个或多个输出端（stdout、TTS、Discord，你配什么就是什么）。

## 概念文档在这一层讲什么、不讲什么

这一页是架构总览。每个模块深入的内容在它自己的文档里：

- [控制器](../modules/controller.md)：那个循环
- [输入](../modules/input.md)：第一个触发器
- [触发器](../modules/trigger.md)：外界唤醒 Agent
- [输出](../modules/output.md)：Agent 向外界交付内容
- [工具](../modules/tool.md)：Agent 的手
- [子代理](../modules/sub-agent.md)：有自己上下文的帮手

还有两个横跨多个模块的部分单独成篇，而不是挂在某一个模块下面：

- [频道](../modules/channel.md)：工具、触发器和生态瓶共用的通信底层。
- [Session 与 Environment](../modules/session-and-environment.md)：私有状态和共享状态怎么分。

## 延伸阅读

- [Agent 作为 Python 对象](../python-native/agent-as-python-object.md)：嵌进代码里用时，这张图怎么对应到普通的 Python。
- [流式解析器](../impl-notes/stream-parser.md)：一个回答里的工具什么时候启动。
- [提示词聚合](../impl-notes/prompt-aggregation.md)：驱动这个循环的系统提示词是怎么拼出来的。
