---
title: 组合代数
summary: 四个运算符加一组组合子，把 Agent 和异步可调用对象当成可以拼接的单元。
tags:
  - concepts
  - python
  - composition
---

# 组合代数

## 它是什么

Agent 一旦成了 Python 值，你就会想把它们串起来。**组合代数**（compose algebra）是一小组运算符和组合子，把 Agent（以及任何异步可调用对象）当成可以拼接的单元：

- `a >> b`：顺序（`a` 的输出作为 `b` 的输入）
- `a & b`：并行（两个一起跑，返回元组 `(result_a, result_b)`）
- `a | b`：回退（`a` 抛异常就试 `b`）
- `a * N`：重试（总共最多试 `N` 次）
- `pipeline.iterate(start)`：把流水线跑了一遍又一遍，每次的输出是下一次的输入；它是一个 `async for` 循环，由你自己决定什么时候退出

其他功能用名字，不用符号：`.each()` 处理列表里的每一项，`.until()` 做有终点的多轮循环，`first()` 取最先给出的合格答案，`.within()` 限时，`.returns()` 要求答案是固定格式，`.trace()` / `.stream()` 看每一步做了什么。

所有这些都返回 `BaseRunnable`，可以接着往下组合。

<a id="为什么要有它"></a>

## 为什么需要它

生物内部的控制器本来就是一个循环。但有时你要的循环在生物*外面*：写手 ↔ 评审来回改到通过、并行集成挑最好的答案、跨供应商的重试加回退。直接用 `asyncio.gather` 和 `try/except` 能做，只是调用处会很乱。

这些运算符只是 asyncio 上面一层顺手的语法糖，没有引入新的执行模型。它们只是让“组合两个 Agent”读起来像“两个数相加”。

## 我们怎么定义它

协议是 `BaseRunnable.run(input) -> Any`（异步）。实现了它的东西都能组合。

运算符：

- `__rshift__` 把两边包进 `Sequence`（嵌套的 sequence 自动展平；右边是 dict 则变成 `Router`）。
- `__and__` 包进 `Product`；`run(x)` 对所有分支做 `asyncio.gather`，把 `x` 当作各分支共同的输入；任何一个先失败就取消其他分支。
- `__or__` 包进 `Fallback`；出异常就落到下一个。
- `__mul__` 包进 `Retry`；最多运行 N 次，直到不抛异常。

Agent 这一步的轮次失败时会抛异常：供应商出错（供应商自己重试过之后）、轮次被插件结束，或者生物处于暂停状态。说到一半的答案不会传下去。取消流水线，进行中的模型调用也会停。有人手动停掉一只生物，整条流水线就停：这不算需要 `|` 或 `*` 来应对的失败。

一步交给下一只生物的是文本，从来不是命令：多个答案变成几个段落，数据变成 JSON，开头的 `/` 没有任何含义。

另外还有组合子：

- `Pure(fn)`：包住一个同步或异步可调用对象；它收到输入。
- `Router(routes)`：输入是 `(key, payload)` 时，用 `payload` 运行名为 `key` 的分支；其他输入则整个既当 key 又当 payload。
- `.map(fn)`：变换输出。
- `.contramap(fn)`：变换输入。
- `.fails_when(pred)`：条件成立就抛异常；配合 `|` 很好用。

Agent 工厂：

- `agent(config)`：持久的 Agent 包成 runnable。对话上下文跨调用累积。
- `factory(config)`：每次调用一个新 Agent；每次都现创建一个，不留状态。
- `step(creature)`：已经住在生态瓶里的生物。它保留自己的对话和记录，流水线只决定轮到谁。

流水线不会被翻译成频道。频道是广播，每个收听者自己决定怎么处理，所以它表达不了“两个都等到”或者“这个失败就问另一个”。

## 我们怎么实现它

`compose/core.py` 放基础协议和组合子类。`compose/agent.py` 把 Agent 包成 runnable，`compose/form.py` 把答案读成指定类型，`compose/record.py` 记录一次运行。

Agent 工厂包装器处理生命周期的样板代码：进入和退出时启动、停止底下的生物，每次调用驱动一轮 `Creature.run`。

## 一个真实例子

```python
import asyncio
from kohakuterrarium.compose import agent, factory
from kohakuterrarium.core.config.types import AgentConfig

def make_agent(name, prompt):
    return AgentConfig(name=name, system_prompt=prompt)

async def main():
    async with await agent(make_agent("writer", "You are a writer.")) as writer, \
               await agent(make_agent("reviewer", "You are a strict reviewer. Say APPROVED if good.")) as reviewer:

        pipeline = writer >> (lambda text: f"Review this:\n{text}") >> reviewer

        async for feedback in pipeline.iterate("Write a haiku about coding"):
            print(f"Reviewer: {feedback[:100]}")
            if "APPROVED" in feedback:
                break

    fast = factory(make_agent("fast", "Answer concisely."))
    deep = factory(make_agent("deep", "Answer thoroughly."))
    safe = (fast & deep) >> (lambda results: max(results, key=len))
    safe_with_retry = (safe * 2) | fast
    print(await safe_with_retry("What is recursion?"))

asyncio.run(main())
```

两个 Agent、持久对话、反馈循环、带回退和重试的并行集成，全是普通 Python。

<a id="于是你能做什么"></a>

## 所以你能做什么

- **评审循环。** `(writer >> reviewer).until(approved, limit=5)`，不用写新的编排代码。
- **集成。** `(fast & deep) >> pick_best` 并行跑两个 Agent，再把结果合起来。
- **回退链。** 先试便宜的供应商，失败了退到更强的。
- **应对偶发故障的重试。** 任何 runnable 都能用 `* N` 包起来。
- **处理一个列表。** `find >> check.each(limit=8) >> report`：每一项都会做到，返回的只有最后那个答案。

## 不要被它框住

组合代数是可选的。生物配置加上 `Studio`、`Terrarium`，或者直接用 `Creature.chat()`，已经覆盖了大多数嵌入场景。这些运算符是给这种情况准备的：你*确实*想在纯 Python 里编排多个 Agent，又不想管一张运行时的图。

现状说明：这套代数好用，但还在演进，具体有哪些运算符，可能根据反馈增减。内部流水线优先用它；用在生产环境，要当作早期稳定版看待。

## 延伸阅读

- [Agent 作为 Python 对象](agent-as-python-object.md)：组合代数建立在它之上。
- [用法模式](../patterns.md)：把组合代数和内嵌 Agent 混着用的做法。
- [组合代数指南](../../guides/composition.md)：按任务讲怎么用。
- [Python API](../../reference/python.md) 里的 kohakuterrarium.compose：完整 API。
