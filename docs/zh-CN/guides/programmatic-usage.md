---
title: 从 Python 使用
summary: 在你自己的 Python 代码里驱动 Agent、生态瓶和 Creature：每一轮返回有类型的结果，出错直接抛异常，对话记录由引擎管。
tags:
  - guides
  - python
  - embedding
---

# 从 Python 使用

把一只生物，或者一个边跑边长的团队，放进你自己的程序：一个脚本、一个 Web 服务、一个机器人，或者一次处理上千个文件的批量任务。跑起来的 Agent 是一个 async 的 Python 对象，你可以向它提问、流式读取、旁观、叫停，还能把自己的函数当工具交给它。

1. **每一轮的结果有类型。** `run()` 返回 `TurnResult`（状态、文本、工具调用、用量、耗时）；`run_stream()` 边跑边产出有类型的事件。
2. **出错就抛异常。** 用代码构造对象、跑一轮，出错时**抛出**有类型的 `kt.errors.*` 异常，不会悄悄降级：供应商挂了，你拿到的是异常，而不是一条看似正常的空回复。
3. **对话记录由引擎管。** 要持久化，传一个关键字参数就行（`session=`、`Terrarium(session_dir=...)`），没有别的手续。

准确的函数签名见 [Python API](../reference/python.md)。

<a id="入口"></a>

## 从哪里开始

| 接口 | 什么时候用 |
|---|---|
| `Agent` | 只要一个 Agent，不需要引擎功能。`await Agent.build(...)`，然后 `run` / `run_stream`。 |
| `Terrarium` | 运行时引擎。每只生物有自己的工作目录和记录文件，还有频道、热插拔、事件。要跑不止一个 Agent，或者想把某个 Agent 的对话存下来，就该用它。 |
| `Creature` | 引擎里正在运行的 Agent：`run`、`run_stream`、`attach`、`get_status`。由 `add_creature` / `with_creature` 返回。 |
| `Studio` | 引擎之上的管理层（生物目录、存下的对话、编辑器）。见 [Studio 指南](studio.md)。 |
| `compose` | 请求级流水线（`>>`、`&`、`\|`、`*`），见[用 Python 编排流程](composition.md)。 |

顶层导入：`from kohakuterrarium import Agent, Terrarium, Creature, TurnResult, TextChunk, Activity, TurnEnded, SessionReader, tool, errors, validate`。

## 一个 Agent，一轮

```python
import asyncio
from kohakuterrarium import Agent, TextChunk, TurnEnded

async def main():
    agent = await Agent.build("@kt-biome/creatures/general", io="headless")
    await agent.start()
    try:
        # Buffered: one TurnResult with status / text / usage.
        result = await agent.run("What is a terrarium?", timeout=300)
        print(result.text)
        if result.usage:
            print(f"[{result.usage.get('total_tokens', '?')} tokens]")

        # Streamed: typed events as they happen.
        async for event in agent.run_stream("How would you build one?"):
            if isinstance(event, TextChunk):
                print(event.text, end="", flush=True)
            elif isinstance(event, TurnEnded):
                print(f"\n[turn status: {event.result.status}]")
    finally:
        await agent.stop()

asyncio.run(main())
```

（完整脚本：[`examples/code/programmatic_chat.py`](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/examples/code/programmatic_chat.py)。）

`Agent.build` 接受配置文件夹路径、`@pkg/...` 扩展包引用，或者已经加载好的 `AgentConfig`。返回的 Agent **还没启动**：用 `async with agent:`，进去时启动、出来时停止；或者自己成对调用 `await agent.start()` 和 `await agent.stop()`。

`agent.run_forever()` 是自主运行的主循环（由输入模块和触发器驱动 Agent，直到输入退出），`kt run` 用的就是它。写脚本时，你要的几乎总是 `run` / `run_stream`。

<a id="并发的请求与取消"></a>

## 同时好几个请求，以及取消

对同一个 Agent 并发调用 `run()`、`run_event()`、`run_stream()`，请求按先进先出排队，各跑各的一轮，各收各的结果。它们共用这个 Agent 的聊天记录。普通的交互输入和后台任务完成的通知，仍然像原来那样合并处理。

