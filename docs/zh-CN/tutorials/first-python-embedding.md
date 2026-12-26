---
title: 第一次从 Python 使用
summary: 在自己的 Python 代码里跑 Agent：带类型的一轮轮结果、自定义工具、引擎托管的生物、记录文件和继续。
tags:
  - tutorials
  - python
  - embedding
---

# 第一次从 Python 使用

**问题：** 你想在自己的 Python 应用里跑一只生物：给它派活、看它在做什么、留下记录、以后接着做。

**做完之后：** 一段最小的脚本：用 `Agent.build` 构建 Agent，用 `run` / `run_stream` 一轮轮地驱动它并拿到带类型的结果，用 `@kt.tool` 塞给它一个自定义工具，在 `Terrarium` 里托管生物并存成记录文件，用 `SessionReader` 把记录读回来，再接着做下去。

**前提：** Python 3.12 及以上，看得懂 `async` / `await`。

在这个框架里，Agent 不是一份配置，而是一个 Python 对象。配置只是描述它；`Agent.build(...)` 造出一个归你所有的对象。这套思路见 [Agent 作为 Python 对象](../concepts/python-native/agent-as-python-object.md)。

## 第 1 步：安装

目标：你的程序能 `import kohakuterrarium`，并且有一个会回答的模型。

在你的程序所用的 Python 环境里执行：

```bash
pip install kohakuterrarium
kt setup                 # connect a model
kt install @kt-biome     # the creature used below
```

一行命令安装的那一份用的是它自己的环境，你的程序 `import` 不到。

要改 KohakuTerrarium 本身，就改装源码：在仓库根目录执行 `uv pip install -e ".[dev]"`。

<a id="第-2-步一个-agent一个轮次"></a>

## 第 2 步：一个 Agent，一轮

目标：构建一个 Agent，跑一轮，拿到带类型的结果。

`demo.py`：

```python
import asyncio

from kohakuterrarium import Agent


async def main() -> None:
    agent = await Agent.build("@kt-biome/creatures/general", io="headless")
    await agent.start()
    try:
        result = await agent.run(
            "In one sentence, what is a creature in KohakuTerrarium?",
            timeout=300,
        )
        print(result.text)
        print(f"[status={result.status} {result.duration_s:.1f}s]")
    finally:
        await agent.stop()


asyncio.run(main())
```

运行：

```bash
python demo.py
```

注意三点：

1. `Agent.build` 解析 `@kt-biome/...` 的方式和 CLI 一样，环境没配好时会直接**抛异常**（`kt.errors.ConfigNotFoundError`、`LLMNotConfiguredError` 等），而不是照样跑完却什么都没产出。
2. `run()` 返回 `TurnResult`：`status`（`"ok"` / `"error"` / `"timeout"` / `"interrupted"`）、`text`、`error`、`tool_calls`、`usage`、`duration_s`。这一轮失败时默认抛 `kt.errors.TurnError`；传 `raise_on_error=False`，就可以自己按 `result.status` 分支处理。
3. `timeout=` 会真的打断这一轮，“超时”之后不会还在后台烧 Token。

<a id="第-3-步流式输出"></a>

## 第 3 步：流式输出

目标：文字一到就显示出来，实时看到工具在干什么。

```python
import asyncio

from kohakuterrarium import Agent, Activity, TextChunk, TurnEnded


async def main() -> None:
    agent = await Agent.build("@kt-biome/creatures/general", io="headless")
    await agent.start()
    try:
        async for event in agent.run_stream("Plan a tropical terrarium."):
            if isinstance(event, TextChunk):
                print(event.text, end="", flush=True)
            elif isinstance(event, Activity) and event.kind.startswith("tool_"):
                print(f"\n[{event.kind}] {event.metadata['tool_name']}")
            elif isinstance(event, TurnEnded):
                print(f"\n[done: {event.result.status}]")
    finally:
        await agent.stop()


asyncio.run(main())
```

`run_stream` 逐个产出一个带类型的联合类型（`TextChunk | Activity | TurnEnded`），中途绝不抛异常：错误会以 `Activity(kind="processing_error")` 的形式出现，最后的结果里也有。其他种类的 `Activity` 报告的是子代理、Token 用量之类的事。

## 第 4 步：用普通函数给它加工具

目标：不写任何配置文件，把你自己的能力接给 Agent。

