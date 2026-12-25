---
title: 从 Python 使用
summary: 在你自己的 Python 程序里使用 Agent、生态瓶和生物：每一轮拿到什么、什么时候报错、对话怎么存。
tags:
  - guides
  - python
  - embedding
---

# 从 Python 使用

这一页给想把 Agent 放进自己 Python 程序的人。

配置文件只是描述生物；运行起来之后，它是一个 async 的 Python 对象。用起来有三个特点：

1. **每一轮都有清楚的结果。** `run()` 返回 `TurnResult`（状态、文字、工具调用、用量、时间）；`run_stream()` 边跑边给你一个个事件。
2. **出错就报错。** 创建 Agent 和每一轮失败时，都会抛出 `kt.errors.*` 的异常。模型连不上就是一个异常，不会给你一个空的回答。
3. **对话由引擎存。** 只要加一个参数（`session=`，或 `Terrarium(session_dir=...)`）。

完整的写法见[Python API](../reference/python.md)。

<a id="入口"></a>

## 从哪里开始

| 接口 | 适用场景 |
|---|---|
| `Agent` | 单个 Agent，不需要引擎特性。`await Agent.build(...)` 然后 `run` / `run_stream`。 |
| `Terrarium` | 引擎。每只生物可以有自己的工作文件夹和会话文件，用频道连起来，运行中随时加入或移除。只要超过一只 Agent，或想把对话存下来，就用它。 |
| `Creature` | 引擎里正在运行的 Agent：`run`、`run_stream`、`attach`、`get_status`。`add_creature` 和 `with_creature` 会返回它。 |
| `Studio` | 引擎上面的管理功能：生物目录、存下的会话、编辑器。见 [Studio](studio.md)。 |
| `compose` | 请求级流水线（`>>`、`&`、`\|`、`*`），见[组合](composition.md)。 |

顶层导入：`from kohakuterrarium import Agent, Terrarium,
Creature, TurnResult, TextChunk, Activity, TurnEnded, SessionReader,
tool, errors, validate`。

## 一个 Agent，一个轮次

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

`Agent.build` 接受配置文件夹路径、`@pkg/...` 包引用，或已加载的
`AgentConfig`。它返回的 Agent **尚未启动**：`async with agent:`
会启动它并在最后停止；也可以自己成对调用 `await agent.start()` 与
`await agent.stop()`。

`agent.run_forever()` 是自治主循环（输入模块 + 触发器驱动
Agent，直到输入退出），`kt run` 用的就是它。脚本几乎总是应该用
`run` / `run_stream`。

<a id="并发的请求与取消"></a>

## 同时好几个请求，以及取消

对同一只 Agent 同时调用 `run()`、`run_event()`、`run_stream()` 时，会依先后顺序一轮一轮做，各有各的结果，共用同一段对话。用户输入和后台任务的结果还是照平常的方式合并。

取消调用它的 task，只会取消那一个请求。还在排队的就不会运行；正在做的会停下模型和前台的工作，收拾好之后再抛出取消。已经放到后台的工作不受影响。取消请求不会丢掉排在后面的驱力事件，也不算用户按了停止；要那样做请用 `agent.interrupt()`。

超时或取消时，最多再等十秒收拾。模型或输出需要更久的话，Agent 会一直忙到真的结束，后面的请求继续等。已经做了的事和已经存下的内容不会还原。

不想把串流读完时，要自己关闭它。关闭 `creature.attach()` 的观察者，只是不再看，不影响生物。

```python
from contextlib import aclosing

from kohakuterrarium import Activity

agent = await Agent.build("@kt-biome/creatures/general", io="headless")
await agent.start()

async with aclosing(agent.run_stream("Inspect the project.")) as events:
    async for event in events:
        if isinstance(event, Activity) and event.kind == "tool_start":
            break  # aclosing 会撤回这个流的请求
```

## 什么时候抛错、抛什么

编程接口默认严格：