取消调用方的 task，只撤回它自己的那个请求：还在排队的永远不会运行；正在跑的会中断控制器和前台任务。清理完之后，取消异常会重新抛出。显式放到后台的任务不受影响。取消请求不会丢掉排着的其他 Drive 投递，也不算用户按了停止；要那个效果，用 `agent.interrupt()`。

超时或取消正在运行的请求时，最多再等十秒做清理。如果供应商或输出端超过这个时间，Agent 会一直保持忙碌，直到它真的结束；后面的请求继续排队。已经产生的副作用、已经写进对话记录的内容，不会回滚。

提前退出迭代时，要显式关闭你拥有的流。关掉 `creature.attach()` 的观察者，只是解除这一个观察者。

```python
from contextlib import aclosing

from kohakuterrarium import Activity

agent = await Agent.build("@kt-biome/creatures/general", io="headless")
await agent.start()

async with aclosing(agent.run_stream("Inspect the project.")) as events:
    async for event in events:
        if isinstance(event, Activity) and event.kind == "tool_start":
            break  # aclosing withdraws this stream's request
```

## 什么时候抛错、抛什么

编程接口默认是严格的：

- **构造**（`Agent.build`、`engine.add_creature`）：配置不存在或扩展包没安装，抛 `kt.errors.ConfigNotFoundError`；模型解析不出来，或者根本没配模型，抛 `LLMNotConfiguredError`；工具名不认识、插件坏了也会抛错。交互式前端传 `strict=False`，改成降级运行。
- **一轮**：失败抛 `TurnError`，超时抛 `TurnTimeoutError`。`timeout=` 也算排队等待的时间。到时间了，还没开始的请求直接移除，正在跑的则中断这一轮和它的前台任务。传 `raise_on_error=False`，就总能拿到 `TurnResult`，自己按 `result.status`（`"ok"` / `"error"` / `"timeout"` / `"interrupted"` / `"stopped"`）分支处理；批处理任务适合这样写。
- `run_stream` 把供应商错误报告为 `Activity(kind="processing_error")` 事件，并体现在最后的 `TurnEnded(result)` 里。

```python
from kohakuterrarium import errors

try:
    result = await agent.run("Grade this submission.", timeout=1800)
except errors.TurnTimeoutError:
    print("over budget; turn was interrupted")
except errors.TurnError as e:
    print(f"turn failed: {e}")
```

