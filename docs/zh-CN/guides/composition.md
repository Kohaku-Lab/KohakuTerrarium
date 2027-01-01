---
title: 用 Python 编排流程
summary: "像写公式一样把生物和函数拼起来：依次做、同时做、不行换一个、再来一次、对每一项做、做到合格为止；回答可以是带类型的对象，能限时，每一步花了多少都有记录。"
tags:
  - guides
  - python
  - composition
---

# 用 Python 编排流程

活儿怎么从一只生物传到另一只，写成一行 Python 就行：

```python
from kohakuterrarium.compose import factory

creature = factory("@kt-biome/creatures/general", io="headless")
find = creature.returns(list[str])
check = (lambda file: f"Find the mistakes in {file}.") >> creature

report = find >> check.each(limit=8) >> "\n\n".join | (lambda task: "Nothing was checked.")
print(await report("List the Python files in src/."))
```

`>>` 是然后，`&` 是同时，`|` 是不行就换，`*` 是再来一次。生物和你自己的函数都能当其中一步，回答可以是带类型的对象，跑完能看到每一步做了什么、花了多少。结果仍是一个 `BaseRunnable`，可以接着拼。

概念入门：[组合代数](../concepts/python-native/composition-algebra.md)、[Agent 作为 Python 对象](../concepts/python-native/agent-as-python-object.md)。

需要在生物外面写循环时看这一页，比如 writer 和 reviewer 来回改到通过、几个并行取优、先便宜后贵的回退链。要是几只生物长期通过共享频道协作，用[生态瓶](terrariums.md)。

## 运算符

| 运算符 | 含义 |
|---|---|
| `a >> b` | 顺序：`b(a(x))`。自动展平。右边是 dict 就变成 `Router`。 |
| `a & b` | 并行：两个同时跑，返回结果**元组**。谁先失败，其余的会被取消并等它们收尾，然后异常才往外抛。 |
| `a \| b` | 回退：`a` 抛异常时，用原始输入跑 `b`。`b` 也失败的话，`a` 的异常串在 `__cause__` 上。 |
| `a * N` | 重试：抛异常时最多试 `N` 次（立刻重试，不等待）。 |

优先级就是 Python 运算符的优先级：`*` 最高，然后是 `>>`，再是 `&`，最后是 `|`。所以 `a >> b & c` 是 `(a >> b) & c`，`a & b | c` 是 `(a & b) | c`。拿不准就加括号。

组合子和方法：

- `Pure(fn)` / `pure(fn)`：把普通的同步或异步可调用对象包起来。
- `.retry(max_attempts, *, backoff=0.0, max_backoff=30.0)`：和 `* N` 类似，但带指数退避：第一次失败后等 `backoff` 秒，之后每次翻倍，最多 `max_backoff`。
- `.map(fn)`：对输出做后处理（`self >> pure(fn)`）。
- `.contramap(fn)`：对输入做预处理（`pure(fn) >> self`）。
- `.fails_when(pred)`：输出命中判断函数时抛 `ValueError`（可以和 `|` 配合）。
- `.each(limit=None)`：列表里每一项各跑一次，同时最多 `limit` 个；返回顺序相同的列表。
- `.until(done, limit=None)`：循环执行，每次的输出当下一次的输入，直到 `done(output)` 为真。跑满 `limit` 轮还不行就抛 `NotDoneError`，它的 `last` 是最后一次的输出。
- `first(a, b, ...)`：同时问所有的，取最先回来的答案，其余停掉。
- `.within(seconds)`：超时就停掉工作并抛 `TurnTimeoutError`。等人回答问题的时间不算。
- `.returns(type)`：把生物的回答解析成 pydantic 模型或别的类型，而不是文本。
- `.trace(x)` / `.stream(x)`：运行的同时拿到每一步的记录，前者跑完给，后者边跑边给。
- `pipeline.iterate(initial_input)`：异步迭代器，把每次输出喂回去当下一次输入；`it.feed(value)` 可以改下一次的输入。

## `agent`、`factory` 和 `step`

前两个为流水线造一只生物；除了 `config`，其余参数都用关键字传：

<!-- kt-docs: not run: the arguments, not a call -->
```python
await agent(config, engine=None, pwd=None, llm=None, io="none")   # -> AgentRunnable
factory(config, engine=None, pwd=None, llm=None, io="none")       # -> AgentFactory
```

- `config`：`AgentConfig`、文件系统路径，或 `@pkg/creatures/<name>` 引用。
- `engine`：把生物放进哪个共享的 `Terrarium`。不传时，每个包装对象自己起一个私有引擎，随 runnable 一起销毁；传一个共享引擎，很多组合用的 Agent 就能分摊启动开销（这时关闭 runnable 只移除它的生物，不动你的引擎）。
- `pwd`：生物的工作目录（不做全局 chdir）。
- `llm`：profile 名、`LLMProfile` 或供应商实例，写法和 `Agent.build` / `Terrarium.add_creature` 一样。
- `io`：`"none"`（默认）不启用配置里的输入，`"headless"` 连打印输出也不启用，`"config"` 两者都启用。

