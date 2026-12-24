---
title: 组合代数
summary: 用顺序 / 并行 / 回退 / 重试运算符，在纯 Python 里把 Agent 和异步可调用对象拼起来。
tags:
  - guides
  - python
  - composition
---

# 组合

写给想在纯 Python 里做多 Agent 编排、又不想搭一个生态瓶的读者。

组合代数把 Agent 和异步可调用对象当成可组合的单元。四个运算符
（`>>`、`&`、`|`、`*`）覆盖顺序、并行、回退和重试。一切都返回
`BaseRunnable`，可以继续往下组合。

概念入门：[组合代数](../concepts/python-native/composition-algebra.md)、
[Agent 作为 Python 对象](../concepts/python-native/agent-as-python-object.md)。

当你想要的循环在生物 (creature) 外面时用这份指南：作者 ↔ 评审循环到
通过为止、并行集成、从便宜到昂贵的回退链。需要共享频道的横向多
Agent 系统时，用 [生态瓶](terrariums.md)。

## 运算符

| 运算符 | 含义 |
|---|---|
| `a >> b` | 顺序：`b(a(x))`。自动展平。右侧是 dict 则变成 `Router`。 |
| `a & b` | 并行：两个并发运行，返回结果**元组**。首个失败发生时，存活的兄弟会先被取消并 await 完毕，异常才向外传播。 |
| `a \| b` | 回退：`a` 抛错时，用原始输入运行 `b`。`b` 也失败时，`a` 的异常作为 `__cause__` 链上。 |
| `a * N` | 重试：出异常时最多尝试 `N` 次（立即重试，无延迟）。 |

优先级遵循 Python 运算符：`*` 最紧，其次 `>>`，再 `&`，最后 `|`。
所以 `a >> b & c` 是 `(a >> b) & c`，`a & b | c` 是 `(a & b) | c`。
拿不准就加括号。

组合子与方法：

- `Pure(fn)` / `pure(fn)`：包装一个普通的同步或异步可调用对象。
- `.retry(max_attempts, *, backoff=0.0, max_backoff=30.0)`：类似
  `* N`，但带指数退避：第一次失败后睡 `backoff` 秒，每次翻倍，
  上限 `max_backoff`。
- `.map(fn)`：后置变换输出（`self >> pure(fn)`）。
- `.contramap(fn)`：前置变换输入（`pure(fn) >> self`）。
- `.fails_when(pred)`：输出命中谓词时抛 `ValueError`
  （可与 `|` 组合）。
- `.each(limit=None)`：列表里每一项都运行一次，同时最多 `limit` 个；
  按原来的顺序返回 list。
- `.until(done, limit=None)`：一直重复，每次的输出就是下一次的输入，
  直到 `done(输出)` 成立。跑满 `limit` 轮还没好就抛 `NotDoneError`，
  它的 `last` 是最后一次的输出。
- `first(a, b, ...)`：同时问，谁先答好就用谁，其他的停下。
- `.within(seconds)`：超过时间就停下并抛 `TurnTimeoutError`。
  等人回答问题的时间不算。
- `.returns(type)`：把生物的答案读成 pydantic 模型或其他类型，而不是文本。
- `.trace(x)` / `.stream(x)`：运行结束时，或边运行边拿到每一步的记录。
- `pipeline.iterate(initial_input)`：异步迭代器，把每次输出回喂为
  下一次输入；`it.feed(value)` 可覆盖下一次输入。

## `agent`、`factory` 与 `step`

前两个会为流水线生成一只生物，接受同样的关键字参数：

```python
await agent(config, engine=None, pwd=None, llm=None, io="none")   # -> AgentRunnable
factory(config, engine=None, pwd=None, llm=None, io="none")       # -> AgentFactory
```

- `config`：`AgentConfig`、文件系统路径，或
  `@pkg/creatures/<name>` 引用。
- `engine`：要生成到的共享 `Terrarium`。省略时，每个包装器会
  自己起一个私有引擎、并随 runnable 一起拆掉；传共享引擎可以在多个
  compose Agent 之间摊薄启动成本（此时关闭 runnable 只移除它的生物，
  绝不动你的引擎）。
- `pwd`：生物的工作目录（无全局 chdir）。
- `llm`：profile 名、`LLMProfile` 或提供商实例，与
  `Agent.build` / `Terrarium.add_creature` 的语法相同。
- `io`：`"none"`（默认）不启动配置里的输入，`"headless"` 连输出也静音，
  `"config"` 两者都启动。

`agent(...)` 是**持久的**：立即启动，对话跨调用累积，必须关闭
（用 `async with`）。`factory(...)` 是**按调用的**：每次调用一个全新
Agent，无状态延续，也没有需要管理的生命周期。

