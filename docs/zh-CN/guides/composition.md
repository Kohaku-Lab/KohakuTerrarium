---
title: 组合代数
summary: 在 Python 里用四个运算子把 Agent 和函数串起来：接着做、同时做、失败换另一个、重试。
tags:
  - guides
  - python
  - composition
---

# 组合

这一页给想在 Python 里让好几只 Agent 一起工作、又不需要一个生态瓶的人。

Agent 和 async 函数都可以当成积木。四个运算子 `>>`、`&`、`|`、`*` 分别是接着做、同时做、失败时换另一个、重试。结果还是一块积木（`BaseRunnable`），可以继续接下去。

概念入门：[组合代数](../concepts/python-native/composition-algebra.md)、
[Agent 作为 Python 对象](../concepts/python-native/agent-as-python-object.md)。

循环由你的程序控制时，用这一页的做法，例如 writer 和 reviewer 来回直到通过、同时问好几只，或先试便宜的再试贵的。要好几只生物用频道一直合作时，用[生态瓶](terrariums.md)。

## 运算符

| 运算符 | 含义 |
|---|---|
| `a >> b` | 顺序：`b(a(x))`。自动展平。右侧是 dict 则变成 `Router`。 |
| `a & b` | 平行：两边并行运行，返回结果的 **tuple**。有一边失败时，会先停下另一边，再抛出异常。 |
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

<!-- kt-docs: not run: the arguments, not a call -->
```python
await agent(config, engine=None, pwd=None, llm=None, io="none")   # -> AgentRunnable
factory(config, engine=None, pwd=None, llm=None, io="none")       # -> AgentFactory
```

- `config`：`AgentConfig`、文件系统路径，或
  `@pkg/creatures/<name>` 引用。
- `engine`：放进哪一个共用的 `Terrarium`。不写时，每一块各有自己的引擎，用完一起关掉。给它一个共用的引擎，就不必每次都等引擎启动；这时关掉积木只会移除它的生物，你的引擎不受影响。
- `pwd`：生物的工作文件夹（无全局 chdir）。
- `llm`：profile 名、`LLMProfile` 或供应商实例，与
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
    r2 = await swe("Now fix the auth bug.")   # 同一段对话

coder = factory("@kt-biome/creatures/swe")
r1 = await coder("Task 1")                    # 全新的生物
r2 = await coder("Task 2")                    # 又一个全新的生物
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
    await engine.apply_recipe("@kt-biome/terrariums/swe_team")
    draft = step(engine["swe"]) >> step(engine["reviewer"])
    print(await draft("Fix the off-by-one in pagination.py."))
```

这个团队的两只生物存在同一个会话里，之后可以在网页、ktui 或用
`kt resume` 打开。流水线本身不会保存：再运行一次就是从第一步开始。

一步就是生物的一轮。生物留在后台运行的工作，下一步不会等。

## 作者 ↔ 评审循环

重复运行一条双 Agent 流水线，直到评审通过：

```python
import asyncio
from kohakuterrarium.compose import agent
from kohakuterrarium.core.config.types import AgentConfig

def make(name, prompt):
    return AgentConfig(name=name, system_prompt=prompt)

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
from kohakuterrarium.compose import factory

writer = factory(make("writer", "You are a writer."))
reviewer = factory(make("reviewer", "Strict reviewer. Say APPROVED when good."))

async for feedback in (writer >> reviewer).iterate("Write a haiku about coding."):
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

三只同时运行，所以等的是最慢的那一只，不是三只加起来。结果是一个 tuple，照你写的顺序。有一只失败时，会先停下其他的，再抛出异常，不会有 Agent 在后面继续花钱。

只要有一个好答案就行时，问两个模型（名称见 `kt model list`），用最先答好的：

```python
from kohakuterrarium.compose import first

config = make("brief", "Answer in one sentence.")
quick = first(factory(config, llm="anthropic/claude-haiku-5.5"), factory(config, llm="openai/gpt-6-luna"))
answer = await quick("What is recursion?")
```

## 重试 + 回退链

昂贵的专家试两次，再回退到便宜的通才：

```python
expert = factory(make("expert", "Explain in depth."), llm="anthropic/claude-opus-5.6")
generalist = factory(make("generalist", "Explain simply."), llm="anthropic/claude-haiku-5.5")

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
from typing import Literal

from kohakuterrarium.compose import pure

kind = ask("Code, math or prose?") >> creature.returns(Literal["code", "math", "prose"])

async def classify(task):
    return await kind(task), task

router = pure(classify) >> {
    "code": factory(make("coder", "You write code.")),
    "math": factory(make("solver", "You solve problems step by step.")),
    "_default": generalist,       # 可省略；接住其余的
}
print(await router("Write a function that reverses a string."))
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
轮次的 `TurnResult`，有工具、图片和 Token。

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
from pathlib import Path

async def save_review(text):
    Path("review.md").write_text(text, encoding="utf-8")
    return text

pipeline = (
    writer
    >> str.strip                      # 对输出套用普通函数
    >> (lambda t: f"Review:\n{t}")    # lambda
    >> reviewer
    >> save_review                    # 你自己的 async 函数
)
print(await pipeline("Write a haiku about coding."))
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
- **重试不重试。**`* N` 只在异常时触发；Agent 这一步的轮次失败时
  会抛出 `TurnError`。用
  `.fails_when(pred)` 把“看着不对的成功”变成异常。
- **步骤之间类型不匹配。** 每一步的输出就是下一步的输入。插一个
  `pure` 函数（或 lambda）做适配。

## 另请参阅

- [编程式用法](programmatic-usage.md)：底层的 `Agent` / `Terrarium` / `Creature` API。
- [概念 / 组合代数](../concepts/python-native/composition-algebra.md)：设计动机。
- [参考 / Python API](../reference/python.md#compose)：导出与运算符签名。
- [`examples/code/`](https://github.com/Kohaku-Lab/KohakuTerrarium/tree/main/examples/code)：`review_loop.py`、`ensemble_voting.py`、`debate_arena.py`、`smart_router.py`、`pipeline_transforms.py`、`terrarium_flow.py`。
