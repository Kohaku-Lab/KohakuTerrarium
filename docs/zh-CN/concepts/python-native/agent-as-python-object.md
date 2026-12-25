---
title: Agent 作为 Python 对象
summary: 为什么每个 Agent 都是一个 Python 对象，这带来什么能力，以及嵌进代码里用和跑 CLI 有什么不同。
tags:
  - concepts
  - python
  - embedding
---

# Agent 作为 Python 对象

## 它是什么

在 KohakuTerrarium 里，Agent 不是一个配置文件，配置文件只是描述它。对外的主要句柄是一只正在运行的 `Creature`：一个由 `Terrarium` 引擎托管的异步 Python 对象。子代理是同一套 Agent 运行时，嵌套在父生物里面。`Studio` 是引擎之上的管理门面，管目录、身份、活动对话、持久化、连接（attach）和编辑器流程。更底层的 `kohakuterrarium.core.agent.Agent` 仍然保留，用于需要精细控制事件和输出的场合。

所有东西都能调用、能 `await`、能组合。

## 为什么这很重要

大多数 Agent 系统分成两层：

1. 一层配置（YAML、JSON），描述“这个 Agent”。
2. 一个运行时（通常是服务器或 CLI），读配置、产生行为。

你想在上面做的行为，一般只能放到第三层：另一个进程、另一个容器、另一套插件系统。本来一个函数调用就能做的事，要绕这么多道。

KohakuTerrarium 把这几层压成一层：`import kohakuterrarium`，加载配置，创建 Agent，调用它，它的事件想怎么处理就怎么处理。Agent 是一个值，值可以放进别的值里。

## 主要接口长什么样

应用代码通常用引擎层的 `Creature`：它知道自己属于哪个团队，还带一个流式聊天接口。

```python
from kohakuterrarium import Terrarium

engine, creature = await Terrarium.with_creature(
    "@kt-biome/creatures/swe", io="headless"
)
try:
    async for chunk in creature.chat("What does this do?"):
        print(chunk, end="")
finally:
    await engine.shutdown()
```

只有需要直接注入事件、自定义输出处理函数或其他底层控制时，才下到 `Agent`：

```python
from kohakuterrarium.core.agent import Agent

agent = Agent.from_path("@kt-biome/creatures/swe")
agent.set_output_handler(lambda text: print(text, end=""), replace_default=True)

await agent.start()
await agent.inject_input("Explain what this codebase does.")
await agent.stop()
```

生态瓶配方是同样的形状：

```python
from kohakuterrarium import Terrarium

async with await Terrarium.from_recipe("@kt-biome/terrariums/swe_team") as engine:
    swe = engine["swe"]
    async for chunk in swe.chat("Fix the auth bug."):
        print(chunk, end="")
```

除了运行时托管，还需要目录、设置、对话、持久化这些策略时，把引擎包进 `Studio`：

```python
from kohakuterrarium import Studio

async with Studio() as studio:
    session = await studio.sessions.start_creature("@kt-biome/creatures/general")
    print(session.session_id)
```

<a id="于是你能做什么"></a>

## 所以你能做什么

真正的好处不是“Agent 是 Python”，而是“Agent 是 Python，模块也是 Python，所以你可以把 Agent 放进任何模块里”。几种具体做法：

### 插件里放 Agent（智能守门员）

写一个 `pre_tool_execute` 插件，里面跑一个嵌套的小 Agent，决定这次工具调用放不放行。外层生物的主对话保持干净；守门员在自己的上下文里推理。

### 插件里放 Agent（无缝记忆）

`pre_llm_call` 插件跑一个很小的检索 Agent，搜对话的事件日志（或外部向量库），挑出相关的旧内容，注入到给 LLM 的消息里。从外层生物看，它的记忆只是“变好用了”。

### 触发器里放 Agent（自适应监视器）

不写 `timer: 60s`，而是写一个自定义触发器，在 `wait_for_trigger()` 里每个 tick 跑一个小 Agent。它查看当前状态，决定要不要唤醒外层生物。这样的后台智能不按固定规则走。

### 工具里放 Agent（上下文隔离的专家）

一个工具，被调用时新起一个 Agent 去干活。LLM 调它和调别的工具一样，但它背后是一整套子系统。当这个子系统需要完全隔离（不同的模型、工具、提示词）时，这很有用。

### 输出模块里放 Agent（路由接待员）

一个输出模块，负责决定每段文字发到*哪里*。规则简单就写个 switch；路由要细腻，就接一个 Agent 进来，让它读流然后决定。

## 这些用法在哪里展开

[用法模式](../patterns.md)那一页用最小代码片段把上面每一种都写了出来。这篇概念文档只想说清一点：*它们没有一个是特殊机制*，都是“Agent 是一等 Python 值”的直接应用。

## 不要被它框住

做生物不一定要写 Python，大多数情况光靠配置就够。但当某份生物配置碰了壁，你发现自己想要“在 Agent 正走的某一步里，放一个会做判断的 Agent”时，Python 这层底座早就在那里，不需要再来一套插件系统。

## 延伸阅读

- [组合代数](composition-algebra.md)：在 Python 里搭流水线的顺手运算符。
- [用法模式](../patterns.md)：由此解锁的一些出人意料的用法。
- [从 Python 使用](../../guides/programmatic-usage.md)：这一页按任务组织的版本。
- [Python API](../../reference/python.md)：函数签名和 API 索引。