`agent(...)` 是**常驻**的：立即启动，聊天记录跨调用累积，必须关闭（用 `async with`）。`factory(...)` 是**按调用**的：每次调用一个全新的 Agent，状态不带过去，也没有生命周期要管。

```python
from kohakuterrarium.compose import agent, factory

async with await agent("@kt-biome/creatures/swe", llm="default") as swe:
    r1 = await swe("Read the repo.")
    r2 = await swe("Now fix the auth bug.")   # same conversation

coder = factory("@kt-biome/creatures/swe")
r1 = await coder("Task 1")                    # fresh agent
r2 = await coder("Task 2")                    # another fresh agent
```

构造是严格的：路径错了抛 `ConfigNotFoundError`，扩展包没装抛 `PackageNotInstalledError`，`llm` 选择器写错抛 `LLMNotConfiguredError`。这些在调用 `agent()` 或第一次调用 `factory` 时就抛出来，不会拖到后面变成一个空回复。

第三个 `step(creature)` 用的是生态瓶里已经在的生物。它保留自己的聊天记录、对话记录和在生态瓶里的位置，流水线只决定什么时候问它：

```python
from kohakuterrarium import Terrarium
from kohakuterrarium.compose import step

async with Terrarium(session_dir="sessions") as engine:
    await engine.apply_recipe("@kt-biome/terrariums/swe_team")
    draft = step(engine["swe"]) >> step(engine["reviewer"])
    print(await draft("Fix the off-by-one in pagination.py."))
```

这个团队的两只生物在同一个对话里，之后可以在网页、ktui 里或用 `kt resume` 重新打开。流水线本身不保存：再跑一次就从第一步开始。

一个 step 就是它那只生物的一轮。生物丢到后台还在跑的活，下一步不会等。

## writer ↔ reviewer 循环

反复跑一条两个 Agent 的流水线，直到 reviewer 通过：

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

`.until()` 把输出喂回去当下一次输入。想在每一轮里多做点事，就用 `.iterate()`，同样的循环交给 `async for`：

```python
from kohakuterrarium.compose import factory

writer = factory(make("writer", "You are a writer."))
reviewer = factory(make("reviewer", "Strict reviewer. Say APPROVED when good."))

async for feedback in (writer >> reviewer).iterate("Write a haiku about coding."):
    print(f"Reviewer: {feedback[:120]}")
    if "APPROVED" in feedback:
        break
```

## 列表里每一项都处理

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

第一只生物回一个列表，接着最多八只同时各看一个文件，最后一只读完它们所有的回答。某一项失败时，其余的停掉，整步失败；`(check | (lambda name: "not checked")).each()` 则跳过它继续。`(check * 2).each()` 只重试失败的那一项。

`.returns()` 会告诉生物回答要用什么格式。格式不对时，连同原因发回给同一只生物重答，最多答三次（`tries=`）。除了模型类，也接受 `list[str]`、`Literal["bug", "wish"]` 这类类型，后者很适合接路由。

## 并行取最优

三个 Agent 并行跑，留最长的回答：

```python
from kohakuterrarium.compose import factory

fast = factory(make("fast", "Answer concisely."))
deep = factory(make("deep", "Answer thoroughly."))
creative = factory(make("creative", "Answer imaginatively."))

ensemble = (fast & deep & creative) >> (lambda results: max(results, key=len))
best = await ensemble("What is recursion?")
```

三个同时跑，花的时间是最慢的那个，不是三个相加。结果是按分支顺序排的元组。某个分支抛异常时，其他分支会先被取消（并等收尾）再往外抛，不会有脱管的 Agent 在后面继续烧模型调用。

只要有一个不错的回答就行时，问两个模型（名字见 `kt model list`），取先答完的：

```python
from kohakuterrarium.compose import first

config = make("brief", "Answer in one sentence.")
quick = first(factory(config, llm="anthropic/claude-haiku-5.5"), factory(config, llm="openai/gpt-6-luna"))
answer = await quick("What is recursion?")
```

## 重试加回退链

贵的专家试两次，不行就退到便宜的通才：

```python
expert = factory(make("expert", "Explain in depth."), llm="anthropic/claude-opus-5.6")
generalist = factory(make("generalist", "Explain simply."), llm="anthropic/claude-haiku-5.5")

safe = (expert * 2) | generalist
result = await safe("Explain JSON-RPC.")
```

两次尝试之间加退避：

```python
safe = expert.retry(3, backoff=2.0, max_backoff=30.0) | generalist
```

和用判断函数触发的回退组合起来：

```python
cheap = fast.fails_when(lambda r: len(r) < 50)
pipeline = cheap | deep            # if fast returns < 50 chars, try deep
```

整条链都失败时，你捕到的异常在 `__cause__` 里带着第一个主分支的失败原因，调试时原始错误不会丢。

## 路由

`>>` 右边放 dict，就变成 `Router`：