```python
import asyncio

import kohakuterrarium as kt

INVENTORY = {"moss": 12, "fern": 3}


@kt.tool
def check_stock(item: str) -> str:
    """Look up how many units of an item are in stock."""
    count = INVENTORY.get(item.lower())
    return f"{item}: {count} in stock" if count is not None else f"{item}: not found"


async def main() -> None:
    agent = await kt.Agent.build(
        "@kt-biome/creatures/general",
        tools=[check_stock],
        io="headless",
    )
    await agent.start()
    try:
        result = await agent.run("Do we have ferns in stock?")
        print(result.text)
        used = [t.metadata["tool_name"] for t in result.tool_calls if t.kind == "tool_start"]
        print(f"[tools used: {used}]")
    finally:
        await agent.stop()


asyncio.run(main())
```

`@kt.tool` 从类型注解生成参数 schema，从 docstring 取描述；同步函数放到线程里跑，async 函数直接 await。已经在运行的 Agent 也能继续加能力（`agent.add_tool(...)`、`await agent.add_plugin(...)`），系统提示词会刷新，控制器这才真的看得到它们。

<a id="第-5-步托管进引擎带会话文件"></a>

## 第 5 步：交给引擎托管，带记录文件

目标：每只生物有自己的工作目录，还有一个可以接着做的记录文件，而你不用写任何持久化的样板代码。

在脚本旁边建一个 `workdir` 文件夹，放一个文件进去。

```python
import asyncio
from pathlib import Path

from kohakuterrarium import Terrarium


async def main() -> None:
    Path("workdir").mkdir(exist_ok=True)
    async with Terrarium() as engine:
        clerk = await engine.add_creature(
            "@kt-biome/creatures/general",
            pwd="workdir",                        # the creature's cwd
            session="runs/clerk.kohakutr",        # minted + closed for you
            io="headless",                        # the script prints the answer
        )
        result = await clerk.run("Summarize the files in this directory.")
        print(result.text)


asyncio.run(main())
```

引擎能托管任意数量的生物（[`examples/code/batch_grading.py`](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/examples/code/batch_grading.py) 里的[批处理写法](../guides/programmatic-usage.md#批处理的标准写法)，用信号量控制并发，每个提交文件夹跑一只生物）。离开 `async with` 块时，引擎会停掉所有生物，关掉它创建的所有记录文件。如果用 `Terrarium(session_dir="runs/")`，则每张图都会自动持久化。

## 第 6 步：把记录读回来

目标：离线查看发生过什么，不改动文件里记的状态。

```python
from kohakuterrarium import SessionReader

with SessionReader("runs/clerk.kohakutr") as r:
    print(r.meta["session_id"], r.meta["status"])
    for turn in r.turns():
        tools = [tc["name"] for tc in turn.tool_calls]
        print(f"- {turn.user_text[:40]!r} -> {turn.assistant_text[:60]!r} {tools}")
```

`SessionReader` 是只读的（它通过 `SessionStore.open_readonly` 打开），所以查看记录永远不会更新 `last_active`，也不会改 `status`。

## 第 7 步：接着做

目标：在一个新进程里把对话接起来。

```python
import asyncio

from kohakuterrarium import Terrarium


async def main() -> None:
    async with await Terrarium.resume("runs/clerk.kohakutr", io="headless") as engine:
        clerk = engine.list_creatures()[0]
        result = await clerk.run("Continue where you left off.")
        print(result.text)


asyncio.run(main())
```

`Terrarium.resume` 按记录文件里保存的样子重建生物，连同它们的配置和频道，再把存下的聊天记录放回去。如果引擎已经在跑别的图，用 `engine.adopt_session(...)` 做同样的事。

## 你学到了什么

- `Agent.build` 是标准的构造方式；出问题时抛带类型的 `kt.errors.*` 异常，而不是悄悄凑合。
- `run()` 返回 `TurnResult`；`run_stream()` 产出带类型的事件；`timeout=` 是真打断。
- `@kt.tool` 把普通函数变成 Agent 的工具；用 `tools=` / `add_tool` 接进去。
- `Terrarium` 托管生物，每只有自己的 `pwd`，`session=` 负责持久化；`SessionReader` 把文件读回来；`Terrarium.resume` 接着做。

## 接下来读什么

- [从 Python 使用](../guides/programmatic-usage.md)：按任务组织的 Python 接口参考，包括引擎事件、热插拔和校验。
- [组合代数](../guides/composition.md)：用 `>>`、`&`、`|`、`*` 运算符搭单次请求内的流水线。
- [对话与继续](../guides/sessions.md)：关于 `.kohakutr` 文件的一切。
- [Python API](../reference/python.md)：确切的方法签名。