- **构造**（`Agent.build`、`engine.add_creature`）对缺失的配置或未安装
  的包抛 `kt.errors.ConfigNotFoundError`，对解析不出的模型或根本没有模型抛
  `LLMNotConfiguredError`，对未知工具 / 损坏插件也会抛错。交互式前端
  传 `strict=False` 改为降级。
- **轮次**：失败抛 `TurnError`、超时抛 `TurnTimeoutError`。 `timeout=` 真的会**中断**轮次 (不会放任一个还在烧的 LLM 调用不管)。传 `raise_on_error=False` 可以永远拿回 `TurnResult`，自己依 `result.status` (`"ok"` / `"error"` / `"timeout"` / `"interrupted"` / `"stopped"`) 分支，适合一次跑很多个的情况。
- `run_stream` 在迭代过程中绝不抛错：错误以
  `Activity(kind="processing_error")` 事件的形式到达，并体现在最后的
  `TurnEnded(result)` 里。

```python
from kohakuterrarium import errors

try:
    result = await agent.run("Grade this submission.", timeout=1800)
except errors.TurnTimeoutError:
    print("over budget: turn was interrupted")
except errors.TurnError as e:
    print(f"turn failed: {e}")
```

长任务开跑前先用
[`kt.validate`](../reference/python.md#validate) 验证环境：
`validate.config`、`validate.llm`、`validate.creature`（完整干跑构建）、
`await validate.ping`（一次真实往返）。CLI 里的对应物是 `kt doctor`。

## 带上你自己的工具、插件和 LLM

`@kt.tool` 把一个普通函数变成 Agent 工具：schema 来自类型注解，
描述来自 docstring。同步函数在线程里跑；异步函数直接 await。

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
    llm="default",                 # 你的默认模型，或模型名称；打错会在这里抛出
    tools=[check_stock],           # 实例，一开始就在提示词里
    plugins=[Trace()],
)
```

构造之后还可以扩展运行中的 Agent，模型从下一次请求起
就知道每一项改变：

```python
from kohakuterrarium.builtins.plugins.budget.plugin import BudgetPlugin
from kohakuterrarium.modules.subagent.config import SubAgentConfig

@kt.tool
def order(item: str) -> str:
    """Order one more unit of an item."""
    return f"{item}: ordered"

agent.add_tool(order)
await agent.add_plugin(BudgetPlugin(turn_budget=[40, 60]))     # 启动之后加入，on_load 也会执行
agent.add_subagent(SubAgentConfig(
    name="buyer",
    description="Compare the suppliers of an item.",
    system_prompt="Compare the suppliers and answer in one table.",
    tools=["web_search"],
))
```

`llm=` 在所有地方（`Agent.build`、`engine.add_creature`、
`compose.agent`）接受四种形态：

- `None`：从配置解析；
- 选择器字符串：profile / preset 名称、`provider/model[@variations]`，
  或代表你的默认模型的 `default`；
- 一个 `LLMProfile` 实例；
- 一个供应商实例，例如测试用的 `ScriptedLLM`。

`io=` 决定配置里的 I/O 启动多少：`"config"`（按声明）、`"none"`
（停用输入）、`"headless"`（停用输入且静音默认输出，批处理默认值，
这样 N 个并发 Agent 不会在控制台里交错刷屏）。自己打印
`result.text` 的脚本请用 `"headless"`。在 recipe 里，`"config"`
不启动读终端的输入。

## 引擎：`Terrarium`

每个进程一个引擎，托管所有生物；单独运行的 Agent 就是一张单生物的图。
当你需要单生物工作文件夹、会话文件、频道或运行时拓扑时，就用引擎。

### 批处理的范式写法

一个共享引擎，每个工作文件夹一只生物，各有自己的 `pwd` 和会话文件
（[`examples/code/batch_grading.py`](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/examples/code/batch_grading.py)）：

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
            pwd=folder,                                   # 不用全局的 os.chdir
            session=folder / "scoring_session.kohakutr",  # 之后可以恢复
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

配方描述的是“添加这些生物、声明这些频道、接好这些监听/发送边”。
`from_recipe` 把所有生物落进一张图并启动它们；`io="headless"` 让它们自己的
输出不印到控制台。加 `session=`（或用 `session_dir=` 构建引擎）即可持久化
整张图，加 `llm=` 则为所有成员选择模型。

### 热插拔与拓扑

拓扑可以在运行时改变。跨图 `connect()` 会自动合并两张图（环境取并
集，会话存储合并）；`disconnect()` / `remove_creature()` 可能触发自动
拆分。所有图频道都是广播：每个监听者都会收到每条消息。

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

引擎为图的活动状态提供公开访问器，不需要去抠私有 dict：

```python
from kohakuterrarium.core.channel import ChannelMessage