```python
from kohakuterrarium.compose import agent, factory

async with await agent("@kt-biome/creatures/swe", llm="default") as swe:
    r1 = await swe("Read the repo.")
    r2 = await swe("Now fix the auth bug.")   # same conversation

coder = factory(some_config)
r1 = await coder("Task 1")                    # fresh agent
r2 = await coder("Task 2")                    # another fresh agent
```

构造是严格的：错误路径抛 `ConfigNotFoundError`，未安装的包抛
`PackageNotInstalledError`，错误的 `llm` 选择器抛
`LLMNotConfiguredError`；这些都在 `agent()` / 第一次调用 `factory` 时就抛，
而不是稍后变成一个空回复。

第三个 `step(creature)` 用的是已经住在生态瓶里的生物。它保有自己的对话、
会话和在生态瓶里的位置，流水线只决定什么时候问它：

```python
from kohakuterrarium import Terrarium
from kohakuterrarium.compose import step

async with Terrarium(session_dir="sessions") as engine:
    await engine.apply_recipe("my-team")
    draft = step(engine["writer"]) >> step(engine["reviewer"])
    print(await draft("Write a label for the fern."))
```

这个团队的两只生物存在同一个会话里，之后可以在网页、ktui 或用
`kt resume` 打开。流水线本身不会保存：再运行一次就是从第一步开始。

一步就是生物的一个回合。生物留在后台运行的工作，下一步不会等。

## 作者 ↔ 评审循环

重复运行一条双 Agent 流水线，直到评审通过：

```python
import asyncio
from kohakuterrarium.compose import agent
from kohakuterrarium.core.config.load import load_agent_config

def make(name, prompt):
    c = load_agent_config("@kt-biome/creatures/general")
    c.name, c.system_prompt = name, prompt
    c.tools, c.subagents = [], []
    return c

async def main():
    async with await agent(make("writer", "You are a writer.")) as writer, \
               await agent(make("reviewer", "Strict reviewer. Say APPROVED when good.")) as reviewer:

        pipeline = writer >> (lambda text: f"Review this:\n{text}") >> reviewer
        done = pipeline.until(lambda feedback: "APPROVED" in feedback, limit=5)
        print(await done("Write a haiku about coding."))

asyncio.run(main())
```

`.until()` 把输出回喂为下一次输入。每一轮还想多做点事时，用 `.iterate()`
把同样的循环交给 `async for`：

```python
async for feedback in pipeline.iterate("Write a haiku about coding."):
    print(f"Reviewer: {feedback[:120]}")
    if "APPROVED" in feedback:
        break
```

## 列表里每一项都做

```python
from pydantic import BaseModel
from kohakuterrarium.compose import factory

class Files(BaseModel):
    names: list[str]

def ask(what):
    return lambda text: f"{what}\n\n{text}"

creature = factory("@kt-biome/creatures/general", io="headless")

find = ask("Which files should be checked?") >> creature.returns(Files) >> (lambda found: found.names)
check = ask("Find the mistakes in this file.") >> creature
short = ask("Sum this up in three points.") >> creature

audit = find >> check.within(300).each(limit=8) >> "\n\n".join >> short
print(await audit("src/"))
```

第一只生物用列表回答，接着同时最多八只各看一个文件，最后一只读所有答案。
有一项失败时，其他的会停下，整步算失败；想略过它继续，写成
`(check | (lambda name: "没有检查")).each()`。`(check * 2).each()` 只重试失败的那一项。

`.returns()` 会告诉生物答案要用什么格式。格式不对时，会连同原因请同一只生物重答，
总共最多三次（`tries=`）。除了模型，也可以用 `list[str]` 或
`Literal["bug", "wish"]` 这类类型，后者很适合用在路由。

## 并行集成 + 择优

三个 Agent 并行跑，留最长的答案：

```python
from kohakuterrarium.compose import factory

fast = factory(make("fast", "Answer concisely."))
deep = factory(make("deep", "Answer thoroughly."))
creative = factory(make("creative", "Answer imaginatively."))

ensemble = (fast & deep & creative) >> (lambda results: max(results, key=len))
best = await ensemble("What is recursion?")
```

三个并发运行，你付出的是最大延迟，不是延迟之和。
积的结果是元组，按分支顺序排列。某个分支抛错时，其他分支会先被
取消（并 await 完毕），异常才向外传播，不会留下脱缰的 Agent 继续
烧 LLM 轮次。

只要有一个好答案就行时，问两个模型（名称见 `kt model list`），用最先答好的：

```python
from kohakuterrarium.compose import first

quick = first(factory(config, llm="claude-haiku-5.5"), factory(config, llm="gpt-6-luna"))
answer = await quick("What is recursion?")
```

## 重试 + 回退链

昂贵的专家试两次，再回退到便宜的通才：

```python
safe = (expert * 2) | generalist
result = await safe("Explain JSON-RPC.")
```

带尝试间退避：

```python
safe = expert.retry(3, backoff=2.0, max_backoff=30.0) | generalist
```