```python
from typing import Literal

from kohakuterrarium.compose import pure

kind = ask("Code, math or prose?") >> creature.returns(Literal["code", "math", "prose"])

async def classify(task):
    return await kind(task), task

router = pure(classify) >> {
    "code": factory(make("coder", "You write code.")),
    "math": factory(make("solver", "You solve problems step by step.")),
    "_default": generalist,       # optional catch-all
}
print(await router("Write a function that reverses a string."))
```

路由器按上游的输出选分支：二元组 `(key, payload)` 把 `payload` 交给名为 `key` 的分支；其他值既当键又当内容。没有匹配的分支，也没有 `_default`，就抛 `KeyError`。

## 看看发生了什么

```python
trace = await audit.trace("src/")
print(trace.value, trace.tokens)
print(trace)                       # one line for each step

for at in trace.steps:             # functions and creatures, in the order they began
    print(at.name, at.input, at.output, at.error, at.turns)
```

流水线失败时 `trace` 不抛异常：`trace.ok` 为 false，`trace.error` 是原因，读 `trace.value` 时才抛出来，出错之前的每一步都记着。`at.turns` 是每一轮的 `TurnResult`，带着工具、图片和 Token。

`stream` 在运行过程中给出同样的内容，用的是 `run_stream` 的那套事件：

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

几只生物同时运行时，文本会混在一起到达，而同一只生物跑两次，`at.name` 又完全一样。要分清是哪一次，就用 `is` 比较 `at`：同一次运行的所有事件带的都是同一个 `at` 对象，`trace.steps` 里放的也是它。这一次拿到的输入看 `at.input`。

要提前跳出循环时，用 `contextlib.aclosing` 包一层，生物才会马上停。

## 下一只生物读到什么

- **文本原样传过去。** **多个回答**（`&` 的元组、`.each()` 的列表）变成一段一段的段落。**模型、dataclass 和 dict** 转成 JSON。你自己写的函数拿到的是值本身，所以要从列表拼文本时得先 join，就像上面的 `"\n\n".join`。
- **斜杠命令只在你亲手传入时生效：** `await swe("/clear")` 会清空上下文。上一步写出同样的字符，只当文本处理。

## 有人停掉一只生物时

停止按钮调用的是 `creature.agent.interrupt()`，它会让整条流水线以 `FlowStoppedError` 停下。`|` 不会接手，`*` 不会重试，在它旁边干活的生物也一起停。

## Agent 和函数混用

普通的可调用对象会自动用 `Pure` 包起来：

```python
from pathlib import Path

async def save_review(text):
    Path("review.md").write_text(text, encoding="utf-8")
    return text

pipeline = (
    writer
    >> str.strip                      # plain callable on the output
    >> (lambda t: f"Review:\n{t}")    # lambda
    >> reviewer
    >> save_review                    # your own async function
)
print(await pipeline("Write a haiku about coding."))
```

同步和异步的可调用对象都行，异步的会自动 await。

## 什么时候改用生态瓶

适合用生态瓶：

- 生物要*持续*运行，按自己的节奏响应消息。
- 你需要热插拔生物，或从外部观察。
- 多只生物共享工作区（记忆、频道），需要 `Environment` 隔离。

适合用组合代数：

- 由你的应用做编排，需要时才调 Agent。
- 流水线寿命短（跟着一次请求走，不常驻）。
- 你想用原生的 Python 控制流（`for`、`if`、`try`、`gather`）。

两者可以混着用：`step()` 用运行中生态瓶里的生物，`engine=` 让 `agent()` / `factory()` 把自己的生物加到同一个引擎。

## 故障排查

- **常驻的 `agent()` 关闭后再用会报错。** 它是异步上下文管理器，所有调用都放在 `async with` 里面。
- **流水线返回了元组，出乎意料。** 你在某处用了 `&`，结果就是元组。加一个 `>> (lambda results: ...)` 收拢。
- **`each() needs a list of items`。** 前一步返回的是文本或模型对象。用 `.returns(list[str])`，或用函数把列表取出来。
- **重试没有重试。** `* N` 只在抛异常时触发，Agent 这一步在那一轮失败时抛 `TurnError`。想把“看起来成功但结果不行”也算失败，用 `.fails_when(pred)` 转成异常。
- **前后两步类型对不上。** 上一步的输出就是下一步的输入，插一个 `pure` 函数（或 lambda）做适配。

## 另见

- [从 Python 使用](programmatic-usage.md)：底层的 `Agent` / `Terrarium` / `Creature` API。
- [概念 / 组合代数](../concepts/python-native/composition-algebra.md)：设计思路。
- [参考 / Python API](../reference/python.md#compose)：导出项和运算符签名。
- [`examples/code/`](https://github.com/Kohaku-Lab/KohakuTerrarium/tree/main/examples/code)：`review_loop.py`、`ensemble_voting.py`、`debate_arena.py`、`smart_router.py`、`pipeline_transforms.py`、`terrarium_flow.py`。
