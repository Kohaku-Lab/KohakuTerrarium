---
title: 第一次从 Python 使用
summary: 在自己的 Python 程序里跑 Agent：问一轮、给它工具、存下会话再恢复。
tags:
  - tutorials
  - python
  - embedding
---

# 第一次从 Python 使用

**问题：** 你想在自己的 Python 程序里用一只生物：
交工作给它、看它在做什么、留下记录、之后再接着做。

做完之后，你会有一段短短的脚本：用 `Agent.build` 建立 Agent，用
`run` 和 `run_stream` 一轮一轮地问，用 `@kt.tool` 给它自己的工具，
让 `Terrarium` 运行生物并存下会话，用 `SessionReader` 读回来，
最后恢复它。

**前置条件：** Python 3.12 以上，看得懂 `async` 和 `await`。

在这里，Agent 是一个 Python 对象，不是一份配置文件。配置文件只写着它该是
什么样子；`Agent.build(...)` 照着做出来，交给你。为什么这样，看
[agent-as-python-object](../concepts/python-native/agent-as-python-object.md)。

## 第 1 步：安装

目标：你的程序能 `import kohakuterrarium`，并且有一个会回答的模型。

在你的程序使用的 Python 环境里：

```bash
pip install kohakuterrarium
kt setup                 # 连接一个模型
kt install @kt-biome     # 下面用到的生物
```

用一行命令安装的那一份有自己的环境，你的程序 `import` 不到。

要改 KohakuTerrarium 本身，就改装源码：在仓库根目录执行
`uv pip install -e ".[dev]"`。

<a id="第-2-步一个-agent一个轮次"></a>

## 第 2 步：一只 Agent，一轮

目标：建立一只 Agent，问它一次，拿到结果。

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

注意三件事：

1. `Agent.build` 和 CLI 一样认得 `@kt-biome/...`。哪里没设置好，它马上
   **抛出错误**（`kt.errors.ConfigNotFoundError`、
   `LLMNotConfiguredError` 等），不会跑了半天却什么都没有。
2. `run()` 返回 `TurnResult`：`status`（`"ok"` / `"error"` /
   `"timeout"` / `"interrupted"`）、`text`、`error`、`tool_calls`、
   `usage`、`duration_s`。失败的轮次默认抛 `kt.errors.TurnError`；
   写 `raise_on_error=False` 就不抛，由你自己看 `result.status`。
3. 时间到了，`timeout=` 会真的停下这一轮，不会在后台继续花 Token。

<a id="第-3-步流式输出"></a>

## 第 3 步：边生成边显示

目标：文字一出来就显示，也看得到它在用什么工具。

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

`run_stream` 会依次给你三种东西：`TextChunk`、`Activity` 和 `TurnEnded`。
途中不会抛出错误：出错时会收到
`Activity(kind="processing_error")`，最后的结果里也有。其他种类的
`Activity` 说的是子代理、Token 用量等等。

## 第 4 步：用普通函数给它一个工具

目标：不改配置文件，直接把你的函数交给它用。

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

`@kt.tool` 从类型注解得知参数，从 docstring 拿说明。
一般函数在线程里跑，async 函数直接 await。运行中的 Agent
也能再加东西（`agent.add_tool(...)`、`await agent.add_plugin(...)`），
模型下一次就看得到。

<a id="第-5-步托管进引擎带会话文件"></a>

## 第 5 步：交给引擎运行，并存下会话

目标：生物有自己的工作文件夹，会话存成一个文件，之后能恢复。你不用自己打开和关闭它。

先在脚本旁边建一个文件夹 `workdir`，放一个文件进去。

```python
import asyncio
from pathlib import Path

from kohakuterrarium import Terrarium


async def main() -> None:
    Path("workdir").mkdir(exist_ok=True)
    async with Terrarium() as engine:
        clerk = await engine.add_creature(
            "@kt-biome/creatures/general",
            pwd="workdir",                        # 这只生物的工作目录
            session="runs/clerk.kohakutr",        # 自动建立，也自动关闭
            io="headless",                        # 答案由程序打印
        )
        result = await clerk.run("Summarize the files in this directory.")
        print(result.text)


asyncio.run(main())
```

同一个引擎能同时运行很多只生物
（[批处理写法](../guides/programmatic-usage.md#批处理的范式写法)见
[`examples/code/batch_grading.py`](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/examples/code/batch_grading.py)，
用信号量限制数量，每个提交文件夹一只）。离开 `async with` 时，
生物都会停下，引擎打开的会话文件也会关好。写
`Terrarium(session_dir="runs/")`，每张图就会自己存一份。

## 第 6 步：把会话读回来

目标：看看当时做了什么，而不改到文件。

```python
from kohakuterrarium import SessionReader

with SessionReader("runs/clerk.kohakutr") as r:
    print(r.meta["session_id"], r.meta["status"])
    for turn in r.turns():
        tools = [tc["name"] for tc in turn.tool_calls]
        print(f"- {turn.user_text[:40]!r} -> {turn.assistant_text[:60]!r} {tools}")
```

`SessionReader` 只读不写（用 `SessionStore.open_readonly` 打开），
所以看过之后，`last_active` 和 `status` 都不会变。

## 第 7 步：恢复

目标：在新进程里接着聊。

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

`Terrarium.resume` 照文件里存的样子把生物、配置和频道建回来，
再放回那段对话。引擎已经在跑别的图时，改用
`engine.adopt_session(...)`。

## 你学到了什么

- `Agent.build` 建立 Agent；没设置好就抛出 `kt.errors.*`，
  不会装作没事。
- `run()` 返回 `TurnResult`；`run_stream()` 一边跑一边给你事件；
  `timeout=` 会真的停下来。
- `@kt.tool` 把一般函数变成工具，用 `tools=` 或
  `add_tool` 交给 Agent。
- `Terrarium` 运行生物，每只有自己的 `pwd`，`session=` 存下会话；
  `SessionReader` 把它读回来；`Terrarium.resume` 接着做下去。

## 接下来读什么

- [从 Python 使用](../guides/programmatic-usage.md)：按你要做的事来查，
  包括引擎事件、运行中增减生物与检查配置。
- [组合代数](../guides/composition.md)：用 `>>`、`&`、`|`、
  `*` 把好几步串成一条。
- [会话](../guides/sessions.md)：`.kohakutr` 文件的一切。
- [Python API 参考](../reference/python.md)：每个方法的签名。