再配上错误谓词式回退：

```python
cheap = fast.fails_when(lambda r: len(r) < 50)
pipeline = cheap | deep            # if fast returns < 50 chars, try deep
```

整条链都失败时，你接到的异常会把主分支的失败带在 `__cause__` 上，
调试时原始错误不会丢。

## 路由

`>>` 右侧的 dict 会变成 `Router`：

```python
router = classifier >> {
    "code":   coder,
    "math":   solver,
    "prose":  writer,
    "_default": generalist,       # optional catch-all
}
```

路由器根据上游输出选键：二元组 `(key, payload)` 把 `payload` 路由到
名为 `key` 的分支；其他值则同时作为键和载荷。没有匹配分支也没有
`_default` 时抛 `KeyError`。

## 看看发生了什么

```python
trace = await audit.trace("src/")
print(trace.value, trace.tokens)
print(trace)                       # 每一步一行

for at in trace.steps:             # 函数和生物都在，按开始的顺序
    print(at.name, at.input, at.output, at.error, at.turns)
```

流水线失败时 `trace` 不会抛错：`trace.ok` 是 false，`trace.error` 是原因，
读 `trace.value` 才会抛出来，走到那里为止的每一步都在记录里。`at.turns` 是每个
回合的 `TurnResult`，有工具、图片和 token。

`stream` 边运行边给同样的内容，用的是 `run_stream` 的事件：

```python
from kohakuterrarium import TextChunk
from kohakuterrarium.compose import FlowEnded, StepEvent

async for event in audit.stream("src/"):
    match event:
        case StepEvent(at, TextChunk(text)):
            print(at.name, text)
        case FlowEnded(trace):
            print(trace.value)
```

要提早离开循环时，用 `contextlib.aclosing` 包起来，生物就会马上停下。

## 下一只生物读到什么

- **文本**照原样。**好几个答案**（`&` 的元组、`.each()` 的列表）变成分段的文本。
  **模型、dataclass 和 dict** 变成 JSON。你自己的函数拿到的是原本的值，所以要用列表拼出
  文本时先接起来，就像上面的 `"\n\n".join`。
- **斜杠命令**只在你自己交进去的内容里有效：`await swe("/clear")` 会清空对话。
  前面的步骤写出同样的字，就只是字。

## 有人停下一只生物时

停止按钮调用的是 `creature.agent.interrupt()`；这时整条流水线会以 `FlowStoppedError` 停下。
`|` 不会换人，`*` 不会重试，同时在做的其他生物也会停。

## Agent 与函数混搭

普通可调用对象自动包成 `Pure`：

```python
pipeline = (
    writer
    >> str.strip                      # plain callable on the output
    >> (lambda t: f"Review:\n{t}")    # lambda
    >> reviewer
    >> save_review                    # 你自己的异步函数
)
```

同步、异步都行；异步会自动 await。

## 什么时候改用生态瓶

选生态瓶，当：

- 生物需要*持续*运行，按自己的节奏响应消息。
- 你需要热插拔生物或外部可观测性。
- 多只生物共享一个工作区（记忆、频道），需要 `Environment` 隔离。

选组合，当：

- 你的应用是编排者，按需调用 Agent。
- 流水线是短命的（请求级，不是长驻的）。
- 你想要原生 Python 控制流（`for`、`if`、`try`、`gather`）。

两者可以混用：`step()` 用的是运行中生态瓶里的生物；给 `agent()` /
`factory()` 传 `engine=`，它们的生物就会加进同一个引擎。

## 故障排查

- **持久 `agent()` 关闭后复用就抛错。** 它是异步上下文管理器，
  所有调用都放在 `async with` 里。
- **流水线莫名其妙返回元组。** 你某处用了 `&`；结果是元组。加
  `>> (lambda results: ...)` 来收拢。
- **`each() needs a list of items`。** 前一步返回的是文本或模型。用
  `.returns(list[str])`，或用函数把列表拿出来。
- **重试不重试。**`* N` 只在异常时触发；Agent 这一步的回合失败时
  会抛出 `TurnError`。用
  `.fails_when(pred)` 把“看着不对的成功”变成异常。
- **步骤之间类型不匹配。** 每一步的输出就是下一步的输入。插一个
  `pure` 函数（或 lambda）做适配。

## 另请参阅

- [编程式用法](programmatic-usage.md)：底层的 `Agent` / `Terrarium` / `Creature` API。
- [概念 / 组合代数](../concepts/python-native/composition-algebra.md)：设计动机。
- [参考 / Python API](../reference/python.md#compose)：导出与运算符签名。
- [`examples/code/`](https://github.com/Kohaku-Lab/KohakuTerrarium/tree/main/examples/code)：`review_loop.py`、`ensemble_voting.py`、`debate_arena.py`、`smart_router.py`、`pipeline_transforms.py`、`terrarium_flow.py`。