graph_id = engine.list_graphs()[0].graph_id
env = engine.environment(graph_id)          # live Environment
tasks = engine.channel(graph_id, "tasks")   # live broadcast channel or None
if tasks is not None:
    await tasks.send(ChannelMessage(sender="user", content="Fix the bug"))
```

### 观察引擎事件

引擎总线承载的是**结构**事件（生物添加 / 启动 / 停止、拓扑变化、
频道消息、接线）；单只生物的文本和工具活动走轮次接口
（`run_stream` / `attach`）。

```python
from kohakuterrarium import EventFilter, EventKind

async def watch(engine):
    async for ev in engine.subscribe(
        EventFilter(kinds={EventKind.TOPOLOGY_CHANGED, EventKind.CREATURE_STARTED})
    ):
        print(ev.kind.value, ev.creature_id, ev.payload)
```

订阅者在调用 `subscribe()` 那一刻即注册，第一次 `await` 之前发出的
事件会被缓冲，“先订阅、再触发”的写法不会丢第一个事件。
`engine.shutdown()` 会终止存活的订阅者。

## `Creature`：运行中的句柄

`Creature` 镜像了 Agent 的轮次接口，并补上引擎侧的上下文：

- `await creature.run(content, timeout=..., raise_on_error=...)` → `TurnResult`
- `creature.run_stream(content)` → 带类型的事件
- `creature.attach()`：**非破坏性观察者**：一个异步上下文管理器，
  流式输出该生物发出的所有带类型事件，包括带外轮次（触发器、频道
  消息）。支持多消费者；默认输出和会话存储照常收到一切。
- `await creature.chat(message)`：纯文本语法糖；新代码请用带类型的
  驱动方法。
- `creature.status`：`"not_started"` / `"idle"` / `"busy"` /
  `"stopped"` / `"error"`；`creature.get_status()` 返回完整 dict。

```python
async def listen(creature):
    async with creature.attach() as stream:
        async for ev in stream:
            print(ev)          # 工具开始、文字、错误：全部
```

## 放在你自己的网页服务后面

`kt serve` 是带着 KT 自己网页的服务器。要把一组生物放在你自己的网页或 API 后面，就让引擎跟着你的服务启动，并给每位访客一组生物：

```python
import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI, WebSocket

from kohakuterrarium import Terrarium, TextChunk

@asynccontextmanager
async def lifespan(app):
    async with Terrarium() as engine:        # 整个服务共用一个引擎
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
    async with member.attach() as events:    # 被别的生物叫醒时也收得到
        async for event in events:
            if isinstance(event, TextChunk):
                await socket.send_json({"who": member.name, "text": event.text})
```

`examples/code/team_web_service.py` 是附上网页、可以直接运行的完整版本。

- **名称。** 同一份配方在一个引擎里用两次，会得到 `clerk` 和像 `clerk_2` 这样的 id，所以 `engine["clerk"]` 只是第一个。从 `graph.creature_ids` 取得成员，或留着 `add_creature` 返回的句柄。
- **一轮什么时候结束。** `attach()` 在每一轮前后会收到 `processing_start` 和 `processing_end`，失败时收到 `processing_error`。`TurnEnded` 只来自 `run_stream()`，它只流式输出你自己的那次请求。
- **一个 event loop。** 引擎和生物都在启动它们的 loop 里运行。别的线程（Flask、任务队列）里要用 `asyncio.run_coroutine_threadsafe(creature.run(text), loop).result()`；在那里用 `asyncio.run()` 会抛 `WrongLoopError`。
- **多个进程。** 网页服务器的每个 worker 进程都会有自己的引擎：只开一个，或让同一位访客总是到同一个。
- **谁可以说话。** KT 在这里不会问对方是谁。登录由你的服务负责，有 `bash` 的生物则以运行你服务的那个用户身份工作。
- **停止。** 还开着的页面会让 uvicorn 一直等；启动时加上 `--timeout-graceful-shutdown 5`。

## 在代码里使用会话

持久化由引擎持有，一个关键字参数就能打开：

```python
# 自动存档：每张图自动得到 runs/<graph_id>.kohakutr。
engine = Terrarium(session_dir="runs/")