跑长任务之前，先用 [`kt.validate`](../reference/python.md#validate) 检查一遍环境：`validate.config`、`validate.llm`、`validate.creature`（完整试构建一次）、`await validate.ping`（真实往返一次）。命令行里对应的是 `kt doctor`。

## 带上你自己的工具、插件和 LLM

`@kt.tool` 把普通函数变成 Agent 工具：schema 从类型注解来，描述从 docstring 来。同步函数放到线程里跑，async 函数直接 await。

```python
import kohakuterrarium as kt
from kohakuterrarium.modules.plugin.base import BasePlugin

@kt.tool
def check_stock(item: str) -> str:
    """Look up how many units of an item are in stock."""
    return f"{item}: 3 in stock"

class Trace(BasePlugin):
    name = "trace"

    async def post_tool_execute(self, result, **kwargs):
        print("done:", kwargs["tool_name"])

agent = await kt.Agent.build(
    "@kt-biome/creatures/general",
    llm="default",                 # your default model, or a name; a typo raises here
    tools=[check_stock],           # instances, in the initial prompt
    plugins=[Trace()],
)
```

构造之后还能给运行中的 Agent 加东西，模型从下一个请求开始知道每一项变化：

```python
from kohakuterrarium.builtins.plugins.budget.plugin import BudgetPlugin
from kohakuterrarium.modules.subagent.config import SubAgentConfig

@kt.tool
def order(item: str) -> str:
    """Order one more unit of an item."""
    return f"{item}: ordered"

agent.add_tool(order)
await agent.add_plugin(BudgetPlugin(turn_budget=[40, 60]))     # on_load fires even post-start
agent.add_subagent(SubAgentConfig(
    name="buyer",
    description="Compare the suppliers of an item.",
    system_prompt="Compare the suppliers and answer in one table.",
    tools=["web_search"],
))
```

在任何地方（`Agent.build`、`engine.add_creature`、`compose.agent`），`llm=` 都接受这四种写法：

- `None`：按配置解析；
- 选择器字符串：profile / preset 名、`provider/model[@variations]`，或表示你默认模型的 `default`；
- 一个 `LLMProfile` 实例；
- 一个供应商实例，比如测试用的 `ScriptedLLM`。

`io=` 决定启动配置里的多少 I/O：`"config"`（按配置声明）、`"none"`（不启动输入），或 `"headless"`（不启动输入，**并且**默认输出静音；批处理的默认值，这样 N 个并发 Agent 不会在你的控制台上交错刷屏）。自己打印 `result.text` 的脚本，用 `"headless"`。在配方里，`"config"` 不会启动那些读终端的输入。

## 引擎：`Terrarium`

每个进程一个引擎，托管所有生物；单独的 Agent 就是只有一只生物的图。需要每只生物各有工作目录、记录文件、频道，或者运行中改拓扑时，就用引擎。

<a id="批处理的范式写法"></a>

### 批处理的标准写法

一个共享引擎，每个工作文件夹一只生物，各有自己的 `pwd` 和记录文件（[`examples/code/batch_grading.py`](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/examples/code/batch_grading.py)）：

```python
import asyncio
from pathlib import Path

from kohakuterrarium import Terrarium

PROMPT = "Grade this submission."

async def grade_one(engine, folder, gate):
    async with gate:
        creature = await engine.add_creature(
            "@kt-biome/creatures/general",
            llm="default",
            pwd=folder,                                   # no global os.chdir
            session=folder / "scoring_session.kohakutr",  # resumable later
            io="headless",
        )
        try:
            return folder.name, await creature.run(
                PROMPT, timeout=1800, raise_on_error=False
            )
        finally:
            await engine.remove_creature(creature)

async def main():
    folders = [one for one in Path("submissions").glob("*") if one.is_dir()]
    gate = asyncio.Semaphore(8)
    async with Terrarium() as engine:
        results = await asyncio.gather(*(grade_one(engine, d, gate) for d in folders))
    for name, r in results:
        print(name, r.status, r.duration_s, (r.usage or {}).get("total_tokens"))

asyncio.run(main())
```

### 配方

```python
from kohakuterrarium import Terrarium

async with await Terrarium.from_recipe(
    "@kt-biome/terrariums/swe_team", io="headless"
) as engine:
    swe = engine["swe"]
    result = await swe.run("Fix the off-by-one in pagination.py")
    print(result.text)
```

配方描述的是“加入这些生物，声明这些频道，连好这些收听和发言的边”。`from_recipe` 把所有生物放进同一张图并启动；`io="headless"` 让它们自己的输出不打到控制台。加 `session=`（或者构造引擎时给 `session_dir=`）就能把整张图持久化，`llm=` 给所有成员指定模型。

### 热插拔与拓扑

拓扑可以在运行中改变。跨图 `connect()` 会自动合并两张图（环境取并集，记录合并）；`disconnect()` / `remove_creature()` 可能自动拆分。图里的频道都是广播：每个收听者都收到每一条发言。

```python
async with Terrarium() as engine:
    a = await engine.add_creature("@kt-biome/creatures/general", name="a")
    b = await engine.add_creature("@kt-biome/creatures/general", name="b")

    result = await engine.connect(a, b, channel="a_to_b")
    # result.delta_kind == "merge": one graph, one environment

    d = await engine.disconnect(a, b, channel="a_to_b")
    # d.delta_kind == "split": two graphs again, history copied to each
```

（完整脚本：[`examples/code/terrarium_hotplug.py`](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/examples/code/terrarium_hotplug.py)。）

图的实时状态由引擎通过公开接口提供，不用去翻私有字典：

```python
from kohakuterrarium.core.channel import ChannelMessage

graph_id = engine.list_graphs()[0].graph_id
env = engine.environment(graph_id)          # live Environment
tasks = engine.channel(graph_id, "tasks")   # live broadcast channel or None
if tasks is not None:
    await tasks.send(ChannelMessage(sender="user", content="Fix the bug"))
```

### 观察引擎事件

引擎总线上走的是**结构**事件（生物加入 / 启动 / 停止、拓扑变化、频道消息、输出转发）；每只生物的文本和工具活动走的是轮次接口（`run_stream` / `attach`）。

```python
from kohakuterrarium import EventFilter, EventKind

async def watch(engine):
    async for ev in engine.subscribe(
        EventFilter(kinds={EventKind.TOPOLOGY_CHANGED, EventKind.CREATURE_STARTED})
    ):
        print(ev.kind.value, ev.creature_id, ev.payload)
```

订阅者在调用 `subscribe()` 时就注册好了，所以第一次 `await` 之前发出的事件会缓存下来；“先订阅，再触发”的写法丢不了第一个事件。`engine.shutdown()` 会结束所有还在的订阅者。

## `Creature`：运行中的句柄

`Creature` 提供和 Agent 一样的轮次接口，再加上引擎的上下文：

- `await creature.run(content, timeout=..., raise_on_error=...)` → `TurnResult`
- `creature.run_stream(content)` → 有类型的事件
- `creature.attach()`：**只旁观、不干扰的观察者**。它是一个 async 上下文管理器，流式给出这只生物发出的每一个有类型事件，包括不是你发起的轮次（触发器、频道消息）。可以有多个消费者；默认输出和记录照样收到全部内容。
- `await creature.chat(message)`：纯文本的语法糖；新代码优先用有类型的接口。
- `creature.status`：`"not_started"` / `"idle"` / `"busy"` / `"stopped"` / `"error"`；`creature.get_status()` 返回完整字典。

```python
async def listen(creature):
    async with creature.attach() as stream:
        async for ev in stream:
            print(ev)          # tool starts, text, errors: everything
```

## 放在你自己的网页服务后面

`kt serve` 是带着 KT 自己网页的服务器。想把一个团队放在你自己的页面或 API 后面，就让引擎跟着你的服务启动，给每位访客一个团队：

```python
import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI, WebSocket

from kohakuterrarium import Terrarium, TextChunk

@asynccontextmanager
async def lifespan(app):
    async with Terrarium() as engine:        # one engine for the whole service
        app.state.engine = engine
        yield

app = FastAPI(lifespan=lifespan)

@app.websocket("/team")
async def talk(socket: WebSocket):
    await socket.accept()
    engine = socket.app.state.engine
    graph = await engine.apply_recipe("@shop/terrariums/counter", io="headless")
    team = [engine[cid] for cid in graph.creature_ids]
    clerk = next(member for member in team if member.name == "clerk")
    tasks = {asyncio.create_task(show(member, socket)) for member in team}
    try:
        async for text in socket.iter_text():
            tasks.add(asyncio.create_task(clerk.run(text, raise_on_error=False)))
    finally:
        for task in tasks:
            task.cancel()
        for member in team:
            await engine.remove_creature(member)

async def show(member, socket):
    async with member.attach() as events:    # also what another creature woke it for
        async for event in events:
            if isinstance(event, TextChunk):
                await socket.send_json({"who": member.name, "text": event.text})
```

`examples/code/team_web_service.py` 就是这个服务，带页面，直接能跑。

- **名字。** 同一个配方在一个引擎里用两次，第一次得到 `clerk`，第二次得到类似 `clerk_2` 的 id，所以 `engine["clerk"]` 拿到的只是第一只。要从 `graph.creature_ids` 取成员，或者留着 `add_creature` 返回的句柄。
- **一轮什么时候结束。** `attach()` 能收到每一轮前后的 `processing_start` 和 `processing_end`，失败的轮次还有 `processing_error`。`TurnEnded` 只来自 `run_stream()`，而它只流式输出你自己发的那个请求。
- **一个事件循环。** 引擎和它的生物跑在启动它们的那个循环里。别的线程里的处理函数（Flask、任务队列）用 `asyncio.run_coroutine_threadsafe(creature.run(text), loop).result()`；在那里用 `asyncio.run()` 会抛 `WrongLoopError`。
- **多个进程。** 网页服务器的每个 worker 进程都会有自己的引擎：要么只开一个进程，要么让同一位访客总是进同一个进程。
- **谁能说话。** KT 在这里不问对方是谁。登录由你的服务负责；带 `bash` 的生物，以运行你服务的那个用户身份干活。
- **关停。** 页面一直开着，uvicorn 就会一直等；启动时加上 `--timeout-graceful-shutdown 5`。

## 在代码里存对话记录

持久化归引擎管，一个关键字参数就能打开：

```python
# Autosession: every graph gets runs/<graph_id>.kohakutr automatically.
engine = Terrarium(session_dir="runs/")

# Or per creature: exact file, True (default dir), False (off), or a store.
for student in (42, 43):
    await engine.add_creature("@kt-biome/creatures/general",
                              session=f"runs/student-{student}.kohakutr")
await engine.shutdown()        # one engine at a time has a session file open

# Later: resume into a fresh engine, or into a running one.
engine2 = await Terrarium.resume("runs/student-42.kohakutr")
graph_id = await engine2.adopt_session("runs/student-43.kohakutr")
```

`engine.shutdown()` 会关闭引擎自己创建的每一个记录。写完的记录文件用 `SessionReader` 读（元数据、事件、拼回的各轮、搜索），见[对话与继续](sessions.md)。

## 测试你的集成

直接注入 `ScriptedLLM`，不用 monkeypatch：

```python
import kohakuterrarium as kt
from kohakuterrarium.testing.llm import ScriptedLLM

agent = await kt.Agent.build(
    "@kt-biome/creatures/general", llm=ScriptedLLM(["Hello!"]), io="headless"
)
await agent.start()
result = await agent.run("hi")
assert result.text == "Hello!"
assert agent.llm.call_count == 1
await agent.stop()
```

`engine.add_creature(path, llm=ScriptedLLM([...]))` 也一样。

<a id="干净地停下来"></a>

## 用完怎么关

- `Agent`：用 `async with`，或者在 `try/finally` 里成对调用 `start()` / `stop()`。
- `Terrarium`：用 `async with`；退出时执行 `shutdown()`，停掉所有生物，关闭引擎创建的每一个记录。
- `agent.interrupt()` / `creature.agent.interrupt()` 可以从任意 asyncio task 取消当前这一轮（非阻塞）。

## 常见问题

- **`await agent.run_forever()` 一直不返回。** 它是自主运行的主循环，只有输入模块关闭或终止条件触发时才退出。一次性的交互用 `run` / `run_stream`。
- **第一次调用就是 `TurnError: turn failed`。** 是调用供应商失败了。先别怀疑自己的代码，查一下 `kt.validate.llm("<selector>")` 和 `await kt.validate.ping(...)`。
- **热插进来的生物一直收不到消息。** 用 `engine.connect(sender, receiver, channel=...)`；只调 `add_creature`，它是一张单独的图，没有任何入站频道。
- **同一个 Agent 上同时两个 `run()`。** 各轮在 Agent 的处理锁上串行，第二个 `run` 等第一个跑完。要并行就用多只生物（批处理写法）。
- **回答出现了两遍。** 配置里的 stdout 输出打了一遍，你的 `print(result.text)` 又打一遍。传 `io="headless"`。
- **N 个 Agent 并发，控制台一团乱。** 传 `io="headless"`，让配置里默认的 stdout 输出静音；文本从 `run` / `run_stream` / 记录里拿。

- **`TypeError: 'coroutine' object does not support the asynchronous context manager protocol`。** 少了一个 `await`：应该是 `async with await Terrarium.from_recipe(...)`、`agent = await Agent.build(...)`。
- **`object async_generator can't be used in 'await' expression`。** `run_stream` 用 `async for` 读，`run` 用 `await`。

## 延伸阅读

- [用 Python 编排流程](composition.md)：请求级流水线。
- [对话与继续](sessions.md)：持久化、继续、`SessionReader`。
- [扩展包](packages.md)：`@pkg/...` 引用和 `packages.ensure`。
- [Python API](../reference/python.md)：准确的函数签名。
- [`examples/code/`](https://github.com/Kohaku-Lab/KohakuTerrarium/tree/main/examples/code)：每种模式都有可运行的脚本（`batch_grading.py` 是批处理任务的标准范例）。