# 或逐个生物指定：文件路径、True（默认文件夹）、False（不存），或一个 store。
for student in (42, 43):
    await engine.add_creature("@kt-biome/creatures/general",
                              session=f"runs/student-{student}.kohakutr")
await engine.shutdown()        # 一个文件同时只能由一个引擎开着

# 之后：恢复到新的引擎，或恢复到正在运行的引擎。
engine2 = await Terrarium.resume("runs/student-42.kohakutr")
graph_id = await engine2.adopt_session("runs/student-43.kohakutr")
```

`engine.shutdown()` 会关闭引擎创建的所有存储。已完成的文件用
`SessionReader` 读取（元数据、事件、重组轮次、搜索），见
[会话](sessions.md)。

## 测试你的集成

直接注入 `ScriptedLLM`，不需要 monkeypatch：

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

`engine.add_creature(path, llm=ScriptedLLM([...]))` 同理。

<a id="干净地停下来"></a>

## 用完怎么关

- `Agent`：用 `async with`，或在 `try/finally` 里成对调用 `start()` / `stop()`。
- `Terrarium`：用 `async with`，退出时跑 `shutdown()`，停止所有生物，
  关闭引擎创建的所有会话存储。
- `agent.interrupt()` / `creature.agent.interrupt()` 可以从任意 asyncio
  任务取消当前轮次（非阻塞）。

## 故障排查

- **`await agent.run_forever()` 一直不返回。** 它是自治主循环；只有
  输入模块关闭或终止条件触发时才退出。一次性交互请用
  `run` / `run_stream`。
- **第一次调用就 `TurnError: turn failed`。** 供应商调用失败了，先
  跑 `kt.validate.llm("<selector>")` 和
  `await kt.validate.ping(...)`，再怀疑自己的代码。
- **热插进来的生物收不到消息。** 用
  `engine.connect(sender, receiver, channel=...)`；只调
  `add_creature` 得到的是一张没有任何入站频道的单生物图。
- **同一个 Agent 上并发两个 `run()`。** 轮次在 Agent 的处理锁上
  串行化；第二个 `run` 会等第一个。要并行就用多只生物
  （批处理写法）。
- **答案出现两次。** 设置里的输出印了一次，你的 `print(result.text)` 又印了一次。传 `io="headless"`。
- **好几只 Agent 同时印，终端一团乱。** 传 `io="headless"` 静音设置里的默认 stdout 输出；文字改从 `run` / `run_stream` / 会话保存拿。

- **`TypeError: 'coroutine' object does not support the asynchronous context
  manager protocol`。** 少了一个 `await`：`async with await
  Terrarium.from_recipe(...)`、`agent = await Agent.build(...)`。
- **`object async_generator can't be used in 'await' expression`。** `run_stream`
  用 `async for` 读，`run` 用 `await`。

## 另请参阅

- [组合](composition.md)：请求级流水线。
- [会话](sessions.md)：持久化、恢复、`SessionReader`。
- [包](packages.md)：`@pkg/...` 引用与 `packages.ensure`。
- [Python API](../reference/python.md)：完整的写法。
- [`examples/code/`](https://github.com/Kohaku-Lab/KohakuTerrarium/tree/main/examples/code)：各个模式的可运行脚本
  （`batch_grading.py` 是批处理任务的范例）。
